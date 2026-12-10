"""Consistent scrollable dropdowns throughout RL Macro."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QListView, QAbstractItemView

class LimitedComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        view = QListView(self)
        view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerItem)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setView(view)
        # Force a list popup rather than the native menu-style popup, which
        # can ignore maxVisibleItems for non-editable combo boxes.
        self.setStyleSheet("QComboBox { combobox-popup: 0; }")
        self.setMaxVisibleItems(15)
