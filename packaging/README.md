# Windows installer

Setup installs a private Python 3.12.10 runtime, creates a virtual environment using platformdirs, and installs FileVoyager's wheel, locked dependencies, and FFmpeg. It does not freeze the application or include the project directory. An internet connection to NuGet, PyPI, and GitHub is required during installation.

## Build

On Windows x64 with Python 3.12, uv, and Inno Setup 6.7.3, run from the repository root:

```powershell
uv sync --locked
$env:QT_QPA_PLATFORM='offscreen'
uv run --locked python -m unittest discover -s tests -v
uv run python packaging\build.py 'C:\Users\shoji\AppData\Local\Programs\Inno Setup 6\ISCC.exe'
```

Supply the actual installed compiler path. `pyproject.toml` supplies the wheel and installer version. `uv.lock` supplies all runtime versions and hashes. `uv export --locked` generates the installer requirements. The bootstrap zipapp contains only the installation script, platformdirs, and its license. Build products are ignored by Git. The output is `dist/installer/FileVoyager-Windows-x64-Setup-0.15.2.exe`.

## Installation and updates

1. Inno Setup downloads the official PSF Windows x64 Python 3.12.10 NuGet archive, verifies its pinned SHA-256, and extracts it below `{app}/runtime`. Python is not registered globally and PATH is not modified.
2. The private interpreter runs `bootstrap.pyz install`. `platformdirs.user_data_path('FileVoyager', appauthor=False) / 'venv'` selects `%LOCALAPPDATA%\FileVoyager\venv` on Windows.
3. Python's `venv` module creates the environment with pip. Pip installs wheel-only dependencies directly from `https://pypi.org/simple`, with exact versions and required hashes. Pip configuration is isolated and retries are disabled. The local FileVoyager wheel is installed with dependency resolution disabled because dependencies were already installed from the lock.
4. Setup passes `--install-in-explorer` when you select **Install in File Explorer** or already have the FileVoyager folder command registered. After installing the wheel, the private environment runs `python.exe -I -m filevoyager.integrations` to register the same per-user menus as **Help → Install in File Explorer**. This refreshes older commands that launched a console. New installations leave the task unchecked by default.
5. Setup installs the same FileVoyager.ico used by the app with a filename derived from its SHA-256. A change in artwork gets a new Shell cache key even for a same-version rebuild. Each install rewrites the icon, points the Start menu shortcut, selected desktop shortcut and Installed apps entry to it, and notifies the Shell of updated shortcuts.
6. Start menu and optional desktop shortcuts invoke the bootstrap launcher, using `pythonw.exe`. It runs the venv's `pythonw.exe -I -m filevoyager`. Append `--debug` after `run` for a diagnostic console. Normal GUI launches append Python output to `%LOCALAPPDATA%\FileVoyager\FileVoyager.log`. File Explorer context menu entries use the wheel's GUI launcher.

Inno Setup also downloads the pinned Gyan FFmpeg 9.0.2 Windows x64 shared ZIP and verifies its SHA-256. Before creating the venv, the bootstrap extracts the complete archive, including its license and documentation, into `platformdirs.user_data_path('FileVoyager', appauthor=False) / 'tools/ffmpeg'`. The executable is `%LOCALAPPDATA%\FileVoyager\tools\ffmpeg\ffmpeg-9.0.2-full_build-shared\bin\ffmpeg.exe`; ffprobe and ffplay are in the same directory. This shares the venv's application-data root. Setup deletes the temporary ZIP when installation finishes. System PATH is unchanged. Before creating a media player, the app loads the FFmpeg DLLs by absolute path from this directory and selects Qt's FFmpeg backend. This also applies to source launches; missing native dependencies fail at the DLL load. Qt 6.12 and this FFmpeg build use the same library ABI majors (avcodec/avformat 63, avutil 61, swresample 7, swscale 10).

Installation is per-user without elevation, defaults to `%LOCALAPPDATA%\Programs\FileVoyager`, and keeps the stable `FileVoyager.Desktop` AppId. Reinstalling updates the same environment from the supplied requirements and wheel. Do not move the installed private Python directory: the venv refers to it.

The approved Inno exit-code check reports failure when environment creation or pip installation fails, returns a nonzero Setup exit code, disables post-install launch, and retains original command output in the setup log. The wizard displays installation failure; the uninstaller can remove the incomplete installation. There are no retries, alternate indexes, fallback interpreters, or custom recovery. On 2026-10-31 the user explicitly authorized this exit-code check as an exception to the project's custom-error-path restriction and requested venv installation in place of the Inno skill's default frozen-bundle workflow.

Close FileVoyager before reinstalling or uninstalling. Uninstall removes the venv, the owned `tools/ffmpeg` directory, and the private interpreter. Folder preferences at `%LOCALAPPDATA%\FileVoyager\FileVoyager.ini` remain. The venv is application-owned; manually installed packages inside it are also removed. No system Python installation is modified.

Silent installation: `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG="install.log"`. Post-install launch is skipped in silent mode. Setup logging is enabled automatically; provide `/LOG` to choose a known path.

## Dependency sources

| Component | Source and ownership |
| --- | --- |
| Python 3.12.10 x64 | PSF NuGet `python` package, downloaded by Inno into the private application directory |
| FFmpeg 9.0.2 x64 shared | Gyan's GPLv3 shared build, downloaded from its GitHub release into the platformdirs-managed `tools/ffmpeg` directory |
| platformdirs 4.14.2 | MIT-licensed bootstrap module; also installed in the venv from PyPI |
| Qt for Python Community 6.12.0 | Public PyPI PySide6, Essentials, Addons and shiboken6; metadata declares LGPL/GPL licensing |
| Qt PDF / WebEngine 6.12.0.140 | Transitive public PyPI dependencies installed with PySide6 |
| qt-themes 0.4.1 | MIT-licensed theme palettes installed from a pinned PyPI wheel |
| comtypes 1.4.17, NumPy 2.5.4, Pillow 13.0.0 | Public PyPI wheels installed with their native libraries, metadata and notices |
| FileVoyager 0.4.4 | Locally built wheel, including the Spectra-derived processors and their license |
| scikit-learn 1.9.1, SciPy 1.18.1 and their dependencies | Public PyPI wheels for vector comparisons and DBSCAN neighbor queries |
| Windows Shell / COM / GDI | Operating-system APIs; not installed by Setup |

Python URL: `https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg`.
SHA-256: `0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8`.
Extracted size: 39,200,793 bytes. The archive includes Python, pip, venv and license files under `tools`.

FFmpeg URL: `https://github.com/GyanD/codexffmpeg/releases/download/9.0.2/ffmpeg-9.0.2-full_build-shared.zip`.
SHA-256: `8d31e162f1616e37aab3fa2db991b97e1b8dbeb1c8465fd81a81be16ff91b328`.
Download size: 99,899,672 bytes. Distributor: https://www.gyan.dev/ffmpeg/builds/.

See [open-source notices](OPEN-SOURCE-NOTICES.md). The prior commercial-only interpretation based on `LicenseRef-Qt-Commercial.txt` was incorrect: the public PyPI packages explicitly declare the open-source licensing alternatives. The installer is unsigned.

## Release verification

VM testing was explicitly waived by the user on 2026-10-31. Host installation tests do not establish compatibility with a clean Windows machine. Verify compilation, host silent installation, the installed wheel's tests, launch, same-version reinstall, uninstall, and preference preservation before publishing. This is the first published installer; a previous-release upgrade cannot yet be tested.

Verified on 2026-10-31: all 29 source tests and all 29 installed-wheel tests passed. Host silent install, same-version reinstall, final clean install and uninstall returned 0. Preferences survived uninstall byte-for-byte. A deliberate venv creation failure returned 1 and retained the original traceback. Uninstalling while the smoke-test app was still running failed on a locked DLL; after stopping the test processes, cleanup returned 0.

The installed native-thumbnail benchmark completed 193 requests with zero failures. The final 10,000-item synthetic benchmark measured 17.19 ms maximum scrolling heartbeat gap, 36.16 ms warm navigation, and 176.72 MiB peak working set; the same-session baseline was 16.21 ms, 38.68 ms, and 177.04 MiB. A preceding run was slower, so these are workload-specific observations, not latency guarantees. The scroll-restoration test exposed a stale scrollbar-range race; the grid now updates geometry before announcing layout completion.

The 0.1.1 unsigned installer is 2,632,406 bytes, SHA-256 `4da45cb18e6d01a6cf50f12674ab86ee57d47cf00c69dd456b0e4716698e104b`.

Release 0.1.2 changes version metadata only. Its wheel contents and runtime dependency lock were compared with 0.1.1, and its installer was compiled without launching the application or running installation again. Each GitHub release includes its own SHA-256 checksum asset.

Release 0.1.4 includes the similarity dock and DBSCAN sorting. All 46 tests passed with the offscreen Qt platform; the staged wheel matched project sources, all exported dependencies were pinned with hashes, and Inno Setup compilation and version checks passed. No installer execution or upgrade/uninstall lifecycle testing was performed for this release. The release includes an installer SHA-256 checksum asset.

Release 0.1.5 adds Preview Detail with video playback and seeking, thumbnail-based media similarity, and QSettings application-state restoration. All 54 tests passed with the offscreen Qt platform. Wheel/source matching, metadata, locked dependency hashes, Inno Setup compilation, and installer product-version checks passed. The installer remains unsigned; no installer execution or upgrade/uninstall lifecycle testing was performed for this release. The release includes an installer SHA-256 checksum asset.

Release 0.1.6 adds the platformdirs-managed FFmpeg shared runtime and faster regression suite. All 54 tests passed before the version bump; the release wheel has identical application payloads and dependency pins to that tested build. Wheel/source matching, bootstrap contents, lock consistency, Inno compilation, installer version, and SHA-256 checks passed. The installer remains unsigned. The isolated bootstrap lifecycle was tested; full Setup execution was not performed.

Release 0.1.7 adds configurable shortcuts, folder merge conflict prompts, and item context menus with Pack to Folder and Flatten. All 72 tests passed offscreen. Source launch imports, wheel/source matching, bootstrap contents, unchanged dependency pins, Inno compilation, and installer version checks passed. The installer remains unsigned; Setup and upgrade/uninstall execution were not performed. The release includes an installer SHA-256 checksum asset.

Release 0.1.8 adds Alt-drag shortcuts and improves large-folder loading, scrolling, selection, and navigation. All 83 tests passed before the version bump. The release wheel matched all 31 tested source modules; bootstrap contents, unchanged dependency pins, exported hashes, Inno compilation, installer version, and SHA-256 checks passed. The installer remains unsigned; Setup and upgrade/uninstall execution were not repeated.

Release 0.2.0 combines Join to Folder, persistent theme selection, Qt navigation icons, F5 refresh, and reliable updates after file actions. All 91 tests passed offscreen. The wheel matched all 32 source modules, with qt-themes 0.4.1 as the only added runtime dependency. Bootstrap contents, exported dependency hashes, Inno compilation, installer version, and SHA-256 checks passed. The installer remains unsigned; full Setup and upgrade/uninstall execution were not repeated.

Release 0.3.0 adds File Explorer integration, clipboard commands, drag-to-move, and shared conflict handling. All 116 tests passed before the version-only release changes. The wheel matched all 35 tested source modules and the application icon; dependency pins were unchanged. Bootstrap contents, exported hashes, Inno compilation, installer product version, and SHA-256 checks passed. The installer remains unsigned; Setup and upgrade/uninstall execution were not repeated.

Release 0.4.0 adds expandable Windows folder shortcuts, branch-preserving navigation, correct shortcut file actions, and a bounded target cache. All 121 tests passed offscreen. The wheel matched all 36 tested source modules and the icon; dependency pins were unchanged. Wheel imports, bootstrap contents, all 17 hashed requirements, Inno compilation, installer product version, and SHA-256 checks passed. The installer remains unsigned; full Setup and upgrade/uninstall execution were not repeated. See [shortcut regression validation](../docs/shortcut-regression-validation.md) for functional coverage and measured performance limits.

Release 0.4.1 fixes preview races during file operations and restores previews after refresh. All 123 tests passed before the version-only release changes. The wheel matched all 36 tested source modules and the icon; dependency pins were unchanged. Bootstrap contents, all 17 hashed requirements, Inno compilation, installer product version, and SHA-256 checks passed. The installer remains unsigned; full Setup and upgrade/uninstall execution were not repeated.

Release 0.4.2 adds the Edit clipboard menu, live Paste availability, and cut-item dimming in Details, Grid, and the folder tree. All 127 tests passed before the version-only release changes, including partial-cut clipboard state and selection-expansion checks. The wheel matched all 36 tested source modules and the icon; dependency pins were unchanged. Bootstrap contents, all 17 hashed requirements, Inno compilation, installer product version, and SHA-256 checks passed. The installer remains unsigned; full Setup and upgrade/uninstall execution were not repeated.

Release 0.4.3 fixes missing-file thumbnail requests and broken shortcut folder scans. Reused the recent 131-test pass, including the new eligibility and deleted-target regressions; no full-suite rerun was required for version and documentation changes. The release wheel matched all tested source modules and the icon; dependency pins were unchanged. Bootstrap contents, Inno compilation, installer product version, and SHA-256 checks passed. The installer remains unsigned; full Setup execution was not repeated. Shell extraction failures for existing unsupported or invalid media remain outside this fix.

Release 0.4.4 remembers separate Pack to Folder and Join to Folder names through QSettings. All 19 item-action tests passed; a focused dialog check verified independent names, persisted settings reload, selected restored text, enabled OK, and cancellation preserving the saved name. The release wheel matched all 36 source modules and the icon; dependency pins were unchanged. Bootstrap contents, installer compilation, product version, and SHA-256 were verified. Testing was limited to affected areas as requested; full Setup execution was not repeated. The installer remains unsigned.

Release 0.4.5 adds the Open in File Explorer button, moves action messages to the status bar, and fixes dangling symlink scans and repeated scan errors. Reused the recent 9 model-test and 19 item-action-test passes, Explorer button click/navigation checks, and successful live home-folder scan. The browser suite passed 23 of 24 tests; the folder-rename conflict dialog test timed out in the suite but passed alone. The release wheel matched all 36 source modules and the icon; dependency pins were unchanged. Bootstrap contents, installer compilation, product version, and SHA-256 were verified. No full-suite or Setup execution was repeated. The installer remains unsigned.

Release 0.4.6 fixes the running application icon, inline renames during folder refreshes, and Select mode in Grid and Details. All 135 tests passed. The wheel matched all 36 source modules and the application icon. The bootstrap script matched its source, and dependency pins were unchanged. Inno Setup compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.4.7 adds suggestions and remembered merge decisions to Pack to Folder. The source view now keeps its scroll position after moves. All 139 tests passed. The wheel matched all 36 source modules and the application icon. The bootstrap script matched its source, and dependency pins were unchanged. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.4.8 opens FileVoyager without a terminal by default and adds `--debug` for console diagnostics. All 141 tests passed. The wheel matched all 36 source modules and the application icon. The bootstrap script matched its source, and dependency pins were unchanged. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.4.9 adds optional File Explorer integration to Windows Setup and updates the README for first-time users. All 142 tests passed. The wheel matched all 36 source modules and the application icon. The bootstrap script matched its source, and dependency pins were unchanged. Inno Setup compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.5.0 adds per-folder selection memory and bulk selection controls. All 144 tests passed. The wheel matched all 36 source modules and the application icon. The bootstrap script matched its source. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.6.0 adds grid sorting and image orientation filters. All 150 tests passed. A separate 3,000-entry grid test verified orientation counts and selection after sorting. The wheel matched all 36 source modules and the application icon. The bootstrap script matched its source. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.6.1 adds Open in File Explorer and Copy as Path to the grid menu. All 152 tests passed. Grid menu tests checked the Explorer launch command and clipboard contents in Qt’s offscreen environment. The wheel matched all 36 source modules and the application icon. The bootstrap script matched its source. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.7.0 adds Masonry, aligned Grid thumbnails and shared view controls. All 156 tests passed. Grid and Masonry were also exercised with 10,002 entries and cold and warm application thumbnail caches using the Windows Shell. The wheel matched all 37 source modules and the application icon. The bootstrap script matched its source. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.7.1 adds Replace All and Skip All for file conflicts. All 160 tests passed. Separate keyboard checks confirmed that Enter skips one file and Escape cancels. The wheel matched all 37 source modules and the application icon. The bootstrap script matched its source. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.7.2 adds the optional Voyager theme and makes modern_dark the default. All 162 tests passed. Fresh processes verified the first-launch default and restored Voyager and github_light preferences. Native Windows renders were checked in Details, Grid, Masonry, the item menu and the Theme dialog. The wheel matched all 37 source modules and the application icon. The bootstrap script matched its source. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.7.3 pairs the view and thumbnail size menus and fixes Masonry layout for rotated photos. All 164 tests passed. Native Windows checks confirmed variable tile heights for rotated JPEGs and uniform Grid rows. A separate 10,002-entry run covered scrolling with cold and warm thumbnail caches and rapid navigation. The wheel matched all 37 source modules and the application icon. The bootstrap script matched its source. Inno Setup compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.8.0 adds Length sorting. All 167 tests passed. Tests verified both directions across all three views with still images, a 10-second video and a two-minute video. A separate run with 10,000 images and 60 videos verified the order and reuse of cached durations. The wheel matched all 37 source modules and the application icon. The bootstrap script matched its source. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 checksum were verified. The installer is unsigned. Setup was not run.

Release 0.8.1 fixes Masonry for video thumbnails and fills large viewports. All 169 tests passed, including a viewport with 150 videos. The packaged wheel was exercised with Windows Shell thumbnails in Qt’s offscreen environment. Tests covered 120 videos and a separate 56-item mixed folder, all three thumbnail sizes, shortest-column placement, hit testing, scrolling and rapid navigation. All 37 modules, the icon and the bootstrap script matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 were verified. The installer is unsigned. Setup was not run.

Release 0.9.0 adds the Activity dock and live status messages. All 176 tests passed. The seven Activity tests also passed against the packaged wheel using the installed Python runtime and Qt’s offscreen environment. Checks covered dock persistence, log retention, independent queue controls and status priority. A separate run verified rapid navigation, refresh, sorting and progress counts with two 10,000-entry folders. All 38 modules, the icon and the bootstrap script matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer. Its product version and SHA-256 were verified. The installer is unsigned. Setup was not run.

Release 0.10.0 adds media progress to Activity. All 180 tests passed. The four media Activity tests also passed against the packaged wheel. A 10,040-entry Windows stress test exercised cold and warm thumbnails, Masonry, navigation and video duration sorting. All 38 Python modules, the icon and the bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.10.0. The installer is unsigned. Setup was not run.

Release 0.10.1 updates Masonry and the file toolbar. All 181 tests passed. Three toolbar and Masonry tests also passed against the packaged wheel. Native Windows checks covered 900 and 1,500 pixel windows with Select on and off. From all three Grid sizes, the rendered Masonry viewport matched manually choosing Large pixel for pixel. All 38 Python modules, the icon and the bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.10.1. The installer is unsigned. Setup was not run.

Release 0.11.0 adds file operation progress and Stop to Activity. All 187 tests passed. The six new transfer tests also passed against the packaged wheel. Native Windows checks verified Pack progress and Stop. An interrupted 2,048-file move between volumes left 150 files at the destination and 1,898 at the source. Moving the remainder reproduced the original files byte for byte. All 38 Python modules, the icon and the bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.11.0. The installer is unsigned. Setup was not run.

Release 0.12.0 adds Unpack and keeps folder actions visible. All 194 tests passed. The seven new folder action tests also passed against the packaged wheel. Native Windows checks covered toolbar visibility at 760, 900 and 1,500 pixels with Select on and off, plus Unpack and Flatten in Masonry. All 38 Python modules, the icon and the bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.12.0. The installer is unsigned. Setup was not run.

Release 0.13.0 adds Similarity and Updates to Activity. All 199 tests passed. Ten analysis and update tests also passed against the packaged wheel. Native Windows checks showed simultaneous thumbnail, analysis and download progress with one release request and one download. The installer handoff test used a marker in place of Setup. All 38 Python modules, the icon and the bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.13.0. The installer is unsigned. Setup was not run.

Release 0.14.0 adds optional CPU face detection. All 204 tests passed. All five face detection tests also passed against the packaged wheel. Native Windows checks verified zero, one and paired faces in PNG and MP4 thumbnails across Details, Grid and Masonry. Browsing measurements used two 5,000-image folders with CPU inference on a PC equipped with a discrete GPU. All 40 Python modules, the model, license, icon and bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.14.0. The installer is unsigned. Setup was not run.

Release 0.14.1 adds Without Faces and renames With Faces to Faces. All 205 tests passed. All six detection tests passed against the packaged wheel. Native Windows checks verified all three detection filters on PNG and MP4 thumbnails in Details, Grid and Masonry. All 40 Python modules, the model, license, icon and bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.14.1. The installer is unsigned. Setup was not run.

Release 0.15.0 adds an optional filmstrip scrubber in Preview. All 210 tests passed. Ten Preview and filmstrip tests passed against the packaged wheel. Windows checks covered two-frame and three-second clips, a ten-minute video, seeking, resizing, toggling and cancellation. All 41 Python modules, the icon, model, license and bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.15.0. The installer is unsigned. Setup was not run.

Release 0.15.1 updates Windows icon references. All 211 selected tests passed, including five packaging tests. The test that writes temporary registry keys was excluded. All six embedded icon sizes, 41 Python modules, the wheel icon, model, license and bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.15.1. The installer is unsigned. Release Setup was not run. Live upgrade, reinstall and Windows UI checks remain unverified.

Release 0.15.2 restores visible folder action buttons. All 213 selected tests passed. The test that writes temporary registry keys was excluded. All 33 folder button and item action tests passed against the packaged wheel. Offscreen before and after screenshots covered 760 to 1,500 pixels at 100%, 150% and 200% scaling. The four actions were tested on disposable folders. All 41 Python modules, installer icon sizes, wheel icon, model, license and bootstrap matched their sources. Inno Setup 6.7.3 compiled the Windows x64 installer with product version 0.15.2. The installer is unsigned. Setup was not run.
