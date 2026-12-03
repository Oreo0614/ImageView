from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PyQt5.QtGui import QMouseEvent, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from imageview.filetypes import APP_NAME, ORG_NAME
from imageview.main_window import MainWindow
from imageview.ui.theme import apply_theme

ROOT = Path(__file__).resolve().parent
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
    settings.setValue("view/burst_groups", False)
    settings.sync()

    temp = Path(tempfile.mkdtemp(prefix="imageview_test_"))
    for item in FIXTURES.iterdir():
        shutil.copy2(item, temp / item.name)

    window = MainWindow()
    window.show()
    window.open_inputs([str(temp)], focus=str(temp / "IMG_1001.JPG"))
    pump(app, 2.0)
    print("initial row", window._current_row, "data", window._current_data.path if window._current_data else None)
    assert window._current_data is not None
    assert window._current_data.path.endswith("IMG_1001.JPG")
    initial_row = window._current_row

    QTest.keyClick(window, Qt.Key_Right)
    pump(app, 0.8)
    print("after right", window._current_row, window._current_data.path if window._current_data else None)
    assert window._current_row == initial_row + 1
    assert window._current_data.path.endswith("IMG_1002.JPG")

    QTest.keyClick(window, Qt.Key_Left)
    pump(app, 0.5)
    assert window._current_row == initial_row

    view = window.viewer.view
    before = view.transform().m11()
    pos = QPointF(view.viewport().width() / 2, view.viewport().height() / 2)
    global_pos = QPointF(view.viewport().mapToGlobal(pos.toPoint()))
    wheel = QWheelEvent(
        pos,
        global_pos,
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.NoButton,
        Qt.NoModifier,
        Qt.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(view.viewport(), wheel)
    pump(app, 0.4)
    after = view.transform().m11()
    print("zoom", before, "->", after, "at_fit", view.at_fit)
    assert after > before * 1.05
    assert not view.at_fit

    h_before = view.horizontalScrollBar().value()
    start = view.viewport().rect().center()
    QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
    drag = QMouseEvent(
        QEvent.MouseMove,
        QPointF(start + QPoint(-120, -40)),
        Qt.NoButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    QApplication.sendEvent(view.viewport(), drag)
    QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=start + QPoint(-120, -40))
    pump(app, 0.2)
    h_after = view.horizontalScrollBar().value()
    print("pan scrollbar", h_before, "->", h_after)
    assert h_after != h_before

    # 1:1 and fit
    view.zoom_to_percent(100)
    pump(app, 0.7)
    print("actual zoom", view.transform().m11(), "stage", window._current_data.stage)
    view.fit_to_window()
    pump(app, 0.2)
    assert view.at_fit

    # Delete current, no confirmation.
    current_path = Path(window._current_data.path)
    before_count = window.model.rowCount()
    QTest.keyClick(window, Qt.Key_Delete)
    pump(app, 1.2)
    print("delete", current_path.name, "exists", current_path.exists(), "count", before_count, "->", window.model.rowCount())
    assert not current_path.exists()
    assert window.model.rowCount() == before_count - 1
    assert window._current_data is not None

    # Batch select two JPEGs and delete.
    sm = window.strip.selectionModel()
    sm.clearSelection()
    batch_rows = [
        i
        for i in range(window.model.rowCount())
        if window.model.path_at(i).lower().endswith((".jpg", ".jpeg"))
    ][:2]
    for row in batch_rows:
        sm.select(window.model.index(row, 0), sm.Select | sm.Rows)
    selected_paths = [window.model.path_at(r) for r in window.strip.selected_rows()]
    print("batch", selected_paths)
    window.delete_selected()
    pump(app, 1.5)
    for path in selected_paths:
        assert not Path(path).exists()
    print("remaining", window.model.rowCount())
    assert window.model.rowCount() == before_count - 3

    # Switch between a standard image and a RAW; ensure RAW full decode lands.
    raw_row = next(i for i in range(window.model.rowCount()) if window.model.path_at(i).lower().endswith(".arw"))
    window.strip.set_current_row(raw_row, clear_selection=True)
    pump(app, 3.0)
    print("raw", window._current_data.path, window._current_data.stage, window._current_data.width, window._current_data.height)
    assert window._current_data.is_raw
    assert window._current_data.stage == "raw"
    assert window._current_data.width >= 4000

    # A screenshot with a landscape JPEG.
    window.strip.set_current_row(0, clear_selection=True)
    pump(app, 1.0)
    out = ROOT / "ui_check.png"
    window.grab().save(str(out))
    print("saved", out)
    window.close()
    pump(app, 0.3)
    shutil.rmtree(temp, ignore_errors=True)
    print("UI TEST OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
