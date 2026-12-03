from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, ".")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from imageview.main_window import MainWindow
from imageview.ui.theme import apply_theme

app = QApplication(sys.argv)
apply_theme(app)
window = MainWindow()
window.show()
window.raise_()
window.activateWindow()
window.open_inputs([os.path.abspath("tests/demo/P1000123.RW2")])
for _ in range(160):
    app.processEvents()
    time.sleep(0.015)
screen = QApplication.primaryScreen()
pix = screen.grabWindow(0)
geo = window.frameGeometry()
image = pix.toImage()
ratio = image.width() / screen.size().width()
copy = image.copy(
    int(geo.x() * ratio),
    int(geo.y() * ratio),
    int(geo.width() * ratio),
    int(geo.height() * ratio),
)
copy.save("tests/window_with_frame.png")
print("frame", geo, "screen", screen.size(), "saved")
window.close()
app.processEvents()
