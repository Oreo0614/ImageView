"""Floating star/flag bar for the single-image view."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QPushButton, QToolButton, QWidget

from .theme import ACCENT


class RatingBar(QFrame):
    rating_clicked = pyqtSignal(int)
    flag_clicked = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("RatingBar")
        self.setFixedHeight(38)
        self._rating = 0
        self._flag = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 4, 9, 4)
        layout.setSpacing(0)

        self._stars = []
        for value in range(1, 6):
            button = QToolButton(self)
            button.setObjectName("StarButton")
            button.setText("★")
            button.setFixedSize(22, 28)
            button.setCursor(Qt.PointingHandCursor)
            button.setFocusPolicy(Qt.NoFocus)
            button.setToolTip(f"{value} 星")
            button.clicked.connect(lambda _checked=False, value=value: self.rating_clicked.emit(value))
            layout.addWidget(button)
            self._stars.append(button)

        layout.addSpacing(8)
        self.pick_button = QPushButton("留用", self)
        self.pick_button.setObjectName("FlagButton")
        self.pick_button.setProperty("flag", "pick")
        self.pick_button.setCheckable(True)
        self.pick_button.setCursor(Qt.PointingHandCursor)
        self.pick_button.setFocusPolicy(Qt.NoFocus)
        self.pick_button.setToolTip("留用  P")
        self.pick_button.clicked.connect(self._on_pick)
        layout.addWidget(self.pick_button)

        self.reject_button = QPushButton("淘汰", self)
        self.reject_button.setObjectName("FlagButton")
        self.reject_button.setProperty("flag", "reject")
        self.reject_button.setCheckable(True)
        self.reject_button.setCursor(Qt.PointingHandCursor)
        self.reject_button.setFocusPolicy(Qt.NoFocus)
        self.reject_button.setToolTip("淘汰  X")
        self.reject_button.clicked.connect(self._on_reject)
        layout.addWidget(self.reject_button)

        self.set_state(0, "")
        self.adjustSize()

    def _on_pick(self) -> None:
        self.flag_clicked.emit("" if self._flag == "pick" else "pick")

    def _on_reject(self) -> None:
        self.flag_clicked.emit("" if self._flag == "reject" else "reject")

    def set_state(self, rating: int, flag: str) -> None:
        self._rating = max(0, min(5, int(rating)))
        self._flag = flag if flag in ("pick", "reject") else ""
        for index, button in enumerate(self._stars, start=1):
            button.setProperty("on", index <= self._rating)
            button.style().unpolish(button)
            button.style().polish(button)
        self.pick_button.setChecked(self._flag == "pick")
        self.reject_button.setChecked(self._flag == "reject")
