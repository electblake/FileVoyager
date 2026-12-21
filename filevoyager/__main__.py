import argparse
import logging
import sys
from ctypes import windll
from pathlib import Path

from platformdirs import user_data_path


def configure_output(debug):
    if windll.kernel32.GetConsoleWindow():
        return
    if debug:
        windll.kernel32.AllocConsole()
        sys.stdout = sys.stderr = open("CONOUT$", "w", encoding="utf-8", buffering=1)
    else:
        directory = user_data_path("FileVoyager", appauthor=False, ensure_exists=True)
        sys.stdout = sys.stderr = (directory / "FileVoyager.log").open("a", encoding="utf-8", buffering=1)


def main():
    parser = argparse.ArgumentParser(description="FileVoyager")
    parser.add_argument("--debug", action="store_true", help="Show diagnostics in a console")
    parser.add_argument("folder", nargs="?")
    args = parser.parse_args()
    configure_output(args.debug)
    diagnostics = logging.StreamHandler(sys.stderr)
    diagnostics.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(diagnostics)

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from filevoyager.window import ExplorerWindow
    from filevoyager.shell_bridge import load_thumbnail_image

    app = QApplication(sys.argv[:1])
    app.setApplicationName("FileVoyager")
    app.setOrganizationName("FileVoyager")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("FileVoyager.ico"))))
    window = ExplorerWindow(args.folder, load_thumbnail_image)
    window.show()
    result = app.exec()
    logging.getLogger().removeHandler(diagnostics)
    diagnostics.close()
    return result


if __name__ == "__main__":
    sys.exit(main())
