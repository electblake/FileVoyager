"""Local file sizes use decimal KB, MB and GB, with inclusive lower bounds."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QMenu, QPushButton, QVBoxLayout, QWidget, QWidgetAction


LIMITS = (
    ("Under 100 KB", 0, 100_000),
    ("100 KB to <1 MB", 100_000, 1_000_000),
    ("1 to <10 MB", 1_000_000, 10_000_000),
    ("10 to <100 MB", 10_000_000, 100_000_000),
    ("100 to <500 MB", 100_000_000, 500_000_000),
    ("500 MB to <1 GB", 500_000_000, 1_000_000_000),
    ("1 to <5 GB", 1_000_000_000, 5_000_000_000),
    ("5 to <25 GB", 5_000_000_000, 25_000_000_000),
    ("25 GB and up", 25_000_000_000, float("inf")),
)


class SizeFilter(QPushButton):
    changed = Signal(tuple)

    def __init__(self):
        super().__init__("All sizes")
        self.setAccessibleName("File size")
        menu = QMenu(self)
        self.setMenu(menu)
        menu.addAction("All sizes", self.clear)
        menu.addAction("25 GB and up", lambda: self.choose(len(LIMITS) - 1))
        menu.addSeparator()
        panel = QWidget()
        layout = QVBoxLayout(panel)
        self.checks = []
        for label, low, high in LIMITS:
            check = QCheckBox(label)
            check.clicked.connect(self.update_ranges)
            layout.addWidget(check)
            self.checks.append(check)
        action = QWidgetAction(menu)
        action.setDefaultWidget(panel)
        menu.addAction(action)

    def clear(self):
        self.choose(None)

    def choose(self, index):
        for i, check in enumerate(self.checks):
            check.setChecked(i == index)
        self.update_ranges()

    def update_ranges(self):
        selected = [i for i, check in enumerate(self.checks) if check.isChecked()]
        if not selected or len(selected) == len(LIMITS):
            selected = []
            label = "All sizes"
        elif len(selected) == 1:
            label = LIMITS[selected[0]][0]
        else:
            label = f"{len(selected)} size ranges"
        self.setText(label)
        self.changed.emit(tuple(LIMITS[i][1:] for i in selected))
