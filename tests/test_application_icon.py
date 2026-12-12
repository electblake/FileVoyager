import sys
from unittest.mock import patch

from PySide6.QtCore import QSettings, QSize
from support import QtCase

from filevoyager import __main__ as entry
from filevoyager.preferences import FolderPreferences
from filevoyager.window import ExplorerWindow


class ApplicationIconTests(QtCase):
    def test_startup_sets_explorer_icon(self):
        self.addCleanup(self.app.setWindowIcon, self.app.windowIcon())
        self.addCleanup(self.app.setApplicationName, self.app.applicationName())
        self.addCleanup(self.app.setOrganizationName, self.app.organizationName())
        settings = QSettings(str(self.root / "icon.ini"), QSettings.Format.IniFormat)

        def create_window(folder, loader):
            self.window = ExplorerWindow(folder, loader, preferences=FolderPreferences(settings))
            self.addCleanup(self.window.close)
            return self.window

        with (
            patch.object(entry, "configure_output") as output,
            patch.object(sys, "argv", ["filevoyager", str(self.root)]),
            patch("PySide6.QtWidgets.QApplication", return_value=self.app),
            patch.object(self.app, "exec", return_value=0),
            patch("filevoyager.window.ExplorerWindow", create_window),
        ):
            entry.main()
            output.assert_called_once_with(False)
        icon = self.window.windowIcon()
        self.assertEqual(icon.cacheKey(), self.app.windowIcon().cacheKey())
        for size in (16, 32):
            self.assertIn(QSize(size, size), icon.availableSizes())
            self.assertFalse(icon.pixmap(size, size).isNull())
