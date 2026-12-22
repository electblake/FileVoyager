<img src="assets/Simplified%20Voyager%20logo%20with%20cyan-red%20nacelles.png" alt="FileVoyager logo showing a starship with cyan and red engines" width="96">

# FileVoyager

FileVoyager is a Windows file browser for organizing photos, videos, and other files. Browse thumbnails, preview videos, and move a selection into a folder without leaving the browser.

## Install on Windows

1. Open the [latest release](https://github.com/electblake/FileVoyager/releases/latest). Under **Assets**, download the `.exe` file whose name starts with `FileVoyager-Windows-x64-Setup-`.
2. Run the installer on a Windows x64 PC. Stay connected to the internet while Setup downloads the components it needs.
3. Open **FileVoyager** from the Start menu. On first launch, it opens your home folder. Pick a folder in the tree or press **Ctrl+L**, enter a folder path, and press **Enter**.

To add **Open in FileVoyager** to the right-click menu for folders, folder backgrounds, and drives, choose **Help → Install in File Explorer** and click **Install in File Explorer**. You can also select this option during setup if the installer offers it.

## Choose a theme

FileVoyager starts with **modern_dark** when you have no saved theme. To use the logo’s gunmetal, silver, cyan, and red palette, choose **View → Theme…**, select **Voyager**, and click **Apply**. FileVoyager remembers your choice across restarts. Updates keep your existing theme, including **github_light**.

## Track work in progress

Choose **View → Activity** to open the bottom panel. FileVoyager remembers whether it was open. Folder navigation, file lists, the folder tree and media tasks have separate progress rows. The status bar stays visible when Activity is closed and returns to item and selection counts after operations finish.

On the folder tree row, **Pause** lets the current branch finish and holds the remaining branches. **Resume** continues scanning. **Clear** removes waiting branches and lets the current scan finish. **Stop** cancels the scan and removes waiting branches. Stop is unavailable while applying changes. File list and navigation rows report progress only.

**Copy**, **Move**, **Folder merge**, **Pack to Folder**, **Join to Folder**, **Flatten** and **Unpack** each have a row in Activity. The progress bar tracks selected items or source folders when the total is known. The row shows the current path and counts completed and skipped transfers inside folders. A folder moved in one rename counts as one transfer. Pack also shows when it scans for destination suggestions.

Choose **Stop** to finish the current item and leave the rest at the source. Completed changes stay in place. During a conflict, use the dialog to decide whether to continue. The Activity log keeps the outcome and counts.

**Thumbnails** counts completed, active and waiting requests for the visible area and nearby items. Cached thumbnails need no work. **Pause** holds waiting requests until you choose **Resume**. **Clear** removes waiting requests and lets active ones finish. **Stop** also discards results from active requests, which can continue running in Windows.

Masonry and orientation filters share one image dimensions scan. Its count includes cached dimensions. Sorting by **Length** counts only videos that need probing, then shows the final sort. **Preview** shows the latest selected item while loading its preview and reading properties. Playback time stays in Preview.

**Similarity** tracks media enumeration, thumbnail analysis and either reference comparison or clustering. Choose **Stop** in Activity or **Cancel analysis** in Media similarity to stop the same job. Changing folders discards the previous analysis.

**Updates** shows release checks and download progress from **Help → Check for updates…**. The byte count appears as the installer downloads. Choose **Quit and install** in the update dialog when the download finishes.

**Follow** scrolls to new messages. Turn it off to read earlier entries. **Copy logs** copies the retained session log, up to 2,000 lines. **Clear logs** clears the panel without changing running work or the log file.

## Browse and preview

- **Switch views.** Use the view and thumbnail size menus above the file list. Choose **Details** for a table, **Grid** for aligned rows, or **Masonry** for columns that follow the proportions of photos and video thumbnails. Choosing **Masonry** sets the thumbnail size to **Large** (192 px). You can change it afterward. FileVoyager remembers the view and thumbnail size for each folder.
- **Sort items.** Choose **Name**, **Size**, **Type**, **Date modified** or **Length**. For Length, **Ascending** puts still images first among media, followed by videos from shortest to longest. **Descending** reverses the order. Each still counts as one frame. Video durations load in the background.
- **Filter images.** Choose **Portrait** for taller images or **Landscape** for wider and square images. **Any Orientation** clears this filter.
- **Filter by file size.** Check one or more ranges or choose **25 GB and up**. Sizes use decimal units (1 MB = 1,000,000 bytes). Each range includes its lower limit and excludes its upper limit. Choose **All sizes** to reset.
- **Combine filters.** Files must match both the orientation and one of the checked size ranges. Switching views keeps the filters, sort order, and selection. Opening another folder clears both filters.
- **Open in File Explorer.** Right-click an item in Grid or Masonry to open its folder or reveal the file in Windows File Explorer. This targets the item you clicked even when several items are selected.
- **Copy as Path.** Right-click a selection in Grid or Masonry to copy its full paths as text, one quoted path per line in grid order. Use **Copy** to paste the files themselves.
- **Preview media.** Select an image or video to see its thumbnail and properties in **Preview Detail**. Use **Play** to watch a video or drag the slider to skip ahead. **Ctrl+Shift+P** shows or hides the panel.
- **Find similar shots.** Select a photo or video and choose **Sort by selected media** in **Media similarity** to bring visually similar files to the top.

Thumbnails depend on Windows support for each file type. If Windows can’t generate a thumbnail, the preview may be blank.

## Select items across folders

Turn on **Select** to show the selection actions and toggle items with a click. FileVoyager remembers each folder’s selection separately until you close the window. Return to a folder to continue editing its selection.

**Select All**, **Select None**, and **Invert Selection** affect all items in the current view, including those scrolled out of sight. Filtered-out items are excluded. File actions apply only to the current folder’s selection.

## Pack files into a folder

- Select files or folders. You can use ordinary selection or turn on **Select**.
- Choose **Pack to Folder…** and type a new folder name or pick an existing subfolder.
- FileVoyager moves the items by default. Check **Copy mode** to keep the originals in place, then click **OK**.

## Flatten or unpack folders

Choose folders in Details, Grid or Masonry. The two buttons beside **Pack to Folder…** do different things.

- **Flatten** moves nested files directly into each selected folder and removes emptied subfolders. For example, `Album/Day1/Camera/photo.jpg` becomes `Album/photo.jpg`.
- **Unpack** moves immediate children up one level. The same photo becomes `Day1/Camera/photo.jpg`. Unpack removes each selected folder only when empty. Skipped items stay in place, including children whose destination is the folder being unpacked or another selected folder still waiting to be unpacked.

## Resolve file conflicts

When a file already exists at the destination, choose **Replace** or **Skip** for that file. **Skip** is the default.

- **Replace All** overwrites the current conflicting file and any remaining conflicts in the operation.
- **Skip All** keeps both versions in their original locations and continues transferring files with no conflicts.

Both choices expire when the operation ends. **Remember my decision** in the folder confirmation applies only to folder merges.

## Developer documentation

[Run from source](docs/source-setup.md) · [Build the installer](packaging/README.md) · [Thumbnail internals](docs/thumbnail-service.md) · [Loading and scrolling performance](docs/loading-performance-validation.md) · [Testing](tests/README.md)
