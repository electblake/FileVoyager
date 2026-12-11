---
name: build-this
description: Build or rebuild FileVoyager's Windows x64 Setup executable from the current checkout using the repository's packaging script.
---

# Build FileVoyager

Run PowerShell 7 from the repository root on Windows x64 with Python 3.12, uv and Inno Setup 6.7.3. Use the installed compiler path. This example uses the per-user installation.

```powershell
$iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
uv sync --locked --python 3.12 &&
    uv run --locked python packaging\build.py $iscc
```

`packaging/build.py` builds the wheel, exports locked requirements, stages the bootstrap in `build/installer` and compiles `packaging/installer.iss`. Rebuilding replaces the same-version executable without updating any existing checksum file.

After a successful compile, use the version from `pyproject.toml` to check the exact output. Older builds can share the directory.

```powershell
$version = uv run --locked python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])"
$setup = Get-Item -LiteralPath "dist\installer\FileVoyager-Windows-x64-Setup-$version.exe"
$setup.VersionInfo.ProductVersion
Get-FileHash -LiteralPath $setup.FullName -Algorithm SHA256
```

Compare the product version with `$version` and report the installer path, version and SHA-256. Leave version changes, installation and publishing to explicit requests.

For source tests, see `tests/README.md`. They require the shared FFmpeg DLLs installed by Setup. See `packaging/README.md` for the installer workflow.
