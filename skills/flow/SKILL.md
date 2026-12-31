---
name: flow
description: "Review your change before every push, and link your work to the person's Flow task with the `flow` command. Use it before you push a branch or open a GitHub pull request (review and fix first, then ask), when a review finds problems outside your change or your task needs another task's fix, right after you open a PR, pick up or create a Jira ticket, or write a spec or other doc for a task the person is tracking in Flow (Herdr's Tasks panel), and when the person asks which tasks exist, what needs them, or to link something to a task."
---

# Linking work to a Flow task

The person tracks each piece of work as a Flow task: its Jira tickets, GitHub PRs and docs, shown in Herdr's Tasks panel. Linking what you make keeps that picture complete without them copying links by hand.

## Before you push

Before every push of a branch that has a PR, or is about to get one, review your own change. This includes follow-up pushes to an open PR.

1. Run the `code-review` skill on the change against the branch the PR targets (usually `main`), at its default level. For an open PR, review what you are about to add to it.
2. Judge each finding against the code. Fix the valid ones in your own change without asking, and run the repository's checks again. Findings outside it go to "Other tasks' code" below.
3. Review again after fixing. Stop when a round finds nothing more worth fixing, or after three rounds.
4. Tell the person what the review found, what you fixed, and what you dismissed and why, in a few lines.
5. Ask before pushing or creating the PR, and do either only after they say yes.

Skip the review only when the person says to for this push. In a run the person started with `/auto-dev`, step 5 is already answered for the branches and draft PRs that run creates; the review is not. That run's task is the one it was given, whatever your space is attached to.

## Other tasks' code

Change only the code of the task your space is attached to (`flow show <id>` names its spaces).

- **A finding outside your change**, or in another task's area: don't fix it. File it where the repository's own agent instructions (`CLAUDE.md`, `AGENTS.md`) say issues go: a GitHub issue (`gh issue create`) or a Jira ticket (`twg jira workitem create`, in the project they name). When they don't say, ask the person which. Link it to the task it belongs to with `flow link --task <id> <issue link or key>`, asking the person which task when it isn't clear, and list what you filed in your report.
- **Your task needs another task's fix first:** don't make that fix either. Find that task's attached spaces with `flow show <id>`, then look in Claude Code's list of running agents for a session in one of them, and message it with what is needed and why. If none is running, ask the person to open a space for that task and start an agent there; New space in the task's detail in the Tasks panel, or the + on its header in the sidebar, opens one and attaches it.

## When to link

- **Every PR you open:** link its URL straight after `gh pr create`, before you report the PR to the person. Link it to the task the person gave you, otherwise to the one your space is attached to, even if that task's title seems to be about something else: they chose the task. Mention the mismatch if it matters, but don't hold the link back. Report the PR with the task `flow` says it is linked to or queued for. With neither task, follow "Which task" below; if the person names none, report the PR as not linked and leave it at that.
- When you pick up an existing Jira ticket or create one: link its key, for example `PLT-123`.
- When you open or pick up a GitHub issue for the task: link its URL; Flow tracks it as a ticket.
- When you write a spec, plan or design doc for the task: link its path or URL.

Apart from your own PRs, link only what belongs to the task you were given. Linking the same item twice does nothing, so a repeat is harmless.

## Which task

If the person gave you a task id, pass it with `--task <id>`. Otherwise run `flow link <ref>` without `--task`: when your Herdr space is attached to a task, Flow links to that task and prints its id. If it says it needs `--task` (your space is on no open task, or you aren't in a Herdr terminal), it links nothing and lists open tasks; when exactly one clearly matches your work, use it with `--task` and say so in your reply, otherwise ask the person which task. Never create a task, or attach a space, to have something to link to unless they ask.

## On a connected machine

The person's tasks may live on another computer (`flow role` prints `remote`). There `flow` queues each change for it and prints "queued for ...", so report a link as queued, not as linked. What `flow show`, `tasks` and `status` print is a copy, with its age.

- A queued change waits when that computer is off; don't queue it again. `flow events` lists what is waiting and what was refused. When `flow` prints that a change was refused, read why and fix it or tell the person.
- Add `--wait` when you need the outcome before going on, for example `flow link --wait <ref>`.
- `flow new`, when the person asked for a task, waits up to 30 seconds and prints the id. Without one, `flow events` shows it later; don't run `flow new` again.
- If it asks which computer's task you mean, write the task as `<computer>/<id>`; ask the person when you can't tell.
- Only tasks with a space on this machine are shown in full.

## Commands

```sh
flow tasks                                   # open tasks: id, stage, title
flow link https://github.com/org/repo/pull/42   # to your space's task
flow link --task 3 https://github.com/org/repo/pull/42
flow link --task 3 PLT-123
flow link --task 3 https://github.com/org/repo/issues/7
flow link --task 3 docs/spec.md              # a path is stored as an absolute path
flow unlink --task 3 PLT-123
flow show 3                                  # one task with its status as of the last refresh
flow status                                  # what needs the person, tasks that need them first
flow comments https://github.com/org/repo/pull/42   # review threads waiting on the person, with reply ids
```

A link from your terminal records your terminal's `HC_TERMINAL_ID`, so the person sees it came from you.

## Leave alone

- Change tasks only through `flow`; never edit files in `~/.config/herdr-flow/`.
- Don't change a task's stage, title or notes, and don't archive it, unless the person asks.
- Flow never moves Jira tickets or merges PRs, and neither should you on its behalf.
