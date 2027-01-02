# Contributing

Thank you for helping. Bazzite Companion is a Python 3.11+ application that uses only the standard
library at run time.

## Before you start

- Read `AGENTS.md` and the linked instructions for your change on the `experimental` branch.
  AI coding agents must follow these instructions.
- Keep code, comments, interface texts, guides and commits in English.
- Open an issue before a large change.

## Work on the code

1. Run the current sources with `python3 sources/__main__.py`.
2. Edit the small files in `sources/ui/` for the Manager page. `ui_build.py` joins them. There is no
   `sources/ui.html`.
3. Edit the `sources/manager_*.py` module that owns the feature. `sources/manager.py` starts the
   local app. `manager_routes.py` registers endpoints. `manager_core.py` provides shared host state
   and paths. `config_transaction.py` owns saved-settings transactions and `bcm_log.py` records
   private diagnostics. The installer shares component definitions with Manager, Remote and Decky.
4. Add a new shipped file to `canonical_pyz_paths.json`. A new Manager module also belongs in
   `MANAGER_MODULES` in `sources/components.py`. Register shared helpers in `BACKEND_HELPERS` or
   `WAKE_MODULES` and verify imports from an installed backend.
5. Edit the Remote fragments in `remote/src/{app,ui,styles}`. Each fragment must appear once in
   its public entry. Rebuild before testing so the service worker checks the assembled bytes.

## Check your change

```sh
ruff check .
python3 remote/build.py
python3 remote/tests/jsc_model.py
npm --prefix remote test
python3 -m unittest discover -s tests
python3 tests/webkit_manager_smoke.py
python3 build_release.py
```

The `webkit_*` suites need GTK 4, WebKitGTK 6 and a display. CI runs all of them. State clearly in
your pull request what you tested on real hardware and what you did not.

### Remote and package checks

Run tests with temporary HOME and private XDG directories. Use the system Python with PyGObject, JavaScriptCore 6 and PyCA. The Node suite also runs through `npm --prefix remote test`. For the complete WebKit matrix, display size and verified legacy fixture, follow [.github/workflows/ci.yml](.github/workflows/ci.yml). The PWA build generates `remote/dist/site` from `remote/public`, `remote/src` and `documentation/remote_app.md`. Compare both package formats from two builds in separate temporary directories.

`tools/check_pinned_assets.py` is a maintainer-only helper excluded from packages and release archives.
Run `python3 tools/check_pinned_assets.py --check` from the repository root to compare pinned Sunshine and Moonlight Web Stream versions with the latest GitHub releases.
Use `--sunshine <version>`, `--bridge <version>`, `--fedora <list>` and `--apply` to checksum and atomically refresh pinned SHA-256 values; without `--apply` it prints the ready-to-paste updates.

## Publish a release

Publish only when the maintainer explicitly requests a release. The canonical repository is
`marcog1995/bazzite-companion`. Push and verify the chosen branch before pushing the tag.

| Channel | Branch | Version and package suffix | Tag | GitHub status |
| --- | --- | --- | --- | --- |
| Experimental | `experimental` | `X.Y.Z-experimental.N` | `vX.Y.Z-experimental.N` | Pre-release |
| Stable | `main` | `X.Y.Z` | `vX.Y.Z` | Official release |

An unnumbered experimental release such as `1.6.5-experimental` sorts before the first numbered revision. Start numbered Experimental revisions at `1`. Increment it for each new build of the same base version.
The base version remains available for a later Stable publication. The historical `v1.5.0`
pre-release keeps its original tag and files.

1. Update `sources/release.json` and add a matching `## VERSION` section to `changelog.md`.
   `python3 build_release.py --version VERSION` derives the channel and updates the manifest.
   Update relevant guides and the Experimental coordination files.
2. Run the checks and review both build outputs. `python3 build_release.py` uses the manifest
   channel. `--stable` and `--experimental` select the channel for a local build. They leave the source
   manifest unchanged unless combined with `--version`. Use existing output directories with
   `--pyz-dir` and `--zip-dir`. Keep packages and local backups outside Git.
3. Commit, push to the matching branch, confirm its remote commit and push the matching tag.
   A branch push runs CI. A tag push reuses the full CI workflow against that exact commit.
4. Follow the Release workflow to completion. It checks branch ancestry, verifies both archives
   and their reproducibility, runs browser migration against the packaged 1.5.0 release and uploads
   the tested artifacts. The publish job generates a SHA-256 file and compares GitHub’s recorded digest and size of each asset
   before making the release public. Experimental never changes GitHub’s Latest Stable selection.
5. Check the public release flags, both download links, the embedded manifest and the Manager’s feed.

If a check fails, the release stays unpublished. Rerun a transient failure. For a source correction,
commit the fix and push a new version/tag. The workflow can resume its own draft when its existing
assets match the verified bytes. Preserve published tags and assets. Keep `AGENTS.md` and
`.agents/` in the collaboration tree when preparing a Stable release.

Run `python3 -B remote/tests/release_bootstrap.py PATH_TO_PYZ` under WebKitGTK with Node available before accepting any package. Repeat with the installed remote-app directory. Require successful module linking, matching build IDs and a rendered Dashboard without script errors or unhandled rejections.
