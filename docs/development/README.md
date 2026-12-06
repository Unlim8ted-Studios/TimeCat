# Development

Install from the checkout with `python -m pip install -e .`. Start with `python main.py` or `python -m editor.native`. Use `python -m unittest tools.tests.test_effect_editing tools.tests.test_camera_triggers tools.tests.test_inspector_commit` for focused smoke checks.

Maintenance commands live in `tools/maintenance/`, artwork utilities and studies in `tools/artwork/`, and one-time conversion tools in `tools/migration/`. Large animation training data is local and ignored.

The `docs/editor`, `docs/scripting`, `docs/modding`, and `docs/examples` directory links point to the authoritative pages in `content/docs/`.
