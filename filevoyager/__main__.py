import argparse
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from filevoyager.window import ExplorerWindow
from filevoyager.shell_bridge import load_thumbnail_image


def main():
    parser = argparse.ArgumentParser(description="FileVoyager")
    parser.add_argument("folder", nargs="?")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("FileVoyager")
    app.setOrganizationName("FileVoyager")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("FileVoyager.ico"))))
    window = ExplorerWindow(args.folder, load_thumbnail_image)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
