---
name: release-this
description: Prepare, publish and verify a FileVoyager Windows release on GitHub, including SemVer, changelog, Setup executable and SHA-256. Use $build-this for installer-only requests.
---

# Release This

Work in PowerShell 7 from the repository root. Invoking `$release-this` requests the full GitHub release by default. Push main and the new tag, publish the latest release with both assets, and verify it without asking for separate confirmation. Stop early only if the user explicitly limits the scope or a step fails. Report any completed remote steps on failure. Never move an existing tag or overwrite release assets.

## Choose the version

1. Check `git status -sb`, `git remote -v`, `git fetch origin --tags` and `gh release list`. Use the [GitHub connector](app://connector_76869538009648d5b282a4bb21c3d157) to compare the last published tag with remote `main` in `electblake/FileVoyager`. Include local commits in the review with `git log <tag>..HEAD --oneline`. Release from main with only intended changes in the build and push.
2. Use `$keepachangelog` to reconcile `CHANGELOG.md` Unreleased with the actual changes. Honor a requested version. Otherwise use SemVer by impact. While on 0.x, prefer patch for fixes and small refinements, minor for substantial features or breaking changes. Reserve 1.0 for an intentional stable release. After 1.0 use patch for fixes, minor for compatible features and major for breaking changes.
3. Set `$version` to the chosen X.Y.Z without a v. Run `uv version --no-sync $version` and review `pyproject.toml` and `uv.lock` for unintended dependency changes. Move Unreleased entries under `## [X.Y.Z] - YYYY-MM-DD` using today's date, leaving Unreleased first. Update the example installer filename in `packaging/README.md`.

## Test and package

Run `uv sync --locked --python 3.12` and `uv run --locked python -m unittest discover -s tests --durations 10` per [tests/README.md](../../../tests/README.md). Follow the project's [$build-this](../build-this/SKILL.md) for the final build via `packaging/build.py` and product version check. Use its `$setup` and `$version` variables. Regenerate the sidecar after the last compile.

```powershell
$tag = "v$version"
$checksum = "$($setup.FullName).sha256"
$hash = (Get-FileHash -LiteralPath $setup.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $($setup.Name)" | Set-Content -LiteralPath $checksum -Encoding ascii
```

Record actual validation in `packaging/README.md` following prior releases. Save just this version's changelog categories and bullets to a temporary Markdown file outside the repo, assigning its path to `$notes`. Append validation results and installer signing status. Distinguish compilation from running Setup.

## Publish and verify

Review the diff and commit only the release files as `Release FileVoyager X.Y.Z`. Confirm HEAD matches the tested build inputs. Push that commit and its new tag together, then upload the exact pair.

```powershell
git tag $tag HEAD &&
    git push --atomic origin HEAD:refs/heads/main "refs/tags/$tag" &&
    gh release create $tag $setup.FullName $checksum --verify-tag --title "FileVoyager $version" --notes-file $notes --latest
```

Compare `git ls-remote origin "refs/tags/$tag"` with `git rev-parse HEAD`. Check the release URL, published state, notes and both asset names with `gh release view $tag`. Compare both remote digests with local SHA-256 values.

```powershell
gh api "repos/electblake/FileVoyager/releases/tags/$tag" --jq '.assets[] | [.name, .digest] | @tsv'
Get-FileHash -LiteralPath $setup.FullName, $checksum -Algorithm SHA256
```

Report the release and download links, commit, installer hash and verification results.
