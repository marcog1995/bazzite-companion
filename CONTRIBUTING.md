# Contributing

Thank you for helping. Bazzite Companion is a Python 3.11+ application that uses only the standard
library at run time.

## Before you start

- Read `AGENTS.md` (architecture and rules) and `PLAN.md` (current work) on the `experimental` branch.
  AI coding agents must follow the same files.
- Keep code, comments, interface texts, guides and commits in English.
- Open an issue before a large change.

## Work on the code

1. Run the current sources with `python3 sources/__main__.py`.
2. Edit the small files in `sources/ui/` for the Manager page. `ui_build.py` joins them. There is no
   `sources/ui.html`.
3. Edit the `sources/manager_*.py` module that owns the feature. `sources/manager.py` is only the
   entry point.
4. Add a new shipped file to `canonical_pyz_paths.json`. A new Manager module also belongs in
   `MANAGER_MODULES` in `sources/components.py`.

## Check your change

```sh
ruff check .
python3 remote/build.py
python3 remote/tests/jsc_model.py
python3 -m unittest discover -s tests
python3 tests/webkit_manager_smoke.py
python3 build_release.py --experimental
```

The `webkit_*` suites need GTK 4, WebKitGTK 6 and a display. CI runs all of them. State clearly in
your pull request what you tested on real hardware and what you did not.
