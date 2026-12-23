# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.15.2] - 2026-12-23

### Fixed

- Restored visible button borders for Pack to Folder, Flatten, Unpack and Join to Folder and added space between the controls and the file view.

## [0.15.1] - 2026-12-22

### Fixed

- Updated Windows Search, desktop shortcuts and Installed apps to use the current FileVoyager icon after installation, upgrades and reinstalls.

## [0.15.0] - 2026-12-22

### Added

- Added View → Filmstrip Scrubber to seek through video thumbnails in Preview. It starts off and remembers your choice across sessions.

## [0.14.1] - 2026-12-22

### Added

- Added Without Faces to show only thumbnails where the detector found no face.

### Changed

- Renamed With Faces to Faces in the detection filter.

## [0.14.0] - 2026-12-22

### Added

- Enable face detection from View to scan image and video thumbnails on the CPU. The setting starts off and is remembered between sessions.
- Choose With Faces in Details, Grid or Masonry to see matches as they arrive. All Detections clears the filter.
- Track analyzed, cached, active and pending thumbnails in Activity. Pause, resume, stop or clear the scan independently of other work.

## [0.13.0] - 2026-12-22

### Added

- Added a Similarity row in Activity for media enumeration, thumbnail analysis, reference comparison and clustering. Stop cancels the same analysis shown in Media similarity.
- Added update checks and installer download progress to Activity, including bytes received and the total size when available.

## [0.12.0] - 2026-12-21

### Added

- Added Unpack to move files and whole subfolders up one level, with conflict prompts and Stop in Activity. Only empty source folders are removed.

### Fixed

- Kept Pack to Folder and Flatten visible when resizing Details, Grid and Masonry, with Select on or off.

## [0.11.0] - 2026-12-21

### Added

- Added Activity rows for Copy, Move, folder merges, Pack to Folder, Join to Folder and Flatten with current paths, nested transfer counts and skipped items.
- Showed when Pack scans for destinations and when a transfer waits for a conflict decision.
- Added Stop between items and logged partial results so you can see what finished and what stayed at the source.

## [0.10.1] - 2026-12-21

### Changed

- Aligned selection and sorting controls on the left and view and filter controls on the right in two rows above the file list.
- Grouped Select All, Select None and Invert Selection beside Select when enabled.

### Fixed

- Made Masonry select Large (192 px) thumbnails immediately so mixed image shapes appear in variable-height columns without a second size change.

## [0.10.0] - 2026-12-21

### Added

- Track thumbnail requests for the visible area and nearby items in Activity. Pause, resume, clear or stop the queue.
- Follow the shared image dimensions scan for Masonry and orientation filters, and see when Preview loads the selected item and reads its properties.

### Fixed

- Length sorting now counts only videos that need a duration probe and shows the final sorting stage separately.

## [0.9.0] - 2026-12-21

### Added

- Added an Activity panel with separate progress rows for folder navigation, scanning, sorting, video durations and file actions.
- Added Pause, Resume, Stop and Clear controls for folder tree scans.
- Added a live application log with Follow, Copy logs and Clear logs.

### Changed

- Kept the status bar visible across views and showed operation progress before restoring item and selection counts.

## [0.8.1] - 2026-12-21

### Fixed

- Fixed Masonry using uniform Grid rows for videos. Tiles now follow video thumbnail proportions, including in video-only folders.
- Fixed missing thumbnails when more than 128 items are visible at once.

## [0.8.0] - 2026-12-21

### Added

- Added Length sorting in Details, Grid and Masonry. Videos sort by playback time, and still images each count as one frame.

## [0.7.3] - 2026-12-21

### Changed

- Choose Details, Grid or Masonry from a single menu beside the thumbnail size control above the file list.

### Fixed

- Masonry now accounts for camera rotation when sizing tiles and starts arranging images sooner in large folders.

## [0.7.2] - 2026-12-21

### Added

- Added the optional Voyager theme with gunmetal surfaces, silver text, cyan selections, and red accents.
- Added a keyboard focus indicator beside filenames in Grid and Masonry.

### Changed

- Made `modern_dark` the default when no theme is saved. Existing theme choices, including `github_light`, are preserved.

### Fixed

- Improved the contrast of selected text in inactive windows using `modern_dark`.

## [0.7.1] - 2026-12-21

### Added

- Added Replace All and Skip All to the Replace or Skip File dialog. Each choice applies to the current conflict and all remaining file conflicts in that operation.

## [0.7.0] - 2026-12-21

### Added

- Added Masonry alongside Details and Grid. Images keep their proportions and fill the shortest column first. FileVoyager remembers the chosen view for each folder.
- Added a File size menu with multiple selectable ranges, a 25 GB and up shortcut, and an All sizes reset.

### Changed

- Arranged Grid thumbnails in aligned 4:3 areas with 6 px gaps. Resizing keeps the visible item in view.
- Shared sorting, orientation, and file-size filters across all three views. Switching views preserves the selection and active filters.

## [0.6.1] - 2026-12-21

### Added

- Added Open in File Explorer to the grid’s right-click menu. It opens the clicked folder or selects the clicked file in its containing folder.
- Added Copy as Path to copy selected grid items as quoted paths, one per line in display order.

## [0.6.0] - 2026-12-20

### Added

- Added ascending and descending grid sorting by name, size, type, and date modified. Selected files stay selected when the order changes.
- Added Portrait and Landscape image filters to the grid. Landscape includes square images.

### Fixed

- Fixed newly added files disappearing when the sort order changed during a folder refresh.

## [0.5.0] - 2026-12-20

### Added

- Added per-folder selection memory for the current session in Select mode.
- Added Select All, Select None, and Invert Selection for the entire current folder, including items outside the visible area.

### Changed

- Centered selection and file actions above the file list and arranged them in two rows in narrow panes.

### Fixed

- Fixed a terminal window opening when using “Open in FileVoyager” after an upgrade. Setup now refreshes existing File Explorer commands.

## [0.4.9] - 2026-12-11

### Added

- Added an optional “Install in File Explorer” checkbox to Windows Setup. Leaving it unchecked preserves existing right-click menu entries.

### Changed

- Rewrote the README with the FileVoyager logo, Windows installation steps, and quick guides to browsing, previewing media, and using Pack to Folder.
- Updated `$release-this` to publish and verify GitHub releases by default.

## [0.4.8] - 2026-12-11

### Changed

- Changed Windows launches to open FileVoyager without a terminal by default. Added `--debug` for console output and saved normal startup diagnostics to `%LOCALAPPDATA%\FileVoyager\FileVoyager.log`.

## [0.4.7] - 2026-12-11

### Added

- Added type-ahead suggestions to Pack to Folder, with separate limits for recent folder names and current subfolders.
- Added “Remember my decision” for Pack to Folder merges and “Reset remembered options” in Help. Same-name files still prompt before replacement.

### Fixed

- Kept the source folder's scroll position in Grid and Details after moving items with Pack to Folder.

## [0.4.6] - 2026-12-11

### Added

- Added project skills `$build-this` to build the Windows installer and `$release-this` to prepare, publish, and verify GitHub releases.

### Fixed

- Restored the FileVoyager icon on the Windows taskbar and in the window title bar.
- Prevented folder refreshes from overwriting names being edited in Grid and Details.
- Made Select toggle individual items on click in Grid and Details without modifier keys, including when restoring the saved Select setting.

## [0.4.5] - 2026-11-06

### Added

- Added an open-folder button between Refresh and the path field to open the current folder in Windows File Explorer.

### Changed

- Moved action progress and completion messages from the action toolbar to the status bar. Completion messages clear after five seconds to restore item and selection counts.

### Fixed

- Kept dangling symbolic links visible without failing folder scans or treating missing targets as navigable folders.
- Stopped failed folder scans from printing the same error indefinitely.

## [0.4.4] - 2026-11-06

### Added

- Remembered separate last-used folder names for Pack to Folder and Join to Folder through QSettings. Restored names are selected for easy replacement, and cancelled edits leave the saved names unchanged.

## [0.4.3] - 2026-11-06

### Fixed

- Kept broken Windows shortcuts visible without treating missing targets as navigable folders or failing folder scans.
- Skipped missing files before thumbnail extraction on background workers, and discarded queued requests for removed or changed directory entries.

## [0.4.2] - 2026-11-01

### Added

- Added an Edit menu with Cut, Copy, and Paste for the focused file view or folder tree.
- Dimmed cut items in Details, Grid, and the folder tree until the clipboard changed or the move completed.

### Fixed

- Kept context-menu Paste visible and synchronized its availability with clipboard, selection, and file-operation changes.
- Disabled pasting cut items back into their existing folder.

## [0.4.1] - 2026-11-01

### Fixed

- Prevented selection updates during file operations from reopening the video preview and locking the last selected item.
- Waited for active preview reads before file operations without blocking the UI, and restored previews after folder refreshes when selected items remained.

## [0.4.0] - 2026-11-01

### Added

- Added Windows folder-shortcut navigation in Details, Grid, and the folder tree, with folder icons, target tooltips, and expandable shortcut branches.
- Added lazy nested-shortcut browsing and independent branches for multiple shortcuts to the same folder.

### Fixed

- Kept tree selection inside shortcut branches when opening subfolders from the content view or navigating Up and Back.
- Refreshed retargeted shortcut branches and shared target watches without retaining stale children or dropping other branches' updates.
- Routed paste and move/link drops on folder shortcuts to their targets while keeping rename, cut, copy, and pack operations on shortcut files.
- Disabled folder-only Flatten and Join actions on shortcut files and kept folder shortcuts with folders in similarity ordering.
- Avoided repeated Windows shortcut loading with a bounded, metadata-invalidated target cache; kept resolution and filesystem checks on scan workers.

## [0.3.0] - 2026-11-01

### Added

- Added Help > Install in File Explorer with per-user folder, folder-background, and drive context menus, background installation, and a bundled icon.
- Added Cut, Copy, and Paste with standard shortcuts, folder and background context menus, and Windows file clipboard formats.
- Added drag-to-move in Details, Grid, and the folder tree, with a remembered Select checkbox for drag-to-select.

### Fixed

- Corrected the corrupted menu arrow in the File Explorer installation instructions.
- Shared folder merging and Replace, Skip, and Cancel decisions across rename merges, packing, joining, pasting, and move drops.
- Preserved skipped cut items, unrelated clipboard changes, and source files when a move failed; handled cross-volume moves explicitly.
- Removed repeated selection expansion and per-hover batch scans that stalled large selections and move drags.
- Preserved single-click and double-click behavior while keeping selected batches intact during drags, and released cached drag paths after drops.
- Stopped rescanning moved-away cached folders and navigated to the parent when moving the current folder.

## [0.2.0] - 2026-11-01

### Added

- Added a Refresh button and F5 shortcut to rescan the current folder asynchronously.
- Added View → Theme with a qt-themes dropdown, an Apply button, and a saved application-wide theme selection.
- Added Join to Folder to move or copy the contents of selected folders into one new folder from the toolbar and item context menus.

### Changed

- Replaced Back, Forward, and Up navigation labels with Qt's built-in icons.

### Fixed

- Refreshed affected loaded folders after file actions using background incremental updates, including cached source folders after navigation.
- Preserved the existing Qt Fusion style when applying themes to avoid restyling every widget; verified all 14 themes preserve browser selection, scrolling, and thumbnail generation.
- Preserved multi-selection when opening item right-click menus so Pack to Folder and Flatten act on the selected batch instead of a single clicked item.

## [0.1.8] - 2026-11-01

### Added

- Added Alt-drag Windows shortcut creation in Details, Grid, and the folder tree, with native link-cursor feedback.

### Changed

- Enabled thumbnail generation through Windows Shell `GetImage`, letting Windows cache missing thumbnails while preserving bounded background scheduling.
- Moved large-folder metadata loading, natural sorting, and folder-tree comparisons to background workers, with bounded Qt model updates and four cached directory listings.
- Used fixed-height table rows for Details and compact Qt selection ranges for responsive large selections and drag interactions.

### Fixed

- Reduced initial-loading pauses and scrolling gaps in 50,000-item folders while preserving selection, sorting, renaming, and live filesystem updates.
- Preserved completed grid layouts when reopening an unchanged folder at the same thumbnail size.

## [0.1.7] - 2026-11-01

### Added

- Added F2 inline renaming in Details and Grid, with Enter to save and Escape to cancel.
- Added Help → Keyboard Shortcuts with searchable, sortable action/default/custom columns and custom key combinations saved through QSettings.
- Added background Pack to Folder and Flatten operations for selected items, including an optional copy mode when packing.
- Added right-click menus for Details, Grid, and folder-tree items, reusing Flatten, Pack to Folder, and Rename operations while preserving multi-selection.

### Fixed

- Handled folder rename conflicts with a merge confirmation showing both folders and creation dates, followed by Replace, Skip, or Cancel prompts for duplicate files.
- Refreshed the preview and similarity reference after renaming an item.

## [0.1.6] - 2026-11-01

### Added

- Added a pinned, SHA-256-verified FFmpeg 9.0.2 shared-library download to Windows Setup, stored beside the venv under the platformdirs application-data directory and removed on uninstall.

### Changed

- Consolidated Qt test setup and event-loop waits, reused media and native fixtures, and removed redundant window and interpreter startups while retaining native playback, filesystem, and installer-handoff checks.

### Fixed

- Loaded the installer-managed FFmpeg DLLs by absolute path before Qt creates its media backend, replacing the unused standalone-executable payload.
- Removed a timing race in the stale-preview test and synchronized installer-handoff checks with the helper's native process waits.

## [0.1.5] - 2026-11-01

### Added

- Added a movable Preview Detail dock with background thumbnail and Windows file/media property loading.
- Added inline video playback, play/pause controls, and paused-frame seeking in the preview dock.
- Remembered the last folder across launches, with explicit launch paths taking precedence.
- Saved and restored window geometry, maximized state, dock and toolbar layout, pane sizes, details columns and sorting, similarity controls, and navigation history through QSettings.

### Fixed

- Changed similarity sorting to analyze existing Windows Shell thumbnails for all grid-supported media, including videos, instead of decoding image originals.
- Enabled videos as comparison references and renamed the dock and controls to Media similarity.

## [0.1.4] - 2026-10-31

### Added

- Added uniform vector comparison and DBSCAN clustering interfaces with one-neighborhood-at-a-time memory use.
- Added a movable Image similarity dock on the right with DBSCAN distance/minimum-neighbor settings, six feature weights, background analysis, cancellation, and shared Grid/Details sorting.

### Fixed

- Waited for the grid scrollbar extent to finish its batched layout before restoring saved positions with the sorting proxy.

## [0.1.3] - 2026-10-31

### Added

- Added File â†’ Quit, saving QSettings before shutdown, and Help â†’ Check for updates with GitHub release checks, download progress, and staged update buttons.
- Added an installer handoff that waits for both FileVoyager and its installed launcher to exit before starting Setup.

## [0.1.2] - 2026-10-31

### Changed

- Bumped the package and Windows installer to 0.1.2 without changing application behavior or runtime dependencies.

## [0.1.1] - 2026-10-31

### Added

- Added a per-user Windows x64 Inno Setup installer that installs private Python 3.12, creates a platformdirs-managed venv, and installs the application wheel and hash-locked PyPI dependencies.
- Documented Qt for Python Community Edition licensing and added installer failure exit-code checks.
- Added a revision-pinned Spectra reference bundle documenting image feature formulas, weights, dependencies, and upstream tests.
- Added standalone Spectra image feature functions, a uniform callable extractor interface, and NumPy/Pillow dependencies without application integration.
- Added the initial Windows file browser with a folder tree, sortable Details view, thumbnail grid, shared selection, and Back/Forward/Up navigation.
- Added cache-only Windows Shell thumbnails for images and videos using `comtypes` and `ctypes`, without thumbnail generation or icon substitution.
- Added bounded background thumbnail requests, viewport-first scheduling, a 64 MiB pixel cache, and stale-result rejection.
- Added asynchronous folder-tree scanning with bounded UI updates and directory-change tracking.
- Added per-folder view, thumbnail-size, and scroll-position preferences, plus automatic Grid selection for media folders.
- Added the `filevoyager` launcher, dependency lockfile, automated tests, and synthetic and real-media benchmark tools.
- Added local Qt, Windows Shell, and `comtypes` reference bundles, API documentation, and performance validation reports.

### Fixed

- Updated grid scrollbar geometry before restoring a saved position after batched layout.
- Normalized Qt file paths before Windows Shell thumbnail requests.
- Prevented automatic retries of failed thumbnail requests within the same navigation/view generation.
- Removed the measured 10,000-item scrolling stall caused by ancestor-folder enumeration on the UI thread.
- Restored saved grid scroll positions only after the destination folder's batched layout completed.
