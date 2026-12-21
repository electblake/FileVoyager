import qt_themes
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QDialogButtonBox, QFormLayout


# Silver wordmark, gunmetal hull, cyan lights and red engine accents from assets/.
VOYAGER = qt_themes.Theme(
    primary=QColor("#35D9F5"), secondary=QColor("#FF7979"),
    magenta=QColor("#D795EB"), red=QColor("#FF7979"), orange=QColor("#FFAA70"),
    yellow=QColor("#F6CF75"), green=QColor("#6CD6AA"), cyan=QColor("#35D9F5"),
    blue=QColor("#63AFFF"), text=QColor("#E2E7EF"), subtext1=QColor("#CDD5DF"),
    subtext0=QColor("#B7C2D0"), overlay2=QColor("#B2BDCE"), overlay1=QColor("#99A8BA"),
    overlay0=QColor("#66788C"), surface2=QColor("#415368"), surface1=QColor("#354456"),
    surface0=QColor("#2B3746"), base=QColor("#222C38"), mantle=QColor("#171F29"),
    crust=QColor("#101720"),
)


def available_themes():
    themes = qt_themes.get_themes()
    themes["Voyager"] = VOYAGER
    return themes


def theme_name(settings):
    return settings.value("appearance/theme", "modern_dark", type=str)


def set_theme(name, themes, *, style):
    theme = themes[name]
    qt_themes.set_theme(theme, style=style)
    if name in ("modern_dark", "Voyager"):
        # qt_themes darkens inactive selections without changing their dark text.
        palette = QApplication.palette()
        palette.setColor(QPalette.ColorGroup.Inactive, QPalette.ColorRole.HighlightedText, theme.text)
        if name == "Voyager":
            palette.setColor(QPalette.ColorGroup.Inactive, QPalette.ColorRole.Highlight, QColor("#17667D"))
            palette.setColor(QPalette.ColorRole.Link, theme.primary)
            palette.setColor(QPalette.ColorRole.LinkVisited, theme.red)
        QApplication.setPalette(palette)


class ThemeDialog(QDialog):
    def __init__(self, themes, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Theme")
        self.themes = themes
        self.settings = settings
        layout = QFormLayout(self)
        self.theme = QComboBox()
        self.theme.addItems(sorted(themes))
        self.theme.setCurrentText(theme_name(settings))
        layout.addRow("&Theme:", self.theme)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Close)
        self.buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply_theme)
        self.buttons.rejected.connect(self.reject)
        layout.addRow(self.buttons)

    def apply_theme(self):
        name = self.theme.currentText()
        set_theme(name, self.themes, style=None)
        self.settings.setValue("appearance/theme", name)
        self.settings.sync()
