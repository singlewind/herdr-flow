<p align="center"><img src="assets/logo.svg" width="96" alt="Flow logo"></p>
<h1 align="center">Flow</h1>
<p align="center">A task-first layout for <a href="https://herdr.dev">Herdr</a>: every space, agent, ticket, PR and doc,<br>grouped by the task it belongs to, with what needs you on top.</p>

![Flow: spaces and agents grouped by task on the left, a task's detail on the right](preview.png)

One piece of work can touch several repositories, PRs and tickets. Flow keeps them together in Herdr and answers two questions: where is each of my tasks, and what needs me now?

## What you get

<img src="assets/tasks.png" width="400" align="right" alt="The Tasks panel listing four tasks, two of which need attention">

- **Tasks panel.** Sits beside Files and Changes. Its badge counts the tasks that need you; click a task for its spaces, agents, tickets, PRs, docs and stage.
- **Sidebar by task.** Spaces and agents are grouped under each task's short name and color. The ✓ button in each list's header turns that off.
- **Live status.** Jira tickets, GitHub issues and PRs, with review decision and CI.
- **Fix.** When your PR has unanswered review comments, Fix starts Claude Code in the task's space to draft fixes and replies. It pushes and replies only after you approve.
- **Agents on other machines.** Work an agent links on a machine connected to Herdr reaches your tasks within seconds.
- **`/auto-dev`.** Type it in Claude Code in a task's space to work through the task's open tickets unattended: one stacked draft PR per ticket, an ADR for each uncertain decision, and a report at the end. It never merges. Permission prompts still wait for you, so choose a permission mode that allows its edits, pushes and PRs before you leave it.
- **New checkout.** When two tasks share one checkout, both say so, and one click gives the task its own.

Flow never merges, deploys or changes a Jira ticket.

<br clear="right">

## Install

You need the Herdr app (made with 0.1.21) and `python3` 3.9 or later.

```sh
git clone https://github.com/singlewind/herdr-flow.git && cd herdr-flow
./install.sh
herdr-app do layout.switch --name flow
```

`install.sh` links the layout and its mods into Herdr, `flow` into `~/.local/bin`, and the `flow`, `flow-review` and `auto-dev` skills into `~/.claude/skills`. Run it again after every pull.

| Optional | Used for | Set up |
|---|---|---|
| `gh` | PRs, GitHub issues, review comments, Fix | `gh auth login` |
| `gh stack` | Joining `/auto-dev` PRs into a GitHub stack | `gh extension install github/gh-stack` |
| `twg` | Jira tickets | `twg login` |
| `claude` | Fix, and agents linking their own work | `claude` |

- `./install.sh --copy` copies instead of linking.
- `./install.sh --agent` links only `flow` and the skills, for [agents on other machines](#agents-on-other-machines).
- `./install.sh --remove` takes everything out again and keeps your tasks.
- Your `main` layout is not touched; cmd-shift-l switches between layouts.

## Use it

Press **Tasks** at the top right, then **+** to start a task. Attach the spaces you work in and paste links into the field at the bottom. The same works from a terminal:

```sh
flow new "Rotate signing keys" --stage build
flow link --task 1 PLAT-214
flow link --task 1 https://github.com/acme/api/pull/128
flow status
```

`flow --help` lists every command. Tasks are stored on your computer, in `~/.config/herdr-flow/tasks`.

### Agents on other machines

Install `flow` on a machine connected to Herdr, and the agents in its spaces can use it too. On that machine:

```sh
git clone https://github.com/singlewind/herdr-flow.git && cd herdr-flow
./install.sh --agent
```

This links only the command and the skills, and doesn't need the Herdr app there. Then open the Tasks panel on your computer, connected to that machine, and wait until `flow role` there prints `remote`: a task made there before that stays there. If it was set to keep tasks of its own, run `flow role remote` there first.

Your tasks stay on your computer. On the other machine `flow` queues each change, and your computer collects it about every 15 seconds while Herdr's window is open. In return the machine gets a read-only copy of your open tasks: in full for tasks with a space there, only the id, title, stage and space names for the rest.

- `flow events`, there, lists changes that are waiting or were refused, and why.
- `flow role` says whether a computer keeps tasks (`home`) or works for another (`remote`).
- Tasks that machine already had stay there untouched; `flow import <machine> <id>`, on your computer, copies one over.

## More

- [RECIPE.md](RECIPE.md): the brief to build this layout from scratch, or to have your agent adapt it.
- [SPEC.md](SPEC.md): what Flow does and why, in full.
- [AGENTS.md](AGENTS.md): how the code fits together.

## License

Apache-2.0. `flow-side`, `flow-tabs` and the layout are copied from Herdr's own; see [NOTICE](NOTICE).
