from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtWidgets import QApplication

from imageview.filetypes import APP_NAME, ORG_NAME
from imageview.main_window import MainWindow
from imageview.ui.theme import apply_theme

app = QApplication(sys.argv)
apply_theme(app)
settings = QSettings(ORG_NAME, APP_NAME)
settings.setValue("view/min_rating", 0)
settings.setValue("view/pair_raw_jpeg", True)
settings.setValue("view/burst_groups", True)
settings.sync()
window = MainWindow()
screen = QApplication.primaryScreen()
width = min(1480, max(1024, screen.availableGeometry().width() - 90))
height = min(900, max(640, screen.availableGeometry().height() - 90))
window.resize(width, height)
window.move(
    screen.availableGeometry().x() + (screen.availableGeometry().width() - width) // 2,
    screen.availableGeometry().y() + (screen.availableGeometry().height() - height) // 2,
)
window.show()
window.raise_()
window.activateWindow()
window.open_inputs([os.path.abspath("tests/demo/BURST_0002.JPG")])
for _ in range(250):
    app.processEvents()
    time.sleep(0.01)
window._set_rating(4)
window._set_flag("pick")
for _ in range(120):
    app.processEvents()
    time.sleep(0.01)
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
copy.save("tests/window_v11.png")
print("saved", geo, copy.size())
window.close()
app.processEvents()
