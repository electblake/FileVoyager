import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from filevoyager import __main__ as entry


class StartupDiagnosticsTests(unittest.TestCase):
    def test_windowed_launch_appends_diagnostics_without_console(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(entry, "user_data_path", return_value=Path(directory)),
            patch.object(entry, "windll") as windows,
            patch.object(sys, "stdout"),
            patch.object(sys, "stderr"),
        ):
            windows.kernel32.GetConsoleWindow.return_value = 0
            log = Path(directory) / "FileVoyager.log"
            log.write_text("previous\n", encoding="utf-8")
            entry.configure_output(False)
            with sys.stderr:
                print("diagnostic", file=sys.stderr)
                self.assertIs(sys.stdout, sys.stderr)
            windows.kernel32.AllocConsole.assert_not_called()
            self.assertEqual(log.read_text(encoding="utf-8"), "previous\ndiagnostic\n")

    def test_debug_launch_connects_output_to_a_new_console(self):
        with (
            patch.object(entry, "windll") as windows,
            patch("builtins.open") as stream,
            patch.object(sys, "stdout"),
            patch.object(sys, "stderr"),
        ):
            windows.kernel32.GetConsoleWindow.return_value = 0
            entry.configure_output(True)
            windows.kernel32.AllocConsole.assert_called_once_with()
            self.assertEqual(stream.call_args.args[0], "CONOUT$")
            self.assertIs(sys.stderr, stream.return_value)
            self.assertIs(sys.stdout, sys.stderr)
