# FileVoyager

A Windows file browser built with PySide6 6.12.0. Performance takes priority over exact Explorer styling.

## Run

For the Windows Setup executable and reproducible build instructions, see [installer packaging](packaging/README.md).

Windows shortcuts open the app without a terminal. Python diagnostics go to `%LOCALAPPDATA%\FileVoyager\FileVoyager.log`. To open a diagnostic console, append `--debug` after `run` in the shortcut target or use `uv run filevoyager --debug` from the project directory. After upgrading, repeat **Help > Install in File Explorer** to update previously registered context menu commands.

From this project directory, with Python 3.12 and uv:

```powershell
uv sync --locked
# Install the shared FFmpeg dependency using the Windows Setup first (see packaging/README.md).
uv run filevoyager
uv run filevoyager 'C:\Users\shoji\Pictures\Screenshots'
```

The app opens the supplied folder or the last visited folder; the first launch opens your home directory. Unvisited folders containing a supported image or video file default to **Grid**; other folders default to **Details**. A saved folder preference takes precedence. Choose Small, Medium, or Large thumbnails. Click the folder tree or activate a directory in either content view to navigate. Back/Forward/Up use Alt+Left, Alt+Right, and Alt+Up. Ctrl+L focuses the editable address field. Details headers control sorting in both content views; selection survives view switches.

Windows `.lnk` folder shortcuts appear in the tree, Details, and Grid. Open a shortcut to navigate to its target; Back returns to the containing folder. Expand folder shortcuts to browse their subfolders in place. Selecting a subfolder keeps the tree on that shortcut branch. Nested shortcuts load only when expanded, and expanded branches reflect folder changes. Details labels them **Folder shortcut**, and hovering shows the target. Rename, cut, copy, and pack act on the shortcut file; paste and drop destinations use its target folder.

Each folder remembers its view, thumbnail size, and separate Details/Grid scroll positions. State is saved when leaving a folder or closing the window, including across application launches. Restoration waits for asynchronous loading/layout, and Qt clamps the saved position if the folder has become smaller. Media detection runs on the navigation worker; it does not decode files.

Choose **View → Theme…**, select a theme from the dropdown, and click **Apply**. The applied theme is saved immediately and restored on launch; closing the dialog without applying leaves the current theme unchanged. [qt-themes](https://pypi.org/project/qt-themes/) supplies the application palette and Qt Fusion style, with `github_light` as the first-launch theme. Widgets and thumbnail delegates use Qt styling without custom stylesheets, colors, or fonts.

**Pack to Folder** opens with the last confirmed name selected. Type any part of a name to find recent names and immediate subfolders, ignoring case. Pick a match to edit it or confirm your own name. Packing always uses the selected items’ parent folder. **File → Pack to Folder Settings** lets you limit each source independently. Both default to 100. Setting recent names to zero clears the history.

Window position, size, maximized state, dock/toolbar layout and visibility, pane sizes, details columns and sort order, similarity controls, and Back/Forward history are saved on close and restored on launch through QSettings. Explicit launch paths start a new navigation history. Active analysis and video playback remain session-only.

Choose **Help → Install in File Explorer**, then click **Install in File Explorer** to add **Open in FileVoyager** for folders, folder backgrounds, and drives. Installation runs in the background and writes only to `HKEY_CURRENT_USER\Software\Classes`, without administrator elevation. Reinstalling replaces the same entries. Explorer opens the selected folder without starting file operations or similarity analysis. Both the Inno Setup private environment and installed-source environment use their absolute Python executable with `-I -m filevoyager`; keep that environment installed. The package includes the context-menu icon.

The [Preview Detail dock](docs/preview-detail.md) shows a thumbnail and Windows file/media properties for the selected item. Video previews include Play/Pause and a seek slider. Ctrl+Shift+P toggles the dock.

`platformdirs` supplies the user configuration location, which is registered as QSettings' user-scope INI default. On Windows the settings file is `%LOCALAPPDATA%\FileVoyager\FileVoyager.ini`. Folder paths are normalized and hashed as keys. Tests and benchmarks use isolated INI files rather than modifying these preferences.

This initial application browses folders. File opening, copy/move/delete, native context menus, and recursive search are not implemented.

## Thumbnail contract

The production image/video grid uses only the [Windows thumbnail service](docs/thumbnail-service.md), owned by the thumbnail-service workstream. It requests Shell thumbnails using `SIIGBF_THUMBNAILONLY` (`0x08`). Windows retrieves cached thumbnails or generates and caches missing thumbnails through its registered handlers. FileVoyager does not decode originals itself or substitute file icons for missing media thumbnails. Normal folder and non-media file icons remain available.

Uncached images produce the original native exception. PySide6 prints exceptions raised in Qt callbacks to the diagnostic log or debug console; its event loop continues. Those cells remain undecorated. There is no custom error dialog or recovery provider. Automatic viewport refresh does not retry a failed request within that navigation/view generation. Native cache availability is required for populated image cells.

The adapter normalizes Qt's forward-slash paths to Windows native paths and converts owned BGR24 pixels into detached RGB32 QImages on workers. QPixmap/QIcon creation and painting remain on the UI thread.

## Performance design

- Asynchronous QFileSystemModel enumeration for content, shared Details/grid model and selection.
- A lazy folder tree scans/sorts directories on its own worker and inserts lightweight QStandardItemModel rows in batches of 128. Ancestor folders do not load file metadata into the UI just to reveal the current path. Directory watching keeps expanded branches current.
- Uniform grid geometry, batched layout (256 rows), lightweight delegate; no per-file widgets.
- Viewport-first requests plus one neighboring grid row, capped at 128 candidates.
- At most two native reads in flight; no executor backlog. Navigation and size changes discard stale results.
- A 64 MiB LRU budget for retained 32-bit thumbnail pixel payload. Qt objects, display resources, filesystem metadata, and in-flight images are additional memory.
- Thumbnail arrivals repaint affected grid cells without resetting or relaying out the model.
- Filesystem path resolution occurs on a separate navigation worker; rapid navigation keeps only the newest pending destination.

The shared filesystem source sorts both content views. This version uses Qt's file sorting, not a custom implementation of every Explorer sort convention. Supported image/video extensions are listed in `filevoyager/models.py`. Videos display their existing static Shell thumbnail in the grid and support playback in the Preview Detail dock. Arbitrary Shell thumbnail types are outside this initial scope.

## Standalone image processors

[Image processors](filevoyager/image_processors/README.md) expose Spectra-derived image feature functions and a uniform callable interface for future extractors. They use NumPy and Pillow. The [Media similarity dock](docs/image-similarity.md) analyzes existing image and video thumbnails for background comparison and DBSCAN sorting; thumbnail rendering continues to use the Windows Shell service.

## Verification

```powershell
uv run python -m unittest discover -s tests --durations 10
uv run python tools/benchmark_ui.py --items 10000
uv run python tools/benchmark_ui.py --items 10000 --prefix my-profile --profile-callbacks
uv run python tools/benchmark_native_ui.py 'C:\Users\shoji\Pictures\Screenshots'
```

Tests use one offscreen QApplication, class-scoped filesystem fixtures and a shared Qt event-loop wait. They exercise the installed platformdirs FFmpeg libraries and real video seeking, Shell/GDI calls, folder watchers, and installer handoff. Settings and destructive lifecycle checks stay inside temporary directories; the suite does not modify your preferences or uninstall your dependencies. See [test coverage and timing](tests/README.md).

The first benchmark uses synthetic images solely to isolate the Qt pipeline. The native benchmark uses the production service and records real failures; it exits nonzero when any completed request failed. Both save measurements under ignored `.benchmarks/`. The native screenshot may contain personal content and is kept local.

See [measured results and limitations](docs/ui-performance.md), the [scrolling profile and fix](docs/scrolling-performance-validation.md), the [native service validation](docs/thumbnail-cache-validation.md), and the [saved Qt widget guide](.agents/references/pyside6-file-explorer/2026-10-31/WIDGET_GUIDE.md).
