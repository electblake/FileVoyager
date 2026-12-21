<img src="assets/Simplified%20Voyager%20logo%20with%20cyan-red%20nacelles.png" alt="FileVoyager logo showing a starship with cyan and red engines" width="96">

# FileVoyager

FileVoyager is a Windows file browser for organizing photos, videos, and other files. Browse thumbnails, preview videos, and move a selection into a folder without leaving the browser.

## Install on Windows

1. Open the [latest release](https://github.com/electblake/FileVoyager/releases/latest). Under **Assets**, download the `.exe` file whose name starts with `FileVoyager-Windows-x64-Setup-`.
2. Run the installer on a Windows x64 PC. Stay connected to the internet while Setup downloads the components it needs.
3. Open **FileVoyager** from the Start menu. On first launch, it opens your home folder. Pick a folder in the tree or press **Ctrl+L**, enter a folder path, and press **Enter**.

To add **Open in FileVoyager** to the right-click menu for folders, folder backgrounds, and drives, choose **Help → Install in File Explorer** and click **Install in File Explorer**. You can also select this option during setup if the installer offers it.

## Browse and preview

- **Switch views.** Choose **Grid** for small, medium, or large thumbnails. Choose **Details** to sort by a column. FileVoyager remembers your view and thumbnail size for each folder.
- **Sort the grid.** Choose **Name**, **Size**, **Type**, or **Date modified** and switch between **Ascending** and **Descending**. Selected files stay selected.
- **Filter images.** Choose **Portrait** for taller images or **Landscape** for wider and square images. **Any Orientation** shows all files and folders. Opening a folder or switching to Details clears the filter.
- **Preview media.** Select an image or video to see its thumbnail and properties in **Preview Detail**. Use **Play** to watch a video or drag the slider to skip ahead. **Ctrl+Shift+P** shows or hides the panel.
- **Find similar shots.** Select a photo or video and choose **Sort by selected media** in **Media similarity** to bring visually similar files to the top.

Thumbnails depend on Windows support for each file type. If Windows can’t generate a thumbnail, the preview may be blank.

## Select items across folders

Turn on **Select** to toggle items with a click. FileVoyager remembers each folder’s selection separately until you close the window. Return to a folder to continue editing its selection.

**Select All**, **Select None**, and **Invert Selection** affect all items in the current view, including those scrolled out of sight. Filtered-out items are excluded. File actions apply only to the current folder’s selection.

## Pack files into a folder

- Turn on **Select** and click the files or folders you want to group.
- Choose **Pack to Folder…** and type a new folder name or pick an existing subfolder.
- FileVoyager moves the items by default. Check **Copy mode** to keep the originals in place, then click **OK**.

## Developer documentation

[Run from source](docs/source-setup.md) · [Build the installer](packaging/README.md) · [Thumbnail internals](docs/thumbnail-service.md) · [Loading and scrolling performance](docs/loading-performance-validation.md) · [Testing](tests/README.md)
