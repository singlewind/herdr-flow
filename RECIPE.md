# Flow

Herdr's `main` window, organized by task. The sidebar groups spaces and agents under the task they belong to, and a Tasks panel on the right shows each task's tickets, pull requests, docs and stage, with whatever waits on the person in red at the top. A badge on the Tasks button counts the tasks that need them.

![Flow](preview.png)

## What you see

Colors come from the person's theme; names below are theme colors. Type is Herdr's interface font, 13px in the sidebar and 12.5px in the panel; ticket keys and PR names use the terminal font.

- **Sidebar, 268px** (44 to 480): a 46px top row with the fold button, the search field, then Spaces and Agents in two equal lists with a 1px divider that can be dragged, then a 32px footer with the machine picker and Settings.
  - Each task is a 30px header: an 18px square in the task's color with the first letter of its short name in white, the short name, + (Spaces only), a chevron, and a state mark. Its rows sit below, behind a 2px bar in the same color. Spaces and agents on no task keep their usual place and look.
  - Both list headers have a fold-all button and a ✓ button for "Group by task".
- **Tab row, 46px:** Herdr's tabs with Files and Changes at the right, then a 110px block with the Tasks button: a check-in-circle icon, "Tasks", and a round `blocked` badge with the count, hidden at zero.
- **Sheet:** the terminals on `background` with 11px corners, and the right panel, 368px (280 to 900), hidden at first. It shows one of Files, Changes or Tasks.
- **Tasks, the list:** a header with archive, refresh and + buttons; when it last refreshed, with any error in red beside it; then one row per task, those that need the person first. A row has the task's color square, dim number ("#5"), title, a red "!" chip (with a count above one), its stage, a dim line such as "2 tickets · 2 PRs · 1 doc · 2 spaces", and its first need in red.
- **Tasks, one task:** back arrow and "#1 · refreshed just now"; color square, title (15px), notes and sidebar name; the four stages Plan, Build, Deploy, Done in a row; a red-bordered box of needs; foldable sections Spaces, Tickets, Pull requests and Docs; a field to paste a link; Archive.
  - Stage colors: Build `working`, Deploy `accent`, Done the theme's green (`ansi2`, or `#1f7a43` / `#4cc27a` where that is too pale), Plan plain.
  - Tickets show key, status pill, assignee and summary. PRs show name, an "n unanswered" pill, a state pill, title, author, review decision and CI.

## How it behaves

Agent states look the same in the sidebar and the panel:

| State | Mark |
|---|---|
| working | 12px spinner in `working`, one turn every 900 ms |
| blocked | "!" in `blocked` on a faint `blocked` chip |
| done | 7px filled dot in `done` |
| idle | 7px ring in `idle` |

A task's header in Spaces shows the most urgent state of its spaces: blocked, then done, working, idle.

- **Task header:** the row folds the group, the name opens the task in the panel, + opens a new space beside the task's first one and attaches it. Folds and the grouping choice are remembered.
- **Tasks button:** opens the panel on Tasks, or closes it when Tasks is showing. The choice is remembered per space, like Files and Changes.
- **In a task:** click the title, notes or sidebar name to edit (Enter saves); click a stage to set it; click the color square for the next of six colors; click a space or agent to go to it, a ticket, PR or doc to open it; × detaches or unlinks.
- **Needs you:** unanswered review comments on the person's PR; their approved PR ready to merge; a PR asking for their review; a merged PR whose ticket is still open; every PR merged while the stage is before Deploy; a checkout shared with another task.
- **Fix,** on a review-comments line, opens a tab named `review owner/repo#n` running Claude Code with `/flow-review <PR link>` in a space of the task that has the repository checked out. Pressing it again shows that tab. With no such space it says so.
- **New checkout,** on a shared-checkout line, makes a checkout for the task beside the shared one and opens a space there.
- **Refreshing:** everything on start, when the panel opens, when the window regains focus (at most once a minute) and every 5 minutes; open PRs every minute while the window is visible. Changes made with the `flow` command show at once, or within about 15 seconds from a connected machine.
- A space closed on this computer leaves its task by itself. One on another machine shows as "closed", since it may only be disconnected.

## Built from

- **`layouts/flow.json`**, from Herdr's `main` (0.1.21), with the same options (pane gaps, sidebar button, space marks, helpers). Tree: `sidebar` (column: `sidebar-top`, `sidebar-lists` with `spaces` and `agents`, `sidebar-footer`) and `work` (column: `tab-row` with `tabs` and `tasks-button`; `work-body` with `sheet`, which holds `main` and `panel`; `work-bottom`). `panel` holds the stack `panel-body` with `files`, `changes` and `tasks`.
- **`flow-side`**, a copy of `sheet-side`. Props `part`: `top`, `spaces`, `agents` or `foot`. The grouping is in its `tasks.js`.
- **`flow-tabs`**, a copy of `sheet-tabs` that treats Tasks as a panel.
- **`flow-tasks`**, new. Props `view: "button"` is the tab-row button, which is always on screen and so does the refreshing; without it, the panel.
- **Shipped mods used as they are:** `sheet-pane`, `files`, `changes`, `agents` (its sort menu), `new-menu`, and icons from `workspace-chrome`, `pane` and `tabs`.
- **Shared state:** `flow.tasks` (the data; the sidebar only reads it), `flow.open` (asks the panel for a task), `flow.spaceRequests` (new spaces waiting to be attached).
- **From `herdr`:** `spaces`, `agents`, `panes`, `machines`, `layout`, `theme`, `settings`, `window`, `shared` / `setShared`, `exec`, `hc`, `watchFolder`, `nextCommand`, `openOverlay`, `setAgentOrder`. Commands: `layout.select`, `layout.show`, `layout.hide`, `space.new`, `space.select`, `tab.new`, `tab.select`, `tab.rename`, `agent.focus`, `flow-tasks.open-<id>`.
- **`bin/flow`**, a Python 3.9+ command using only the standard library. It owns all task state, one JSON file per task in `~/.config/herdr-flow/tasks`, and is the only writer. The panel reads `flow status --json --all` and changes tasks by running `flow`. On a connected machine `flow` queues changes and reads a copy; the button runs `flow exchange <machine>` to collect and send them.
- **Programs run:** `flow`, `git`, `jj`, `hc`, `open`, `mkdir`, and `claude` for Fix. `flow` runs `gh` (GitHub), `twg` (Jira), `hc`, `herdr-app`, `git` and `jj`. Only `gh` and `twg` reach the network for status.
- **Skills for Claude Code:** `flow` (review before pushing, link work to its task), `flow-review` (what Fix starts) and `auto-dev` (started by hand: works through a task's tickets as stacked draft PRs).

## Watch out

- **Copying `layouts/` and `mods/` is not enough.** Without `flow` on PATH the Tasks panel stays empty and says "flow could not run". Clone the repository and run its `./install.sh` instead of copying: it also installs the command and the skills. If the files were already copied, first move `layouts/flow.json` and the `flow-side`, `flow-tabs` and `flow-tasks` folders out of the Herdr home; the script never replaces files it did not put there.
- `gh`, `twg` and `jj` are optional. Without `gh` or `twg` signed in, links still work but show no live status. Fix also needs `claude`.
- Herdr does not notice edits behind a symlinked mod until the link is renewed: rerun `./install.sh`.
- `space.new` returns no id. The button finds the new space by folder and machine among those that were not there before, and gives up after 15 seconds.
- Herdr may report a space in the home folder as `""`.
- `jj` leaves git's HEAD detached, so ask `jj` for the bookmark, always with `--ignore-working-copy`, or the sidebar would snapshot someone's files.
- Only one copy should refresh, which is why the button does it and the panel reads.
- A space belongs to at most one task. Grouping is off while the sidebar is folded to its rail.
- Fix looks at spaces on this computer first, then at those on connected machines that have `flow`. GitHub means github.com; GitHub Enterprise, GitLab and Bitbucket are not read.
- Docs and links open with macOS's `open`. A file linked on another machine shows as `box:/path` and is not opened.
- Flow never merges, deploys, changes a Jira ticket or answers Claude Code's permission prompts. Keep it that way.

## Done when

- `herdr-app check` passes for `flow-side`, `flow-tabs` and `flow-tasks`, and `herdr-app status` lists no errors with the layout showing.
- `python3 tests/test_flow.py` passes.
- `flow new "Try Flow"` in a terminal makes the task appear in the open panel without a refresh.
- Attaching two spaces to it groups both under one header in Spaces; their agents group in Agents; folding one list leaves the other as it was.
- Clicking the header's name opens that task in the panel.
- Linking an open PR of yours with an unanswered review comment puts 1 on the Tasks button and a Fix line in the task.
- Switching to `main` and back leaves both layouts as they were.
