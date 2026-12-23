"""Installer lifecycle uses a small local ZIP; media tests use the installed DLLs."""

import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from filevoyager.media_runtime import FFMPEG_BIN


class PackagingTests(unittest.TestCase):
    def test_install_reinstall_launch_and_uninstall_preserve_preferences(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "data"
            data.mkdir()
            preferences = data / "FileVoyager.ini"
            preferences.write_text("keep preferences", encoding="utf-8")
            with patch("platformdirs.user_data_path", return_value=data):
                bootstrap = runpy.run_path(str(Path(__file__).resolve().parents[1] / "packaging/bootstrap.py"))
            state = bootstrap["install"].__globals__
            state["install_dir"] = root
            (root / "app-wheel.txt").write_text("filevoyager-test.whl", encoding="utf-8")
            archive_root = FFMPEG_BIN.parent.name
            with zipfile.ZipFile(root / "ffmpeg.zip", "w") as archive:
                archive.writestr(archive_root + "/bin/ffmpeg.exe", b"test payload")
                archive.writestr(archive_root + "/LICENSE", "license")
            # Exercise the real filesystem lifecycle without installing Python packages.
            with patch("venv.EnvBuilder") as builder, patch("subprocess.run") as run:
                state["environment"].mkdir()
                with patch("sys.argv", ["bootstrap.pyz", "install", "--install-in-explorer"]):
                    bootstrap["install"]()
                run.assert_called_with(
                    [str(data / "venv/Scripts/python.exe"), "-I", "-m", "filevoyager.integrations"],
                    check=True,
                )
                with patch("sys.argv", ["bootstrap.pyz", "install"]):
                    bootstrap["install"]()
                self.assertEqual(builder.return_value.create.call_count, 2)
                self.assertEqual(run.call_count, 5)
                self.assertTrue(all(call.kwargs["check"] for call in run.call_args_list))
                self.assertIn("--require-hashes", run.call_args_list[0].args[0])
                self.assertIn("--no-deps", run.call_args_list[1].args[0])
                with patch("sys.argv", ["bootstrap.pyz", "run", "--debug", "C:/Pictures"]):
                    bootstrap["run"]()
                self.assertEqual(run.call_args.args[0], [
                    str(data / "venv/Scripts/pythonw.exe"), "-I", "-m", "filevoyager", "--debug", "C:/Pictures",
                ])
                self.assertEqual(run.call_args.kwargs["env"]["FILEVOYAGER_LAUNCHER_PID"], str(os.getpid()))
            payload = state["ffmpeg"] / archive_root
            self.assertEqual((payload / "bin/ffmpeg.exe").read_bytes(), b"test payload")
            self.assertEqual((payload / "LICENSE").read_text(), "license")
            self.assertEqual(state["environment"].parent, state["ffmpeg"].parent.parent)
            bootstrap["uninstall"]()
            self.assertFalse(state["environment"].exists())
            self.assertFalse(state["ffmpeg"].exists())
            self.assertEqual(preferences.read_text(), "keep preferences")

    def test_shell_icons_use_current_artwork_on_every_install(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / "packaging/installer.iss").read_text()
        self.assertIn(r'#define IconSource "..\filevoyager\FileVoyager.ico"', script)
        self.assertIn('GetSHA256OfFile(SourcePath + IconSource)', script)
        self.assertIn(r'#define IconPath "{app}\" + IconName', script)
        self.assertIn('SetupIconFile={#IconSource}', script)
        self.assertIn('UninstallDisplayIcon={#IconPath}', script)
        files = script.split("[Files]")[1].split("[Tasks]")[0]
        self.assertIn('Source: "{#IconSource}"; DestDir: "{app}"; DestName: "{#IconName}"; Flags: ignoreversion',
                      files.splitlines())

    def test_shortcuts_keep_launcher_and_refresh_only_selected_icons(self):
        script = (Path(__file__).resolve().parents[1] / "packaging/installer.iss").read_text()
        icons = script.split("[Icons]")[1].split("[Run]")[0].strip().splitlines()
        self.assertEqual(len(icons), 2)
        self.assertIn('Flags: unchecked', next(line for line in script.splitlines()
                                              if line.startswith('Name: "desktopicon";')))
        for folder in ("autoprograms", "autodesktop"):
            path = "{" + folder + r"}\{#MyAppName}"
            link = next(line for line in icons if line.startswith(f'Name: "{path}";'))
            self.assertIn('IconFilename: "{#IconPath}"', link)
            self.assertIn(r'Filename: "{app}\runtime\tools\pythonw.exe"', link)
            self.assertIn(r'Parameters: "-I ""{app}\bootstrap.pyz"" run"', link)
            self.assertEqual("Tasks: desktopicon" in link, folder == "autodesktop")
            self.assertIn(f"SHChangeNotify(SHCNE_UPDATEITEM, SHCNF_PATHW, ExpandConstant('{path}.lnk'), 0)", script)
        self.assertIn("if CurStep = ssPostInstall then", script)
        self.assertRegex(script, r"if WizardIsTaskSelected\('desktopicon'\) then\s+SHChangeNotify\([^\n]+autodesktop")

    def test_explorer_task_is_opt_in_and_independent_of_desktop_icon(self):
        script = (Path(__file__).resolve().parents[1] / "packaging/installer.iss").read_text()
        tasks = script.split("[Tasks]")[1].split("[Icons]")[0]
        self.assertIn('Name: "desktopicon";', tasks)
        explorer = next(line for line in tasks.splitlines() if line.startswith('Name: "explorer";'))
        self.assertIn('Description: "Install in File Explorer"', explorer)
        self.assertEqual(set(explorer.split("Flags:")[1].split()), {"unchecked", "checkedonce"})
        self.assertIn('Name: "{autodesktop}', script)
        self.assertIn("Tasks: desktopicon", script)
        self.assertIn("AfterInstall: InstallFileVoyager", script)
        self.assertRegex(script, r"if WizardIsTaskSelected\('explorer'\) or\s+"
                                 r"RegKeyExists\(HKCU, 'Software\\Classes\\Directory\\shell\\{#MyAppName}\\command'\) then\s+"
                                 r"RunBootstrap\('install --install-in-explorer'\)\s+"
                                 r"else\s+RunBootstrap\('install'\);")

    def test_installer_payload_matches_runtime_and_verifies_download(self):
        script = (Path(__file__).resolve().parents[1] / "packaging/installer.iss").read_text()
        launches = [line for line in script.splitlines() if 'bootstrap.pyz"" run' in line]
        self.assertEqual(len(launches), 3)
        for launch in launches:
            self.assertIn(r'tools\pythonw.exe"', launch)
        entry = next(line for line in script.splitlines() if 'DestName: "ffmpeg.zip"' in line)
        self.assertIn(FFMPEG_BIN.parent.name + ".zip", entry)
        self.assertIn('Hash: "8d31e162f1616e37aab3fa2db991b97e1b8dbeb1c8465fd81a81be16ff91b328"', entry)
        self.assertIn("external download ignoreversion deleteafterinstall", entry)
