from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from imageview.filetypes import APP_NAME, ORG_NAME
from imageview.main_window import MainWindow
from imageview.ui.theme import apply_theme
from imageview.xmp import read_rating, sidecar_for

ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "demo"
FIXTURES = ROOT / "fixtures"


def pump(app, seconds=1.0):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def main() -> int:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    apply_theme(app)
    settings = QSettings(ORG_NAME, APP_NAME)
    settings.setValue("view/min_rating", 0)
    settings.setValue("view/pair_raw_jpeg", True)
    settings.setValue("view/burst_groups", True)
    settings.sync()

    temp = Path(tempfile.mkdtemp(prefix="imageview_features_"))
    shutil.copy2(FIXTURES / "DSC_0001.ARW", temp / "PAIR_0001.ARW")
    shutil.copy2(DEMO / "DSC_2041.JPG", temp / "PAIR_0001.JPG")
    shutil.copy2(DEMO / "DSC_2042.JPG", temp / "SINGLE_0002.JPG")
    shutil.copy2(DEMO / "DSC_2043.JPG", temp / "SINGLE_0003.JPG")
    for index in range(1, 4):
        shutil.copy2(DEMO / f"BURST_{index:04d}.JPG", temp / f"BURST_{index:04d}.JPG")

    window = MainWindow()
    window.show()
    assert window.strip.dragEnabled()
    window.open_inputs([str(temp)], focus=str(temp / "PAIR_0001.JPG"))
    pump(app, 3.0)

    print("rows", window.model.rowCount())
    pair = next((entry for entry in window._entries if entry.name.startswith("PAIR_0001")), None)
    assert pair is not None and pair.is_pair, "RAW+JPEG pair was not built"
    assert pair.jpeg_companion is not None
    assert window.model.rowCount() == 6, f"unexpected entry count {window.model.rowCount()}"
    assert pair.burst_size == 0
    burst_entries = [entry for entry in window._entries if entry.name.startswith("BURST_")]
    assert len(burst_entries) == 3
    assert all(entry.burst_size == 3 for entry in burst_entries), "burst grouping failed"
    print("pair:", pair.display_name, "burst:", burst_entries[0].burst_size)

    # A: rating + flag + XMP + filter.
    window.strip.set_current_row(window.model.row_for_path(pair.primary), clear_selection=True)
    pump(app, 0.5)
    window._set_rating(4)
    window._set_flag("pick")
    pump(app, 0.3)
    info = read_rating(pair.primary)
    assert info.rating == 4 and info.flag == "pick", info
    assert sidecar_for(pair.primary).is_file()
    window._set_min_rating(3)
    pump(app, 0.6)
    assert window.model.rowCount() == 1, "star filter should show only the rated pair"
    assert window.model.entry_at(0) is pair
    print("xmp:", sidecar_for(pair.primary).name, info)
    window._set_min_rating(0)
    pump(app, 0.6)

    # Flag filter can stand alone and combine with stars.
    window._set_flag_filter("pick")
    pump(app, 0.5)
    assert window.model.rowCount() == 1, "pick filter failed"
    window._set_flag_filter("reject")
    pump(app, 0.5)
    assert window.model.rowCount() == 0, "reject filter should be empty"
    window._set_flag_filter("none")
    pump(app, 0.5)
    assert window.model.rowCount() == 5, "unflagged filter should show the five unrated shots"
    window._clear_filters()
    pump(app, 0.5)
    assert window.model.rowCount() == 6
    print("flag filters ok")

    # B: burst jump.
    window.strip.set_current_row(window.model.row_for_path(pair.primary), clear_selection=True)
    pump(app, 0.3)
    window.jump_burst(-1)
    pump(app, 0.3)
    assert window._current_entry.name.startswith("BURST_"), window._current_entry.name
    print("burst jump:", window._current_entry.name)

    # C: compare selected pair + single, synchronized zoom and swap.
    sm = window.strip.selectionModel()
    sm.clearSelection()
    for row in (window.model.row_for_path(pair.primary), window.model.row_for_path(str(temp / "SINGLE_0002.JPG"))):
        sm.select(window.model.index(row, 0), sm.Select | sm.Rows)
    pump(app, 0.2)
    window.enter_compare()
    pump(app, 1.5)
    assert window._compare_active
    assert window.viewer.compare.a.view.has_image()
    assert window.viewer.compare.b.view.has_image()
    window.viewer.compare.a.view.zoom_to_percent(100)
    pump(app, 0.4)
    assert abs(window.viewer.compare.a.view.transform().m11() - 1.0) < 0.01
    assert abs(window.viewer.compare.b.view.transform().m11() - 1.0) < 0.01
    window.swap_compare()
    pump(app, 0.2)
    window.exit_compare()
    pump(app, 0.4)
    assert not window._compare_active
    print("compare sync ok")

    # Drag-and-drop compare: single photo + drop on the left, then replace A.
    window.strip.set_current_row(window.model.row_for_path(str(temp / "SINGLE_0002.JPG")), clear_selection=True)
    pump(app, 0.4)
    dropped = next(entry for entry in window._entries if entry.name.startswith("BURST_0001"))
    current = window._current_entry
    window._drag_entry = dropped
    window._drag_anchor = current
    window._drop_compare_entry(dropped, "left")
    pump(app, 1.0)
    assert window._compare_active
    assert window._compare_a is dropped
    assert window._compare_b is current
    replacement = next(entry for entry in window._entries if entry.name.startswith("BURST_0002"))
    window._drag_entry = replacement
    window._drag_anchor = None
    window._drop_compare_entry(replacement, "left")
    pump(app, 0.6)
    assert window._compare_a is replacement
    assert window._compare_b is current
    window.exit_compare()
    pump(app, 0.3)
    print("drag compare ok")

    # D: disk thumbnail cache.
    window._load_visible_thumbs()
    pump(app, 1.0)
    cache_files = list(window.manager.disk_cache.root.rglob("*.jpg")) if window.manager.disk_cache.root.exists() else []
    assert cache_files, "thumbnail disk cache is empty"
    print("thumb cache files:", len(cache_files))

    # Delete a paired entry: both files go to Recycle Bin.
    window.strip.set_current_row(window.model.row_for_path(pair.primary), clear_selection=True)
    pump(app, 0.4)
    window.delete_selected()
    pump(app, 1.2)
    assert not (temp / "PAIR_0001.ARW").exists()
    assert not (temp / "PAIR_0001.JPG").exists()
    assert window.model.rowCount() == 5
    print("paired delete ok, rows:", window.model.rowCount())

    window.close()
    pump(app, 0.2)
    shutil.rmtree(temp, ignore_errors=True)
    print("FEATURE TEST OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
