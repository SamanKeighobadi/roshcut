# Contributing to RoshCut

## Keep the design and implementation together

Write repository documentation, code comments and commit messages in English. Keep language-specific strings where behavior requires them, including Persian caption fixtures.

For every change that affects behavior, architecture or an interface, update the relevant documentation in the same change.

- Add or revise the [phase journal](docs/phases.md) entry for every milestone. State the problem, inputs and outputs, architecture change, evidence, human decisions, limitations and the next open question. Link the runnable example, tests and decision record. Preserve earlier findings when a later phase changes the workflow.
- Update the [system map](docs/architecture.md) and its diagrams when a boundary or data flow changes. Mark current and proposed behavior clearly.
- Record significant choices in [architecture decisions](docs/decisions/README.md). Include context, alternatives, consequences and status. Assign the next number and link the record from the index. Preserve superseded decisions.
- Update the [Director design](docs/ai-director.md) for provider, data handling, tool access, budget or review changes. Update the [roadmap](docs/roadmap.md) when a milestone changes status.
- Keep the [README](README.md), [plan reference](docs/edit-plan.md), schema, examples and tests aligned. Give new features a runnable example and explain their limitations.
- Keep private recordings, OCR values, credentials, transcripts and generated plans out of commits. Use synthetic data for public examples.

## Check a change

Follow the [installation instructions](README.md#install-on-ubuntu-or-debian), then run these checks in the virtual environment.

```bash
python -m pip install -e '.[dev]'
ruff format --check .
ruff check .
pytest -q -rs
roshcut plan validate examples/plans/tutorial.json
roshcut plan inspect examples/plans/talking-head.json
```

For analysis changes, install English Tesseract data and confirm the [synthetic desktop checks](docs/analysis.md#reproduce-the-checks) run without skips. Check default reports for raw content and confirm failed jobs leave no media behind.

For adapter changes, run `pytest -q tests/test_providers.py` and the [offline round trip](docs/providers.md#try-a-complete-offline-round-trip). Use simulated HTTP responses in CI. Test both successful and malformed responses, explicit transfer permissions, request size, cleanup and absence of provider fallback. Document any live measurements separately from simulated results.

For Director changes, run the [offline example](docs/director.md#run-the-offline-example) and `pytest -q tests/test_director.py`. Check the moving mask between observations, correction of overlapping zooms and a budget stop without a draft. Treat raw model replies, private briefs and input paths as sensitive. Update the tool and prompt versions when their contracts change.

For rendering changes, run `pytest -q tests/test_render.py` and the [synthetic tutorial](docs/render.md#run-a-reproducible-example-without-a-recording). Check the encoded media, subtitle boundaries and manifest against the inspection schedule. Test failure cleanup and moving masks on every derived view.

For review changes, run `pytest -q tests/test_review.py` and the [two-frame example](docs/review.md#reproduce-a-two-frame-leak). Confirm both copies are inspected, a failed revision retains no preview and every result requires manual review.

For profile changes, run `pytest -q tests/test_profiles.py` and the [offline profile example](docs/preferences.md#try-a-profile-offline). Check request isolation, preserved masks and mutes, deletion, legacy compatibility and a styled review with a repair.

For contract changes, edit the [Python models](roshcut/planning/schema.py) first, regenerate the schema and review the diff before running the tests.

```bash
roshcut plan schema > schemas/edit-plan-v1.json
roshcut plan schema --version 1.1 > schemas/edit-plan-v1.1.json
git diff -- schemas/edit-plan-v1.json schemas/edit-plan-v1.1.json
```

Document the compatibility decision before accepting a new version. Include a success case and a rejection case for each new action. Inspect timing before, across and after a cut. A passing schema check alone cannot verify a rendered frame.
