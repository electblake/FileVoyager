from unittest.mock import patch

from PySide6.QtCore import QItemSelection, QItemSelectionModel, QSettings
from support import QtCase

from filevoyager.preferences import FolderPreferences
from filevoyager.window import ExplorerWindow


class PackScrollTests(QtCase):
    def test_pack_preserves_source_view(self):
        for name in ("details", "grid", "masonry"):
            folder = self.root / name
            folder.mkdir()
            for number in range(800):
                (folder / f"{number:04}.txt").touch()
            settings = QSettings(str(self.root / f"{name}.ini"), QSettings.Format.IniFormat)
            window = ExplorerWindow(str(folder), None, preferences=FolderPreferences(settings))
            self.addCleanup(window.close)
            window.show()
            self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
            window.view_mode.setCurrentText(name.title())
            view = window.views.currentWidget()
            self.wait_for(lambda: not window.pending_restore)
            bar = view.verticalScrollBar()

            def item(row):
                return window.model.index(row, 0, view.rootIndex())

            def settled():
                return (window.action_future is None and window.files.future is None
                        and window.files.applying is None and not window.files.pending
                        and not window.pending_restore
                        and (view is window.details or window.grid.layout_complete))

            for case, count, target in (("single", 1, "New"), ("batch", 35, "New"),
                                        ("batch", 35, "Other"), ("single", 1, "Other"),
                                        ("viewport", 100, "New"), ("end", 100, "Other")):
                with self.subTest(view=name, case=case, target=target):
                    total = window.model.rowCount(view.rootIndex())
                    position = bar.maximum() if case == "end" else bar.maximum() // 2
                    bar.setValue(position)
                    top = view.rowAt(0) if name == "details" else view.candidate_rows()[0]
                    start = {"single": top + 2, "batch": top - count, "viewport": top,
                             "end": total - count}[case]
                    anchor = item(top + count if case == "viewport" else top)
                    filename = anchor.data()
                    y = view.visualRect(item(top)).top()
                    window.selection.setCurrentIndex(item(start), QItemSelectionModel.SelectionFlag.NoUpdate)
                    window.selection.select(QItemSelection(item(start), item(start + count - 1)),
                                            QItemSelectionModel.SelectionFlag.ClearAndSelect
                                            | QItemSelectionModel.SelectionFlag.Rows)
                    bar.setValue(position)
                    destination = folder / target
                    expected = total - count + int(not destination.exists())
                    window.show_pack_dialog()
                    window.pack_dialog.folder_name.setText(target)
                    with patch.object(window.folder_merge, "ask", return_value="merge"):
                        window.pack_dialog.accept()
                        self.wait_for(lambda: settled() and window.model.rowCount(view.rootIndex()) == expected)
                    if case == "end":
                        self.assertEqual(bar.value(), bar.maximum())
                    else:
                        index = window.model.mapFromSource(window.files.index(str(folder / filename)))
                        self.assertTrue(index.isValid())
                        self.assertEqual(view.visualRect(index).top(), y)
            self.doCleanups()
