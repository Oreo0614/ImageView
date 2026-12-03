"""Non-destructive rating/flag metadata stored in XMP sidecars.

Only `xmp:Rating` and `xmp:Label` are written.  Existing sidecar fields are
left intact by patching the RDF description text instead of re-serialising the
whole file.  For RAW+JPEG pairs the same basename `.xmp` is shared.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple

PICK_LABEL = "ImageView Pick"
REJECT_LABEL = "ImageView Reject"
XMP_NS = "http://ns.adobe.com/xap/1.0/"
IMAGEVIEW_NS = "https://imageview.local/ns/1.0/"

_RATING_ATTR = re.compile(r"(\bxmp:Rating\s*=\s*)([\"'])(.*?)\2")
_LABEL_ATTR = re.compile(r"(\bxmp:Label\s*=\s*)([\"'])(.*?)\2")
_FLAG_ATTR = re.compile(r"(\bimageview:Flag\s*=\s*)([\"'])(.*?)\2")
_RATING_ELEM = re.compile(r"(<xmp:Rating\b[^>]*>)(.*?)(</xmp:Rating>)", re.S)
_LABEL_ELEM = re.compile(r"(<xmp:Label\b[^>]*>)(.*?)(</xmp:Label>)", re.S)
_FLAG_ELEM = re.compile(r"(<imageview:Flag\b[^>]*>)(.*?)(</imageview:Flag>)", re.S)
_DESC_TAG = re.compile(r"<rdf:Description\b[^>]*?/?>", re.S)
_RDF_OPEN = re.compile(r"<rdf:RDF\b[^>]*>", re.S)
_RDF_CLOSE = "</rdf:RDF>"

_PACKET = """<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="ImageView 1.1">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:xmp="http://ns.adobe.com/xap/1.0/"
    xmlns:imageview="https://imageview.local/ns/1.0/"
    xmp:Rating="0"
    imageview:Flag=""/>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>
"""


@dataclass
class RatingInfo:
    rating: int = 0
    flag: str = ""  # "pick" | "reject" | ""


def sidecar_for(image_path: str) -> Path:
    return Path(image_path).with_suffix(".xmp")


def _candidates(image_path: str) -> Tuple[Path, Path]:
    primary = sidecar_for(image_path)
    raw_style = Path(str(image_path) + ".xmp")
    return primary, raw_style


def existing_sidecar(image_path: str) -> Optional[Path]:
    primary, raw_style = _candidates(image_path)
    for candidate in (primary, raw_style):
        if candidate.is_file():
            return candidate
    return None


def _parse_flag(label: str) -> str:
    text = (label or "").strip().casefold()
    if text in {"imageview pick", "pick", "picked", "green"}:
        return "pick"
    if text in {"imageview reject", "reject", "rejected", "red"}:
        return "reject"
    return ""


def _label_for_flag(flag: str) -> str:
    if flag == "pick":
        return PICK_LABEL
    if flag == "reject":
        return REJECT_LABEL
    return ""


def read_rating(image_path: str) -> RatingInfo:
    sidecar = existing_sidecar(image_path)
    if sidecar is None:
        return RatingInfo()
    try:
        text = sidecar.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return RatingInfo()
    rating = 0
    flag = ""
    match = _RATING_ATTR.search(text) or _RATING_ELEM.search(text)
    if match:
        raw = match.group(3) if match.re is _RATING_ATTR else match.group(2)
        try:
            rating = max(0, min(5, int(str(raw).strip())))
        except Exception:
            rating = 0
    match = _FLAG_ATTR.search(text) or _FLAG_ELEM.search(text)
    if match:
        raw = match.group(3) if match.re is _FLAG_ATTR else match.group(2)
        flag = _parse_flag(str(raw))
    else:
        # Read sidecars written by ImageView 1.0 (or a generic Pick/Reject
        # label) without treating every colour label as a flag.
        match = _LABEL_ATTR.search(text) or _LABEL_ELEM.search(text)
        if match:
            raw = match.group(3) if match.re is _LABEL_ATTR else match.group(2)
            flag = _parse_flag(str(raw))
    return RatingInfo(rating=rating, flag=flag)


def _insert_xmlns(text: str) -> str:
    for prefix, namespace in (("xmp", XMP_NS), ("imageview", IMAGEVIEW_NS)):
        attr = f"xmlns:{prefix}="
        if attr in text:
            continue
        match = _DESC_TAG.search(text)
        if not match:
            continue
        tag = match.group(0)
        closing = "/>" if tag.rstrip().endswith("/>") else ">"
        prefix_text = tag[: -len(closing)]
        if prefix_text.endswith("/"):
            prefix_text = prefix_text[:-1]
        new_tag = prefix_text + f' {attr}"{namespace}"' + closing
        text = text[: match.start()] + new_tag + text[match.end() :]
    return text


def _set_property(text: str, name: str, value: str) -> str:
    if name == "Rating":
        attr_re, elem_re, prefix = _RATING_ATTR, _RATING_ELEM, "xmp"
    else:
        attr_re, elem_re, prefix = _FLAG_ATTR, _FLAG_ELEM, "imageview"
    if elem_re.search(text):
        return elem_re.sub(lambda m: m.group(1) + value + m.group(3), text, count=1)
    if attr_re.search(text):
        return attr_re.sub(lambda m: m.group(1) + '"' + value + '"', text, count=1)

    match = _DESC_TAG.search(text)
    if match:
        tag = match.group(0)
        closing = "/>" if tag.rstrip().endswith("/>") else ">"
        prefix_text = tag[: -len(closing)]
        if prefix_text.endswith("/"):
            prefix_text = prefix_text[:-1]
        new_tag = prefix_text + f' {prefix}:{name}="{value}"' + closing
        return text[: match.start()] + new_tag + text[match.end() :]

    open_match = _RDF_OPEN.search(text)
    if open_match:
        insert_at = text.rfind(_RDF_CLOSE)
        if insert_at < 0:
            raise ValueError("XMP 缺少 rdf:RDF 结束标签")
        description = (
            f'\n  <rdf:Description rdf:about="" xmlns:{prefix}="{XMP_NS if prefix == "xmp" else IMAGEVIEW_NS}" '
            f'{prefix}:{name}="{value}"/>'
        )
        return text[:insert_at] + description + text[insert_at:]
    raise ValueError("XMP 结构无法识别")


def write_rating(image_path: str, rating: int, flag: str) -> Path:
    sidecar = existing_sidecar(image_path) or sidecar_for(image_path)
    if sidecar.is_file():
        try:
            text = sidecar.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise RuntimeError(f"无法读取 XMP：{exc}") from exc
    else:
        text = _PACKET

    text = _insert_xmlns(text)
    text = _set_property(text, "Rating", str(max(0, min(5, int(rating)))))
    text = _set_property(text, "Flag", flag if flag in ("pick", "reject") else "")

    sidecar.parent.mkdir(parents=True, exist_ok=True)
    temp = sidecar.with_name(f".{sidecar.name}.{os.getpid()}.tmp")
    try:
        temp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temp, sidecar)
    except OSError as exc:
        try:
            temp.unlink(missing_ok=True)
        except Exception:
            pass
        raise RuntimeError(f"无法写入 XMP：{exc}") from exc
    return sidecar


class RatingStore:
    """Small main-thread cache around sidecar reads/writes."""

    def __init__(self) -> None:
        self._cache: Dict[str, RatingInfo] = {}

    @staticmethod
    def _key(image_path: str) -> str:
        return os.path.normcase(os.path.abspath(image_path))

    def get(self, image_path: str) -> RatingInfo:
        key = self._key(image_path)
        if key not in self._cache:
            self._cache[key] = read_rating(image_path)
        return self._cache[key]

    def cached(self, image_path: str) -> Optional[RatingInfo]:
        return self._cache.get(self._key(image_path))

    def preload(self, paths: Iterable[str]) -> None:
        for path in paths:
            self.get(path)

    def set(self, image_path: str, rating: Optional[int] = None, flag: Optional[str] = None) -> RatingInfo:
        current = self.get(image_path)
        new_rating = current.rating if rating is None else max(0, min(5, int(rating)))
        new_flag = current.flag if flag is None else (flag if flag in ("pick", "reject") else "")
        sidecar = existing_sidecar(image_path)
        if new_rating == 0 and not new_flag and sidecar is None:
            info = RatingInfo(0, "")
            self._cache[self._key(image_path)] = info
            return info
        write_rating(image_path, new_rating, new_flag)
        info = RatingInfo(new_rating, new_flag)
        self._cache[self._key(image_path)] = info
        return info

    def clear(self) -> None:
        self._cache.clear()
