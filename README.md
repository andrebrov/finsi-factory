# finsi-factory

The rules, runbook and board of the Finsi software factory: AI coding teams, three standing reviewers and one foreman that take beans to READY and land them through a separate lander.

- `RULES.md`: the binding rules for the foreman and every seat.
- `docs/DECISIONS.md`: dated founder decisions.
- `docs/RUNBOOK.md`: how to run a bean end to end, recipes, lessons.
- `factory/`: the team tooling snapshot (`rex-team`, `fleet_team.py`, stage prompts, `env.factory`, tests).
- `board/`: the factory board (data builder, page, launchd job, tests).

This is a **snapshot extracted from the private app4 repository** (`tools/herdr-fleet`). The code depends on the fleet libraries that stay in app4 (`fleet_config`, `rex-fleet` and others), so it documents and versions the factory; it does not run standalone. App4 remains the source of truth for the code; copy changes back or update this snapshot when they diverge.

Board tests: `python3 -B -m unittest board/tests/test_factory_board_data.py` (needs the modules in `board/` on the path).
