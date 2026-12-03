"""Asynchronous image loading: camera JPEG preview first, RAW pixels later.

Design notes
------------
* RAW files almost always contain a camera-produced JPEG preview.  Extracting
  it is 10-50 ms even for a 60 MP body, so it is shown first and keeps arrow-key
  culling immediate.
* A full LibRaw demosaic is then produced in the background and swapped in
  without moving the camera.  JPEG/PNG files only need one decode.
* QPixmap is never created on a worker thread; workers hand QImage values back
  to the GUI thread through queued signals.
"""

from __future__ import annotations

import io
import os
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from PIL import Image, ImageCms, ImageOps
from PyQt5.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal
from PyQt5.QtGui import QImage, QTransform

from .cache import ThumbnailDiskCache
from .filetypes import format_badge, format_label, human_size, is_raw
from .memory import full_cache_budget_bytes, full_cache_item_limit
from .metadata import DASH, format_aperture, format_date, format_ev, format_focal, format_shutter, read_exif

try:  # HEIC/HEIF support is optional but shipped with the app.
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:  # pragma: no cover
    pass

try:
    import rawpy
except Exception:  # pragma: no cover - shown as a load error at runtime
    rawpy = None


MAX_FULL_CACHE_BYTES = 460 * 1024 * 1024
MAX_FULL_CACHE_ITEMS = 3
MAX_PREVIEW_CACHE_ITEMS = 18

@dataclass
class ImageData:
    path: str
    image: QImage
    width: int
    height: int
    meta: Dict[str, Any]
    is_raw: bool = False
    stage: str = "file"  # "embedded" | "raw" | "file"
    source_label: str = "原始文件"
    sensor_width: int = 0
    sensor_height: int = 0

    @property
    def byte_size(self) -> int:
        try:
            return int(self.image.sizeInBytes())
        except Exception:
            return self.width * self.height * 4


@dataclass
class ThumbData:
    path: str
    image: QImage


def _pil_to_qimage(image: Image.Image) -> QImage:
    """Copy a PIL image into an independent QImage (safe across threads)."""
    if image.mode not in ("RGB", "RGBA"):
        if "A" in image.getbands():
            image = image.convert("RGBA")
        else:
            # 16-bit TIFF/PNG handling: scale rather than clip.
            if image.mode in ("I;16", "I;16B", "I;16L", "I", "F"):
                try:
                    image = image.point(lambda value: value / 257.0).convert("RGB")
                except Exception:
                    image = image.convert("RGB")
            else:
                image = image.convert("RGB")
    width, height = image.size
    if width <= 0 or height <= 0:
        raise ValueError("图片尺寸无效")
    if image.mode == "RGBA":
        data = image.tobytes("raw", "RGBA")
        qimage = QImage(data, width, height, width * 4, QImage.Format_RGBA8888)
    else:
        data = image.tobytes("raw", "RGB")
        qimage = QImage(data, width, height, width * 3, QImage.Format_RGB888)
    return qimage.copy()


def _icc_to_srgb(image: Image.Image) -> Image.Image:
    """Honour an embedded ICC profile so Adobe RGB files don't look oversaturated."""
    icc = image.info.get("icc_profile")
    if not icc:
        return image
    try:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        dst = ImageCms.createProfile("sRGB")
        return ImageCms.profileToProfile(image, src, dst, outputMode="RGB")
    except Exception:
        return image


def _apply_flip(image: Image.Image, flip: int) -> Image.Image:
    if flip == 3:
        return image.transpose(Image.Transpose.ROTATE_180)
    if flip == 5:
        return image.transpose(Image.Transpose.ROTATE_90)
    if flip == 6:
        return image.transpose(Image.Transpose.ROTATE_270)
    return image


def _normalise_orientation(image: Image.Image, flip: int = 0) -> Image.Image:
    """Apply EXIF orientation, or the LibRaw flip code when EXIF has none."""
    try:
        orientation = int(image.getexif().get(274, 1) or 1)
    except Exception:
        orientation = 1
    if orientation not in (1, 0):
        return ImageOps.exif_transpose(image)
    return _apply_flip(image, flip)


def _decode_embedded_jpeg(data: bytes, flip: int = 0) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    image = _normalise_orientation(image, flip)
    image = _icc_to_srgb(image)
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGB")
    return image


def _decode_thumb_object(thumb: Any, flip: int) -> Image.Image:
    fmt = str(getattr(thumb, "format", ""))
    if "JPEG" in fmt.upper():
        return _decode_embedded_jpeg(bytes(thumb.data), flip)
    # LibRaw's bitmap thumb is RGB(A) bytes.
    import numpy as np

    array = np.asarray(thumb.data)
    if array.ndim == 3 and array.shape[2] >= 3:
        if array.dtype != np.uint8:
            array = np.clip(array, 0, 255).astype(np.uint8)
        image = Image.fromarray(array[:, :, :3], "RGB")
    else:
        raise ValueError("不支持的 RAW 内嵌预览格式")
    return _normalise_orientation(image, flip)


def _raw_other(raw: Any) -> Dict[str, Any]:
    other = getattr(raw, "other", None)
    if other is None:
        return {}
    if isinstance(other, dict):
        return other
    result = {}
    for key in (
        "iso_speed", "shutter_speed", "aperture", "focal_length", "timestamp",
        "shot_order", "artist",
    ):
        try:
            result[key] = getattr(other, key)
        except Exception:
            pass
    return result


def _raw_dimensions(sizes: Any) -> tuple[int, int]:
    out_w = int(getattr(sizes, "width", 0) or 0)
    out_h = int(getattr(sizes, "height", 0) or 0)
    left = int(getattr(sizes, "crop_left_margin", 0) or 0)
    top = int(getattr(sizes, "crop_top_margin", 0) or 0)
    crop_w = int(getattr(sizes, "crop_width", 0) or 0)
    crop_h = int(getattr(sizes, "crop_height", 0) or 0)
    if (
        crop_w
        and crop_h
        and out_w > 0
        and out_h > 0
        and left + crop_w <= out_w
        and top + crop_h <= out_h
    ):
        width, height = crop_w, crop_h
    else:
        width, height = out_w, out_h
    # LibRaw reports sensor orientation; swap for 90/270 degree shots.
    if int(getattr(sizes, "flip", 0) or 0) in (5, 6):
        width, height = height, width
    return max(0, width), max(0, height)


def _crop_raw_border(image: Image.Image, sizes: Any) -> Image.Image:
    """Trim the inactive sensor border when LibRaw exposed a valid crop."""
    try:
        flip = int(getattr(sizes, "flip", 0) or 0)
        if flip not in (0,):
            return image
        left = int(getattr(sizes, "crop_left_margin", 0) or 0)
        top = int(getattr(sizes, "crop_top_margin", 0) or 0)
        width = int(getattr(sizes, "crop_width", 0) or 0)
        height = int(getattr(sizes, "crop_height", 0) or 0)
        if width <= 0 or height <= 0:
            return image
        if left + width > image.width or top + height > image.height:
            return image
        if width < image.width or height < image.height:
            return image.crop((left, top, left + width, top + height))
    except Exception:
        pass
    return image


def _base_meta(path: str, width: int, height: int, sensor_w: int, sensor_h: int) -> Dict[str, Any]:
    meta = read_exif(path)
    try:
        stat = os.stat(path)
        size_bytes = stat.st_size
    except OSError:
        size_bytes = 0
    meta.update(
        {
            "name": os.path.basename(path),
            "stem": os.path.splitext(os.path.basename(path))[0],
            "path": path,
            "folder": os.path.dirname(path),
            "format": format_badge(path),
            "format_label": format_label(path),
            "size_bytes": size_bytes,
            "size": human_size(size_bytes),
            "width": width,
            "height": height,
            "sensor_width": sensor_w or width,
            "sensor_height": sensor_h or height,
            "dimensions": f"{sensor_w or width} × {sensor_h or height}",
            "modified": "",
        }
    )
    try:
        import datetime

        meta["modified"] = datetime.datetime.fromtimestamp(os.stat(path).st_mtime).strftime(
            "%Y-%m-%d  %H:%M"
        )
    except Exception:
        meta["modified"] = DASH
    return meta


def _merge_raw_meta(meta: Dict[str, Any], raw: Any) -> None:
    other = _raw_other(raw)
    if meta.get("iso", DASH) == DASH and other.get("iso_speed"):
        meta["iso"] = f"{float(other['iso_speed']):g}"
    if meta.get("shutter", DASH) == DASH and other.get("shutter_speed"):
        meta["shutter"] = format_shutter(other["shutter_speed"])
    if meta.get("aperture", DASH) == DASH and other.get("aperture"):
        meta["aperture"] = format_aperture(other["aperture"])
    if meta.get("focal", DASH) == DASH and other.get("focal_length"):
        meta["focal"] = format_focal(other["focal_length"])
    if meta.get("date", DASH) == DASH and other.get("timestamp"):
        meta["date"] = format_date(other["timestamp"])
    if meta.get("ev", DASH) == DASH:
        meta["ev"] = "0 EV"
    try:
        lens = getattr(raw, "lens", None)
        model = str(getattr(lens, "model", "") or "").strip()
        if model and meta.get("lens", DASH) == DASH:
            meta["lens"] = model
    except Exception:
        pass


def load_standard_image(path: str) -> ImageData:
    with Image.open(path) as opened:
        opened.seek(0)
        image = ImageOps.exif_transpose(opened)
        image.load()
        image = _icc_to_srgb(image)
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        qimage = _pil_to_qimage(image)
    meta = _base_meta(path, qimage.width(), qimage.height(), qimage.width(), qimage.height())
    meta["file_format"] = "普通图片"
    return ImageData(
        path=path,
        image=qimage,
        width=qimage.width(),
        height=qimage.height(),
        meta=meta,
        is_raw=False,
        stage="file",
        source_label="原始文件",
        sensor_width=qimage.width(),
        sensor_height=qimage.height(),
    )


def load_raw_preview(path: str) -> ImageData:
    if rawpy is None:
        raise RuntimeError("缺少 rawpy / LibRaw，无法解码 RAW 文件")
    with rawpy.imread(path) as raw:
        sizes = raw.sizes
        flip = int(getattr(sizes, "flip", 0) or 0)
        sensor_w, sensor_h = _raw_dimensions(sizes)
        image: Optional[Image.Image] = None
        try:
            thumb = raw.extract_thumb()
            image = _decode_thumb_object(thumb, flip)
        except Exception:
            # Rare bodies have no usable embedded JPEG.  Half-size LibRaw
            # processing is still much faster than a full demosaic.
            rgb = raw.postprocess(
                use_camera_wb=True,
                no_auto_bright=False,
                output_bps=8,
                half_size=True,
                output_color=rawpy.ColorSpace.sRGB,
            )
            image = Image.fromarray(rgb, "RGB")
        meta = _base_meta(path, image.width, image.height, sensor_w, sensor_h)
        meta["file_format"] = "RAW"
        _merge_raw_meta(meta, raw)
    qimage = _pil_to_qimage(image)
    return ImageData(
        path=path,
        image=qimage,
        width=qimage.width(),
        height=qimage.height(),
        meta=meta,
        is_raw=True,
        stage="embedded",
        source_label="相机内嵌预览",
        sensor_width=sensor_w,
        sensor_height=sensor_h,
    )


def load_raw_full(path: str, half_size: bool = False) -> ImageData:
    if rawpy is None:
        raise RuntimeError("缺少 rawpy / LibRaw，无法解码 RAW 文件")
    # Read into memory first so the source file has no open handle while the
    # (sometimes multi-second) demosaic runs.  This lets Delete-to-Recycle-Bin
    # work immediately even if the user rejects a frame mid-decode.
    with open(path, "rb") as handle:
        payload = handle.read()
    with rawpy.imread(io.BytesIO(payload)) as raw:
        try:
            rgb = raw.postprocess(
                use_camera_wb=True,
                no_auto_bright=False,
                output_bps=8,
                output_color=rawpy.ColorSpace.sRGB,
                demosaic_algorithm=rawpy.DemosaicAlgorithm.AHD,
                highlight_mode=rawpy.HighlightMode.Blend,
                half_size=half_size,
            )
        except Exception:
            # X-Trans, Foveon, monochrome and linear DNG bodies can reject an
            # explicit Bayer demosaic.  LibRaw's default pipeline still works.
            rgb = raw.postprocess(
                use_camera_wb=True,
                no_auto_bright=False,
                output_bps=8,
                output_color=rawpy.ColorSpace.sRGB,
                half_size=half_size,
            )
        sensor_w, sensor_h = _raw_dimensions(raw.sizes)
        image = _crop_raw_border(Image.fromarray(rgb, "RGB"), raw.sizes)
        meta = _base_meta(path, image.width, image.height, sensor_w, sensor_h)
        meta["file_format"] = "RAW"
        _merge_raw_meta(meta, raw)
    qimage = _pil_to_qimage(image)
    return ImageData(
        path=path,
        image=qimage,
        width=qimage.width(),
        height=qimage.height(),
        meta=meta,
        is_raw=True,
        stage="raw",
        source_label="RAW 全分辨率",
        sensor_width=sensor_w,
        sensor_height=sensor_h,
    )


def load_preview(path: str) -> ImageData:
    if is_raw(path):
        return load_raw_preview(path)
    return load_standard_image(path)


def load_full(path: str) -> ImageData:
    if is_raw(path):
        return load_raw_full(path)
    return load_standard_image(path)


def make_thumbnail(path: str, max_edge: int = 260) -> QImage:
    """Decode a small thumbnail; always returns a QImage or raises."""
    if is_raw(path):
        if rawpy is None:
            raise RuntimeError("缺少 rawpy / LibRaw")
        with rawpy.imread(path) as raw:
            flip = int(getattr(raw.sizes, "flip", 0) or 0)
            try:
                thumb = raw.extract_thumb()
                image = _decode_thumb_object(thumb, flip)
            except Exception:
                rgb = raw.postprocess(
                    use_camera_wb=True,
                    no_auto_bright=False,
                    output_bps=8,
                    half_size=True,
                    output_color=rawpy.ColorSpace.sRGB,
                )
                image = Image.fromarray(rgb, "RGB")
    else:
        with Image.open(path) as opened:
            opened.seek(0)
            if opened.format == "JPEG":
                opened.draft("RGB", (max_edge * 2, max_edge * 2))
            image = ImageOps.exif_transpose(opened)
            image.load()
            image = _icc_to_srgb(image)
            if image.mode not in ("RGB", "RGBA"):
                image = image.convert("RGB")
    image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    return _pil_to_qimage(image)


class _PreviewTask(QRunnable):
    def __init__(self, manager: "ImageLoadManager", path: str, token: int):
        super().__init__()
        self.manager = manager
        self.path = path
        self.token = token
        self.setAutoDelete(True)

    def run(self) -> None:
        try:
            data = load_preview(self.path)
        except Exception as exc:
            self.manager._preview_failed.emit(self.token, self.path, str(exc))
            return
        self.manager._preview_worker_ready.emit(self.token, data)


class _FullTask(QRunnable):
    def __init__(self, manager: "ImageLoadManager", path: str, token: int):
        super().__init__()
        self.manager = manager
        self.path = path
        self.token = token
        self.setAutoDelete(True)

    def run(self) -> None:
        try:
            data = load_full(self.path)
        except Exception as exc:
            self.manager._full_failed.emit(self.token, self.path, str(exc))
            return
        self.manager._full_worker_ready.emit(self.token, data)


class _ThumbTask(QRunnable):
    def __init__(self, manager: "ImageLoadManager", path: str):
        super().__init__()
        self.manager = manager
        self.path = path
        self.setAutoDelete(True)

    def run(self) -> None:
        try:
            cached = self.manager.disk_cache.get(self.path)
            if cached is not None and not cached.isNull():
                self.manager._thumb_worker_ready.emit(self.path, cached)
                return
            image = make_thumbnail(self.path, self.manager.disk_cache.max_edge)
            self.manager.disk_cache.put(self.path, image)
        except Exception:
            self.manager._thumb_failed.emit(self.path)
            return
        self.manager._thumb_worker_ready.emit(self.path, image)


class ImageLoadManager(QObject):
    """Owns decode pools, caches and the signals consumed by the main window."""

    _preview_worker_ready = pyqtSignal(int, object)
    _preview_failed = pyqtSignal(int, str, str)
    _full_worker_ready = pyqtSignal(int, object)
    _full_failed = pyqtSignal(int, str, str)
    _thumb_worker_ready = pyqtSignal(str, object)
    _thumb_failed = pyqtSignal(str)

    preview_ready = pyqtSignal(int, object)
    preview_failed = pyqtSignal(int, str, str)
    full_ready = pyqtSignal(int, object)
    full_failed = pyqtSignal(int, str, str)
    thumb_ready = pyqtSignal(str, object)
    thumb_failed = pyqtSignal(str)

    def __init__(
        self,
        parent: QObject | None = None,
        disk_cache: Optional[ThumbnailDiskCache] = None,
        full_cache_bytes: Optional[int] = None,
    ):
        super().__init__(parent)
        self.preview_pool = QThreadPool(self)
        self.preview_pool.setMaxThreadCount(3)
        self.full_pool = QThreadPool(self)
        self.full_pool.setMaxThreadCount(1)
        self.prefetch_pool = QThreadPool(self)
        self.prefetch_pool.setMaxThreadCount(1)
        self.thumb_pool = QThreadPool(self)
        self.thumb_pool.setMaxThreadCount(4)
        self.disk_cache = disk_cache or ThumbnailDiskCache()
        self.full_cache_bytes_limit = full_cache_bytes or full_cache_budget_bytes()
        self.full_cache_item_limit = full_cache_item_limit()

        self._preview_cache: "OrderedDict[str, ImageData]" = OrderedDict()
        self._full_cache: "OrderedDict[str, ImageData]" = OrderedDict()
        self._full_cache_bytes = 0
        self._thumb_cache: "OrderedDict[str, QImage]" = OrderedDict()
        self._thumb_inflight: set[str] = set()
        self._full_inflight: set[str] = set()
        self._thumb_failed_once: set[str] = set()
        self._lock = threading.Lock()
        self._closed = False

        self._preview_worker_ready.connect(self._on_preview_ready)
        self._preview_failed.connect(self._on_preview_failed)
        self._full_worker_ready.connect(self._on_full_ready)
        self._full_failed.connect(self._on_full_failed)
        self._thumb_worker_ready.connect(self._on_thumb_ready)
        self._thumb_failed.connect(self._on_thumb_failed)

    # ---- caches ---------------------------------------------------------
    def cached_preview(self, path: str) -> Optional[ImageData]:
        data = self._preview_cache.get(path)
        if data is not None:
            self._preview_cache.move_to_end(path)
        return data

    def cached_full(self, path: str) -> Optional[ImageData]:
        data = self._full_cache.get(path)
        if data is not None:
            self._full_cache.move_to_end(path)
        return data

    def cached_thumb(self, path: str) -> Optional[QImage]:
        image = self._thumb_cache.get(path)
        if image is not None:
            self._thumb_cache.move_to_end(path)
        return image

    def _remember_preview(self, data: ImageData) -> None:
        self._preview_cache[data.path] = data
        self._preview_cache.move_to_end(data.path)
        while len(self._preview_cache) > MAX_PREVIEW_CACHE_ITEMS:
            self._preview_cache.popitem(last=False)

    def _remember_full(self, data: ImageData) -> None:
        old = self._full_cache.pop(data.path, None)
        if old is not None:
            self._full_cache_bytes -= old.byte_size
        self._full_cache[data.path] = data
        self._full_cache_bytes += data.byte_size
        while (
            len(self._full_cache) > self.full_cache_item_limit
            or self._full_cache_bytes > self.full_cache_bytes_limit
        ):
            if len(self._full_cache) <= 1:
                break
            _path, removed = self._full_cache.popitem(last=False)
            self._full_cache_bytes -= removed.byte_size
        self._full_cache_bytes = max(0, self._full_cache_bytes)

    # ---- public requests ------------------------------------------------
    def request_preview(self, path: str, token: int) -> None:
        if self._closed:
            return
        cached = self.cached_preview(path)
        if cached is not None:
            self.preview_ready.emit(token, cached)
            return
        self.preview_pool.start(_PreviewTask(self, path, token))

    def request_full(self, path: str, token: int) -> None:
        if self._closed:
            return
        cached = self.cached_full(path)
        if cached is not None:
            self.full_ready.emit(token, cached)
            return
        with self._lock:
            if path in self._full_inflight:
                return
            self._full_inflight.add(path)
        self.full_pool.start(_FullTask(self, path, token))

    def request_full_prefetch(self, path: str) -> None:
        """Low-priority full decode for the next frame while the user is idle."""
        if self._closed:
            return
        if self.cached_full(path) is not None:
            return
        with self._lock:
            if path in self._full_inflight:
                return
            self._full_inflight.add(path)
        self.prefetch_pool.start(_FullTask(self, path, -2))

    def request_thumb(self, path: str) -> None:
        if self._closed:
            return
        cached = self.cached_thumb(path)
        if cached is not None:
            self.thumb_ready.emit(path, cached)
            return
        with self._lock:
            if path in self._thumb_inflight:
                return
            self._thumb_inflight.add(path)
        self.thumb_pool.start(_ThumbTask(self, path))

    def forget_thumb(self, path: str) -> None:
        self._thumb_cache.pop(path, None)
        with self._lock:
            self._thumb_inflight.discard(path)

    def forget_path(self, path: str) -> None:
        """Drop cached pixels for a file that was deleted or moved."""
        self._preview_cache.pop(path, None)
        removed = self._full_cache.pop(path, None)
        if removed is not None:
            self._full_cache_bytes = max(0, self._full_cache_bytes - removed.byte_size)
        with self._lock:
            self._full_inflight.discard(path)
        self.forget_thumb(path)

    # ---- worker callbacks ----------------------------------------------
    def _on_preview_ready(self, token: int, data: ImageData) -> None:
        if self._closed:
            return
        self._remember_preview(data)
        self.preview_ready.emit(token, data)

    def _on_preview_failed(self, token: int, path: str, message: str) -> None:
        if not self._closed:
            self.preview_failed.emit(token, path, message)

    def _on_full_ready(self, token: int, data: ImageData) -> None:
        with self._lock:
            self._full_inflight.discard(data.path)
        if self._closed:
            return
        self._remember_full(data)
        self.full_ready.emit(token, data)

    def _on_full_failed(self, token: int, path: str, message: str) -> None:
        with self._lock:
            self._full_inflight.discard(path)
        if not self._closed:
            self.full_failed.emit(token, path, message)

    def _on_thumb_ready(self, path: str, image: QImage) -> None:
        with self._lock:
            self._thumb_inflight.discard(path)
        if self._closed:
            return
        self._thumb_cache[path] = image
        self._thumb_cache.move_to_end(path)
        while len(self._thumb_cache) > 720:
            self._thumb_cache.popitem(last=False)
        self.thumb_ready.emit(path, image)

    def _on_thumb_failed(self, path: str) -> None:
        with self._lock:
            self._thumb_inflight.discard(path)
        if not self._closed:
            self.thumb_failed.emit(path)

    def shutdown(self) -> None:
        self._closed = True
        for pool in (self.preview_pool, self.full_pool, self.prefetch_pool, self.thumb_pool):
            pool.clear()
        for pool in (self.preview_pool, self.full_pool, self.prefetch_pool, self.thumb_pool):
            pool.waitForDone(2500)
