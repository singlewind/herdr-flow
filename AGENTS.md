# Working on herdr-flow

- After any edit run `./install.sh`. Herdr does not notice changes behind a link until the link is renewed. On a machine without the Herdr app, `./install.sh --agent` links only the command and skills.
- Then check: `python3 tests/test_flow.py`, `herdr-app check mods/<name>` for each changed mod, and `errors` in `herdr-app status`. `herdr-app shot file.png` captures the window.
- Herdr's authoring guide and API types are in `~/.config/herdr-app/` (`AGENTS.md`, `herdr.d.ts`, `gpui-kit.d.ts`).

## How it fits together

- `SPEC.md` is the spec. Build only what an approved step says; change the spec first, with the person's approval, if the work needs to differ.
- `bin/flow` owns all task state (`~/.config/herdr-flow/tasks/<id>.json`, or `$FLOW_HOME`) and is the only writer: the panel and agents change tasks by running it. Python 3.9+, standard library only.
- Tasks live on one computer, home. On a connected machine (`flow role` says `remote`) `bin/flow` never writes a task: it queues events in `~/.config/herdr-flow/homes/<home id>/` and reads home's copy of the tasks there. `flow exchange <machine>` at home takes the events over `hc exec`, applies them through the same functions as the commands, and gives back results and a new copy. An event's id is saved in the task in the same write as its change (`save(args=...)`), which is what stops it from being applied twice: keep that write last. When a command that changes tasks is added, give it a remote form in `REMOTE` and a case in `apply_event`.
- With no Herdr window on a machine, `core_spaces` reads its spaces from herdr-core's `herdr-app` document, which Herdr calls opaque: check it when Herdr changes.
- `skills/flow/SKILL.md` tells Claude Code agents to review their change before every push, and when and how to `flow link`; `install.sh` links it into `~/.claude/skills/flow`.
- `skills/flow-review/SKILL.md` is what the Tasks panel's Fix button starts (`/flow-review <PR>` in a new tab of the task's space): it drafts fixes and replies to a PR's unanswered review threads and acts only after approval.
- `skills/auto-dev/SKILL.md` (`/auto-dev [<task id>]`, started only by the person) works through a task's open tickets as one stack of draft PRs per repository, with a Proposed ADR for each uncertain decision.
- `layouts/flow.json` is Herdr's `main` layout; its sidebar blocks use `flow-side` and its tab bar `flow-tabs`. The `tab-row` row adds the `tasks-button` block, and the `panel-body` stack holds `files`, `changes` and `tasks`.
- `mods/flow-tasks` draws state from `flow status --json --all` and changes it only by running `flow`. Its `button` view is always on screen: it refreshes on start, when the panel opens, when the window regains focus (at most once a minute) and every 5 minutes, fetches open PRs every minute while the window is visible, watches `~/.config/herdr-flow/tasks` for changes, runs `flow exchange` with each connected machine every 15 seconds, and shares the data as `shared("flow.tasks")`. The panel view reads that, plus Herdr's `spaces()` and `agents()` for attached spaces; `flow-tasks.open-<id>` opens a task in it.
- `flow-side` groups spaces and agents by task through its own `tasks.js`, reading tasks only from `shared("flow.tasks")`; a group header opens its task through `shared("flow.open")`, which the Tasks panel watches, and its + asks for a new space through `shared("flow.spaceRequests")`, which the Tasks button attaches and `flow-tabs` keeps on the Tasks panel.
- `flow-side` and `flow-tabs` are copies of Herdr's `sheet-side` and `sheet-tabs` (0.1.21). Keep changes small so newer versions can be merged in, and list changed files in `NOTICE`.
- `RECIPE.md` and `preview.png` are what herdr.dev/layouts shows; `assets/` holds the logo and the README's second screenshot. When what the person sees changes, update the recipe and take the screenshots again with made-up tasks (a separate `HOME`, `HERDR_APP_HOME` and `FLOW_HOME`), never real ones.

## Keep

- Flow never merges, deploys or changes a Jira ticket.
- Never answer Claude Code's trust or permission prompts for the person.
