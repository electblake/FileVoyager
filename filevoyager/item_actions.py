from itertools import islice
import os
from pathlib import Path
import shutil

from PySide6.QtCore import QEvent, QRegularExpression, QStringListModel, Qt, QTimer
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (
    QCheckBox, QCompleter, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QSpinBox,
    QVBoxLayout,
)


def copy_item(source, destination, replace=False):
    if source.is_dir():
        destination.mkdir()
        with os.scandir(source) as entries:
            for entry in entries:
                copy_item(Path(entry.path), destination / entry.name)
    else:
        with source.open("rb") as incoming, destination.open("wb" if replace else "xb") as outgoing:
            shutil.copyfileobj(incoming, outgoing)
    shutil.copystat(source, destination)


def operation_prompt(ask):
    """Share one file decision across a transfer, including its nested folders."""
    file_choice = None

    def prompt(source, destination, folder):
        nonlocal file_choice
        if folder:
            return ask(source, destination, True)
        if file_choice is None:
            answer = ask(source, destination, False)
            if answer not in ("replace_all", "skip_all"):
                return answer
            file_choice = answer.removesuffix("_all")
        return file_choice

    return prompt


def transfer_item(source, destination, copy_mode, ask, confirm_folder=True):
    if source == destination:
        return True
    exists = destination.exists()
    if exists:
        if (source.is_dir() and destination.is_dir()
                and not source.is_symlink() and not destination.is_symlink()
                and not source.is_junction() and not destination.is_junction()):
            if confirm_folder and ask(source, destination, True) != "merge":
                return False
            return transfer_contents(source, destination, copy_mode, ask, remove_source=not copy_mode)
        answer = ask(source, destination, False)
        if answer == "cancel":
            return False
        if answer == "skip":
            return True
    if copy_mode or source.stat().st_dev != destination.parent.stat().st_dev:
        copy_item(source, destination, replace=exists)
        if not copy_mode:
            if source.is_dir():
                shutil.rmtree(source)
            else:
                source.unlink()
    elif exists:
        source.replace(destination)
    else:
        source.rename(destination)
    return True


def transfer_contents(source, destination, copy_mode, ask, *, remove_source=False):
    with os.scandir(source) as entries:
        for entry in entries:
            if not transfer_item(Path(entry.path), destination / entry.name, copy_mode, ask,
                                 confirm_folder=False):
                return False
    if remove_source:
        with os.scandir(source) as remaining:
            empty = next(remaining, None) is None
        if empty:
            source.rmdir()
    return True


def prepare_destination(paths, destination, ask):
    if destination.is_dir():
        return ask(paths[0], destination, True) == "merge"
    destination.mkdir()
    return True


def transfer_items(paths, destination, copy_mode, ask):
    ask = operation_prompt(ask)
    for source in paths:
        target = destination / source.name
        if copy_mode and source == target:
            stem, suffix = (source.name, "") if source.is_dir() else (source.stem, source.suffix)
            target = destination / f"{stem} - Copy{suffix}"
            number = 2
            while target.exists():
                target = destination / f"{stem} - Copy ({number}){suffix}"
                number += 1
        if not transfer_item(source, target, copy_mode, ask):
            return "Action stopped; remaining items kept in source"


def pack_to_folder(paths, destination, copy_mode, ask):
    ask = operation_prompt(ask)
    if not prepare_destination(paths, destination, ask):
        return "Action cancelled"
    for source in paths:
        if source == destination:
            continue
        if not transfer_item(source, destination / source.name, copy_mode, ask):
            return "Action stopped; remaining items kept in source"


def join_to_folder(paths, destination, copy_mode, ask):
    ask = operation_prompt(ask)
    if not prepare_destination(paths, destination, ask):
        return "Action cancelled"
    for folder in paths:
        if folder != destination and not transfer_contents(folder, destination, copy_mode, ask):
            return "Action stopped; remaining items kept in source"


def flatten_contents(folder, destination):
    with os.scandir(folder) as entries:
        for entry in entries:
            source = Path(entry.path)
            if entry.is_dir(follow_symlinks=False) and not source.is_junction():
                flatten_contents(source, destination)
                source.rmdir()
            elif folder != destination:
                source.rename(destination / source.name)


def flatten_folders(paths):
    for folder in paths:
        flatten_contents(folder, folder)


def pack_history(settings):
    return settings.value("actions/pack_folder_name", [], type=list)


def pack_subfolders(parent, limit):
    with os.scandir(parent) as entries:
        return list(islice((entry.name for entry in entries if entry.is_dir()), limit))


class PackSettingsDialog(QDialog):
    def __init__(self, settings, parent):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Pack to Folder Settings")
        layout = QFormLayout(self)
        self.recent = QSpinBox()
        self.subfolders = QSpinBox()
        for spin, label, key in (
            (self.recent, "&Recent folder names", "actions/pack_recent_limit"),
            (self.subfolders, "&Current subfolders", "actions/pack_subfolder_limit"),
        ):
            spin.setRange(0, 10000)
            spin.setValue(settings.value(key, 100, type=int))
            layout.addRow(label, spin)
        layout.addRow(QLabel("Set a limit to 0 to turn off that source."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def accept(self):
        self.settings.setValue("actions/pack_recent_limit", self.recent.value())
        self.settings.setValue("actions/pack_subfolder_limit", self.subfolders.value())
        self.settings.setValue("actions/pack_folder_name", pack_history(self.settings)[:self.recent.value()])
        super().accept()


class PackToFolderDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Pack to Folder")
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        label = QLabel("Enter the folder &name:")
        layout.addWidget(label)
        self.folder_name = QLineEdit()
        self.folder_name.setValidator(QRegularExpressionValidator(
            QRegularExpression(r'(?!(?:\.|\.\.)$)[^<>:"/\\|?*\x00-\x1f]*[^<>:"/\\|?*\x00-\x1f. ]'), self))
        label.setBuddy(self.folder_name)
        layout.addWidget(self.folder_name)
        self.copy_mode = QCheckBox("&Copy mode (keep the files in the source folders)")
        layout.addWidget(self.copy_mode)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.folder_name.textChanged.connect(lambda: self.buttons.button(
            QDialogButtonBox.StandardButton.Ok).setEnabled(self.folder_name.hasAcceptableInput()))
        layout.addWidget(self.buttons)
        self.folder_name.setFocus()

    def enable_suggestions(self, settings, directory, executor):
        self.recent_limit = settings.value("actions/pack_recent_limit", 100, type=int)
        self.recent = pack_history(settings)[:self.recent_limit]
        if self.recent:
            self.folder_name.setText(self.recent[0])
            self.folder_name.selectAll()
        self.accepted.connect(lambda: self.save_name(settings))
        limit = settings.value("actions/pack_subfolder_limit", 100, type=int)

        def first_edit(text):
            self.folder_name.textEdited.disconnect(first_edit)
            self.start_suggestions(directory, executor, limit)
            self.suggest(text)

        self.folder_name.textEdited.connect(first_edit)

    def start_suggestions(self, directory, executor, limit):
        self.names = QStringListModel(self.recent, self)
        self.completer = QCompleter(self.names, self)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completer.setWidget(self.folder_name)
        self.completer.popup().installEventFilter(self)
        self.completer.activated[str].connect(self.folder_name.setText)
        self.folder_name.textEdited.connect(self.suggest)
        if limit:
            self.scan = executor.submit(pack_subfolders, directory, limit)
            self.poll = QTimer(self)
            self.poll.timeout.connect(self.load_subfolders)
            self.poll.start(15)

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and watched == self.completer.popup() and not watched.currentIndex().isValid()):
            watched.hide()
            self.buttons.button(QDialogButtonBox.StandardButton.Ok).click()
            return True
        return super().eventFilter(watched, event)

    def load_subfolders(self):
        if not self.scan.done():
            return
        self.poll.stop()
        folders = self.scan.result()
        known = {name.casefold() for name in self.recent}
        self.names.setStringList(self.recent + [name for name in folders if name.casefold() not in known])
        if self.isVisible() and self.folder_name.isModified() and self.folder_name.hasFocus():
            self.suggest(self.folder_name.text())

    def suggest(self, text):
        if text:
            self.completer.setCompletionPrefix(text)
            self.completer.complete()
        else:
            self.completer.popup().hide()

    def save_name(self, settings):
        name = self.folder_name.text()
        history = [name] + [other for other in self.recent if other.casefold() != name.casefold()]
        settings.setValue("actions/pack_folder_name", history[:self.recent_limit])
