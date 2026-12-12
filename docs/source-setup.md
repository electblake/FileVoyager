# Run FileVoyager from source

On Windows x64, install Python 3.12 and [uv](https://docs.astral.sh/uv/). Run the [Windows installer](https://github.com/electblake/FileVoyager/releases/latest) to install the shared FFmpeg libraries used by source launches and tests. See [installer packaging](../packaging/README.md) for dependency locations and build instructions.

From the repository root, sync the locked dependencies and start the app.

```powershell
uv sync --locked
uv run filevoyager
```

To start in a specific folder with a diagnostic console, pass `--debug` and a folder path.

```powershell
uv run filevoyager --debug "$HOME\Pictures"
```

Windowed launches write diagnostics to `%LOCALAPPDATA%\FileVoyager\FileVoyager.log`. Preferences live in `%LOCALAPPDATA%\FileVoyager\FileVoyager.ini`.

See [test coverage and timing](../tests/README.md) for the test command and [UI measurements](ui-performance.md) for benchmark results.
