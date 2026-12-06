# Contributing

Install the source checkout with `python -m pip install -e .`, then run `python main.py`.

Edit authored levels, entities, dialogue and artwork through the native editor. Save them under `content/`; keep engine capabilities in `engine/`, editor tools in `editor/`, and compilation in `compiler/`.

Tests live in `tools/tests/`. Run focused checks with `python -m unittest tools.tests.test_effect_editing`; see [development notes](docs/development/README.md). Do not add runtime dependencies on tests.

Keep training datasets, generated builds, caches and local backups out of commits. Preserve existing story behavior and gameplay when reorganizing code. Report what changed and which checks you ran.

This repository uses the custom [TimeCat Source-Available License](LICENSE). Private noncommercial learning and experimentation are permitted. Commercial use and redistribution of source, assets, or builds require prior written permission. Discuss contribution permissions with the maintainer before submitting substantial changes; this guide does not grant additional distribution rights.
