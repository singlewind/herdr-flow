# Flow spec

Status: step 1 approved and built 2026-12-18 (deploy steps removed the same day, GitHub issues added as tickets). Step 2 approved 2026-12-18 and built 2026-12-19 (#8–#11, with new spaces from a task, task colors, and fold all added while building). Step 3 approved and built 2026-12-19 (#19–#21, with review before push, other tasks' code, and hardening of Fix and flow-review added while building). Requirement 42 (install.sh checks `twg` and `gh`) approved 2026-12-19 (task 5), and the spec brought in line with what was built the same day. Problem, Spec and Split merged into one Plan stage, approved and built 2026-12-21 (task 3). Step 4 approved 2026-12-29 (task 5) and its skill written the same day. Step 5 approved and built 2026-12-31 (issue #1), tried between two real machines 2027-01-01; requirement 72 (`install.sh --agent`) approved and built 2027-01-01. Later steps are outlines, to be specified before they are built.

## Problem

A platform engineer's task rarely lives in one place. One piece of work can touch several repositories, raise PRs reviewed by different teams, be split into Jira tickets handed to other people, and end in deploys that are slow and must run in order. Jira and the wiki each hold part of the picture; nothing holds all of it.

What gets lost most:

- **Jira progress.** Tickets are not moved as the work moves, so the board stops matching reality.
- **PRs.** Which PRs belong to the task, and whether each is merged yet, including PRs by others that you need to review.
- **Deploys.** Whether a merged task has been deployed yet. For now the task's Deploy stage covers this; tracking each environment is out of scope.

Flow makes Herdr the one place that answers: where is each of my tasks, and what needs me now?

## Terms

- **Task:** a unit of work sized by effort, not by Jira. It can be one ticket, several tickets, an epic or part of one, or no ticket at all (a PoC, an investigation, research). It has its own id and title in Flow.
- **Stage:** where the task itself is, set by the person. It is separate from ticket statuses, because a task often starts before any ticket or code exists: Plan, Build, Deploy, Done. Plan is everything before building. The panel colors a stage from the theme: Build as working, Deploy as accent, Done green (its ANSI green, or a stronger green where that is too pale, also used for done tickets; a ticket dropped as not planned, duplicate or won't do is grey), Plan grey (#17). A task can skip stages; one that arrives as a ready ticket starts at Build.
- **Doc:** a link to writing about the task, such as a spec file, a Confluence page or any URL.
- **Ticket:** a Jira work item or GitHub issue linked to a task. Linking it means tracking it, whoever it is assigned to.
- **PR:** a GitHub pull request linked to a task. Linking it means tracking it, whoever opened it.
- **Needs you:** something on a task that waits on the person, by the rules in step 1.

## Steps

Each step is usable on its own. Later steps are outlined here and specified in full before they are built.

### Step 1: Track

Tasks with linked docs, tickets and PRs, with live status, inside Herdr.

**Tasks**

1. Create a task with a title and optional notes. It starts at Plan, or at a stage given with `flow new --stage`; no ticket is needed.
2. Rename a task, edit its notes, and set its stage.
3. Archive a task at any stage to hide it, and unarchive it to bring it back. Archived tasks are kept with all their links, are not refreshed, and never need you. A toggle in the Tasks panel shows archived tasks, marked as archived, alongside the rest.
4. Link docs to a task (a file path or a URL) and open them from it.
5. Tasks are stored in `~/.config/herdr-flow/tasks/` on the computer with the Herdr window (home, step 5), one JSON file per task, and survive restarts of Herdr and of the computer.

**Tickets**

6. Link a ticket by pasting a Jira key (`PROJ-12`) or browse link, or a GitHub issue link. A ticket can be unlinked.
7. Flow shows each ticket's key (which names its project or repository), summary, status, and assignee. Jira tickets are read with `twg jira workitem get … -o json`; they can come from different projects with different workflows, so Flow uses each ticket's status category (to do, in progress, done) and shows its own status name. GitHub issues are read with `gh api graphql`. An issue's own status (Draft, Backlog, Todo, In progress, In review, Done, Not planned, Duplicate) is shown by name and counted by its category: backlog and planned are to do, started is in progress, closed is done. Without one, an open issue on a GitHub Project shows that board's Status (this needs `gh`'s `read:project` scope; without it Flow skips projects), counted by its name; otherwise an open issue is to do, or in progress once assigned, and a closed one is done.
8. Clicking a ticket opens it in the browser. Flow does not change tickets; the person moves them in Jira.

**PRs**

9. Link a PR by pasting its GitHub link. A PR can be unlinked.
10. Flow shows each PR's repository, number, title, author, and state (draft, open, merged, closed), plus review decision and CI result while open, read with `gh pr view … --json`.
11. Clicking a PR opens it in the browser.

**Status and needs-you**

12. Status refreshes when the view opens, on a refresh button, when the Herdr window comes back into focus (at most once a minute), and every 5 minutes while Herdr runs. While any tracked PR is open and the Herdr window is visible, open PRs are also fetched every minute, without tickets; coming back into focus catches up. Each task shows when it was last fully refreshed.
13. A task needs you when any of these hold:
    - a PR it tracks is merged and a ticket it tracks is still in a to-do or in-progress status (one line per status, naming every such ticket; from step 2, only tickets that merged PR names or closes, see requirement 27);
    - a PR authored by you is approved, not a draft, with CI passing or no checks, and not merged;
    - a PR not authored by you has requested your review (as a person, not through a team);
    - every PR is merged or closed, at least one is merged, no ticket is still to do or in progress (a ticket whose status Flow hasn't read yet counts as not done), and the task is still before Deploy.
14. Each needs-you item says why in one line. The task list sorts tasks that need you first and shows their count where it is visible from any space.
15. If `twg` or `gh` fails (missing, signed out, offline), the task keeps its last known status, marked stale, and the error is shown once. Nothing else breaks.

**The `flow` command and agents**

16. A `flow` command, on `PATH` after install, does from a terminal what the panel does for links: `flow link [--task <id>] <PR link | ticket key or link | doc path or URL>`, `flow unlink`, and `flow tasks` to list task ids and titles. It is meant for agents as much as people. On a connected machine it queues the change for home (requirement 52).
17. Every link records who added it: the person in the panel, the command run from a terminal (with that terminal's `HC_TERMINAL_ID`), or auto-detection (step 2). The task detail shows it.
18. `flow link` needs `--task`, unless it runs in a space attached to a task (requirement 24). Otherwise it prints the open tasks and exits with an error, linking nothing.
19. A Claude Code skill, `flow`, tells agents to run `flow link` straight after opening a PR, before reporting it and whatever the title of the task they were given or their space is attached to, or after picking up or creating a Jira ticket for the task, and how to find the task id. `install.sh` links it into `~/.claude/skills/` and `install.sh --remove` takes it out.
42. `install.sh` checks for `twg` and `gh`. Both are optional: Flow installs and runs without them, as requirement 15 describes. For each one not on `PATH`, it says what it is for (`twg`: Jira tickets; `gh`: PRs, GitHub issues, review threads, auto-detect and Fix) and that those show no live status until it is installed. For each one on `PATH` whose sign-in check fails (`twg whoami`, `gh auth status`), it says it could not confirm a sign-in, offline or signed out, and names the login command (`twg login`, `gh auth login`). The checks never stop the install or change its exit status, and `--remove` skips them.
20. Linking the same item twice to a task does nothing; linking it to a second task is allowed.

**Done when**

- A task with two tickets and two PRs in different repositories shows correct live status for each.
- Merging a PR while its ticket is still In Progress shows the task as needing you; moving the ticket in Jira clears it after a refresh.
- A task created with no ticket starts at Plan, gains a linked spec doc and then tickets there, and moves to Build.
- Archiving a task hides it and drops it from the needs-you count; the archived toggle shows it again, and unarchiving restores it unchanged.
- Restarting Herdr keeps all tasks, stages and links.
- Signing out of `gh` shows stale status and an error, not a broken view.
- With `twg` missing and `gh` signed out, `install.sh` still installs, says what `twg` is for, and tells the person to run `gh auth login`.
- A Claude Code agent told its task id opens a PR, runs `flow link`, and the PR appears on the task within one refresh, marked as added from its terminal.

### Step 2: Tie to Herdr

A task's build often spans several spaces, one per repository. This step ties spaces to tasks, so agents link without a task id, PRs link themselves, and the sidebar groups work by task.

**Attached spaces** (#8)

21. Attach a Herdr space to a task, and detach it, from the task's detail in the panel (a picker of open spaces, or New space) or with `flow attach [--task <id>] [<space>]` and `flow detach`. `<space>` is a space id or name; without it, the space of the terminal the command runs in.
22. A space is one Herdr space instance, by its id, and belongs to at most one task. The same folder can be open in several spaces, but spaces on different tasks working in one checkout (one jj workspace or git working tree) share its working copy and branch, so each of those tasks (archived ones aside) shows a need: "<space> shares its checkout <folder> with task N". Attaching a space that is on another task moves it and says so. A space on no task is fine: ad-hoc work needs no task.
23. A task's detail lists its spaces, each with its agents and their state (working, blocked, done, idle). Its Spaces, Tickets, Pull requests and Docs sections fold from their headers (a chevron shows which way, and a folded one shows its count); a fold applies to every task and is kept across restarts (#47). Clicking a space shows it; clicking an agent shows its terminal. A space on this computer that is closed in Herdr is detached from its task once Herdr has loaded this computer's spaces. A remote machine's space that is gone shows as closed, since its machine may only be disconnected, and can be detached by hand.

**Task from terminal** (#9)

24. `flow link`, `flow unlink`, `flow attach`, `flow detach`, `flow checkout` and `flow comments` without `--task` find the task from the terminal they run in: `HC_TERMINAL_ID` gives the terminal, `hc get` its `herdr.space` label, and that label its task (from home's copy on a connected machine, requirement 63). If the space is on no task, or the command runs outside Herdr, it lists open tasks and changes nothing, as in step 1. Requirement 18 changes to match.
25. The `flow` skill tells agents to omit `--task` inside an attached space and to use it when told an id. When `flow` lists open tasks instead of linking and exactly one clearly matches the agent's work, the agent may use that one and says so in its reply; otherwise it asks the person.

**Auto-detect** (#10)

26. On each full refresh, for each attached space on this computer (as for Fix in requirement 38, a remote machine's spaces are not read, so they are neither auto-detected nor checked for a shared checkout), Flow takes the working folders of the space's terminals, finds each folder's git repository, its `origin` on GitHub and its current branch, and links that branch's open or merged PR (`gh pr list --head <branch>`). The default branch (`main`, `master`) is skipped. Only a PR whose head is the checkout's own repository counts, not a fork's branch of the same name, and a merged one only if its head commit is in the checkout's history, so a reused branch name doesn't bring back an old PR (#39). A PR already linked to another task, archived ones included, is skipped along with the tickets it would bring; linking it by hand still works (#22). A checkout shared with another task's space (requirement 22) is skipped (#43).
27. For each PR linked by auto-detect, Flow also links the Jira keys in its title and branch name, and the GitHub issues it closes (`closingIssuesReferences`). Every tracked PR, however it was linked, also records which tickets it names (Jira keys in its title or branch) and which issues it closes; the merged-PR rule in requirement 13 then flags only those tickets, so a merged PR no longer flags tickets that belong to other PRs.
28. Auto-detected links are marked as such (source `auto`). Unlinking any link, auto-detected or not, records it on the task, and auto-detect never adds it back. Linking it by hand clears that record.

**Own checkout** (#43)

41. A shared-checkout need has a New checkout button, and `flow checkout [--task <id>] <folder>` does the same: it makes a checkout of that repository for the task beside the shared one, `<top>-task-<id>` (any `-task-N` already ending `<top>` is dropped first) (`jj workspace add` in a jj repo, otherwise `git worktree add --detach`, both from the default branch's remote head), then opens a new space there on the same machine and attaches it to the task. It never changes the shared checkout or its working copy, and leaves the old space as it is for the person to detach or close; the need clears once only one task works there. When the shared folder is already this task's own checkout, the button is left off, since the other task is the one to move.

**Sidebar grouped by task** (#11)

29. A task has a short name, a few words the person sets (`flow edit --short`, or in the task's detail), defaulting to its title's first three words. It also has a color from Herdr's space palette, the least used among open tasks when it is created (`flow edit --color`, or click its mark in the task's detail), shown as a mark like a space's beside its group headers and its title in the Tasks panel.
30. The Spaces panel shows each open task's attached spaces under a header with the task's short name; the Agents panel shows each agent under the task of its space. Spaces and agents on no task stay where Herdr lists them, beside the groups and not in a task group of their own; in the Agents panel that is still Herdr's status or space sections, so sorting keeps working for them. Pinned agents stay in Herdr's Pinned section. A group sits where its first space is in Herdr's order; in the Spaces panel groups form within each machine's section, so a task with spaces on two machines has a header in each. Archived tasks form no group, and grouping is off while the sidebar is collapsed.
31. A header folds its group (its chevron shows which way), and folds are kept across restarts. A button in each panel's header folds every task group at once, or unfolds them once all are folded. Clicking a header's name opens the task in the Tasks panel. A "Group by task" toggle in each panel's header turns grouping off; it is on by default. A + on a task's header in the Spaces panel, and New space in the task's detail, open a new space where the task's first open space is working (a pane's folder, preferring a git checkout) and on its machine, attach it to the task, and keep the right panel as it was.
32. `flow-side` gets tasks only from `shared("flow.tasks")`, which the Tasks mod publishes, and asks the Tasks mod to open a task or attach a new space through `shared("flow.open")` and `shared("flow.spaceRequests")`; its changes to the Herdr copy stay small and are listed in `NOTICE`.

**Done when**

- In a space attached to a task, an agent opens a PR and runs `flow link <url>` without `--task`; the PR appears on that task, marked as added from its terminal.
- Checking out a branch with an open PR in an attached space links that PR within one full refresh, marked auto-detected, along with the Jira key in its title; unlinking it keeps it off.
- Attaching a space to a second task moves it, and the sidebar regroups at once.
- With two tasks, each with two spaces, plus one ad-hoc space, the Spaces and Agents panels show two named groups and the ad-hoc space at the top level; turning grouping off shows Herdr's own lists.
- Closing an attached space on this computer detaches it from its task; a remote machine's space that is gone shows as closed until detached.

### Step 3: Review comments

Review happens twice: the agent reviews its own change before anything is pushed, and after a PR opens, comments from Copilot or people are easy to miss until someone asks. This step makes the first automatic, shows the second when it waits on you, and starts an agent that prepares fixes and replies for you to approve.

**Review before push** (#19, #29)

33. Before every push of a branch that has, or is about to get, a PR, the agent reviews its own change with Claude Code's code-review skill (`/code-review` on the diff against the PR's base). It judges each finding, fixes the valid ones without asking, and re-runs the repository's checks, repeating until a review finds nothing more worth fixing, at most three rounds. It fixes only its own task's code (the task its space is attached to): a valid finding outside its change, or in another task's area, is filed without asking, as a GitHub issue or a Jira ticket wherever the repository's own agent instructions (`CLAUDE.md`, `AGENTS.md`) say issues go, asking the person when they don't say; it is linked to the task it belongs to, asking the person when that isn't clear. Only the person can waive the review, and only for one push. When its task needs another task's fix first, it asks an agent working in one of that task's attached spaces, or, when none runs, asks the person to open a space for that task and start one.
34. It then tells the person what the review found, what it fixed, and what it dismissed and why, and asks before pushing or creating the PR (except in an `/auto-dev` run, requirement 49). The `flow` skill says so, and its description names pushing and opening a PR so agents load it beforehand.

**Unanswered review threads** (#20)

35. For each open PR authored by you, Flow reads its review threads (`reviewThreads` in `gh api graphql`) on every refresh, including the 1-minute open-PR refresh. A thread is unanswered when it is not resolved and its last comment is not yours (your `gh` login). Outdated threads count the same.
36. A task needs you when a PR authored by you has unanswered threads: one line per PR, with the count ("owner/repo#16 has 3 unanswered review comments"). Replying in a thread, or resolving it, clears it within a minute; a reply saved in a review you haven't submitted doesn't count, since the reviewer can't see it yet. Top-level review summaries and ordinary PR comments do not count.
37. The task's detail shows the count beside each PR of yours. `flow comments [--task <id>] <PR>` prints that PR's unanswered threads: file and line, author, the first comment, and the ids needed to reply. `<PR>` is a link or a number on the task.

**Review agent** (#21)

38. Each needs-you line from requirement 36 has a Fix button. It opens a new tab running Claude Code in an attached space of the task where the PR's repository is checked out (a pane's folder, as in requirement 31), with a first message that starts the `flow-review` skill on that PR. With no such space, the button says so and does nothing. While that tab has an agent (or for a minute after Fix opened it, while Claude Code starts), Fix shows that tab instead of starting a second agent; a tab whose agent has exited is renamed "(ended)" and a new one opens. Spaces on this computer come first, then those on connected machines that have `flow`, and so the skill.
39. The `flow-review` skill, installed by `install.sh` beside `flow`, tells the agent to: read the threads with `flow comments`; work in a checkout of its own at the PR's head (`<top>-pr-<n>`, a jj workspace or git worktree), never switching the working copy of the folder it started in; judge each comment as valid, partly valid or not; make the fixes and run the repository's checks; review its own change as in requirement 33; then show the person, per comment, the verdict, the change and a draft reply, plus what its own review found.
40. The agent pushes and posts replies only after the person approves in its conversation, and only what they approved. If the person has an unsubmitted review open on the PR, which stops replies from posting, it asks them to submit or discard it first. It replies in each thread; it does not resolve threads, merge, or answer Claude Code's permission prompts.

**Done when**

- An agent asked to open a PR runs the code review first, fixes what it judges valid, reports found, fixed and dismissed, and opens the PR only after the person says yes.
- Copilot leaves two comments on a PR of yours; within a minute the task needs you with "2 unanswered review comments", and the PR shows 2 in the detail.
- Replying to one on GitHub drops the count to 1 within a minute; resolving the other clears the line.
- Pressing Fix opens a tab in the attached space on that repository, the agent shows verdicts, changes and draft replies, and nothing is pushed or posted until the person says yes.
- A PR by someone else never shows unanswered-thread counts.

### Step 4: Auto-dev

A task's tickets can be worked through without the person there, as long as what comes back is easy to review: small stacked PRs, and a record of each decision that could have gone another way.

43. The `auto-dev` skill, installed by `install.sh` beside `flow`, is started only by the person, with `/auto-dev [<task id>]`. It works through every open ticket linked to one task, by default the task its space is attached to. It leaves out done tickets, tickets assigned to someone else, and tickets that already have a PR, whether open, merged or closed. During the run that task counts as the agent's own, whatever its space is attached to.
44. It reads all the tickets first, then orders them by dependency, then by likely overlap in the code. Repositories are ordered by dependency too; a ticket that needs an unmerged PR in another repository is done only if it can be built and checked without it, and its PR names the one that must merge first.
45. For each ticket it makes one branch, implements the change, runs the repository's checks, and reviews the change as in requirement 33, reporting what that would ask the person. It works in a checkout of its own, one per repository (`<top>-auto-<task id>`, a jj workspace or git worktree), never switching the working copy of the folder it started in.
46. It doesn't stop to ask. For an uncertain choice it takes the option that is easiest to undo and writes an ADR marked Proposed: context, options, decision, and how to reverse it. The ADR goes in the repository's ADR folder (`docs/adr/` when it has none), in the same PR as the code, and is linked to the task at the end of the run.
47. It skips a ticket, and any that depend on it, when it needs missing access, a destructive or irreversible action, another task's code, or a goal it can't work out, or when checks still fail after three attempts. It carries on with the rest.
48. Tickets in one repository become one stack, a draft PR per ticket, each based on the one below and joined with `gh stack link` (GitHub's `gh-stack` extension; without it the PRs are only chained by their bases). Each repository gets its own stack. Every PR is linked to the task.
49. Starting `/auto-dev` is the approval to push the branches it creates and open draft PRs from them, an exception to requirement 34 for that run only. It never merges, marks a PR ready, changes a ticket, or answers permission prompts.
50. It ends with a report: PRs in review order, ADRs to review, and skipped tickets with reasons.

**Done when**

- On a task with three open issues in one repository, `/auto-dev` opens three draft PRs in one stack, each showing only its own ticket's change, all linked to the task, without asking anything on the way.
- A ticket that leaves a real choice open yields a Proposed ADR in its PR, linked to the task and listed in the report.
- A ticket that needs access the agent doesn't have is skipped with its reason, and the tickets that don't depend on it still get PRs.

### Step 5: Agents on connected machines

Agents often work on another machine that Herdr is connected to. Their links and changes have to reach the person's tasks, which live on the computer with the Herdr window. That computer is called **home** below, and a connected machine **remote**.

**Where tasks live**

51. Tasks are kept only at home: one list, one set of ids. A task can have spaces on several machines. At home `flow` reads and writes tasks directly, as in steps 1 to 4, whether or not the window is open.
52. On a remote machine `flow` never changes a task itself. A command that would (`link`, `unlink`, `attach`, `detach`, `edit`, `archive`, `unarchive`) checks what it can there, such as the form of a link, adds an event to a queue on that machine, and prints "queued for <home>" with the event's id.
53. Home always starts the exchange, over Herdr's own connection; a remote machine never connects to home and holds no sign-in for it. The Tasks button runs `flow exchange <machine>` at home when a machine connects, every 15 seconds while the window is visible, and every minute while it is hidden. `flow exchange` reaches the machine with `hc exec --on <machine>`, passing data on standard input, and finds `flow` in the usual folders when that machine's PATH is short.

**Which one a computer is**

54. `flow role` prints `home` or `remote`, kept in `~/.config/herdr-flow/role.json`. Neither a running window nor an installed `herdr-app` decides it.
    - The Tasks button, which runs only in a window with Flow's layout, marks its computer home if it has no role.
    - The first exchange marks a machine with no role remote. It refuses one that is home, and the panel says so once.
    - A computer with no role yet acts as home, as today.
    - `flow role home` or `flow role remote` changes it by hand. Becoming home is refused while changes are still queued for another, unless `--force` is given.

**Events**

55. An event has a unique id, its place in the queue, the time, the terminal, and the command's arguments. An exchange has two parts: home takes the waiting events and applies them in order; then it sends back each one's result with a new copy, and only then does the remote machine remove those events.
56. Home saves an event's id in the task file in the same write as its change. After a connection lost midway the same events are taken again, and those already applied only get their result sent again. Home drops an id once the remote machine no longer lists that event. An event that touches two tasks (attaching moves a space) writes the target task last, with the id. Exchanges with one machine never overlap, also when Herdr knows it under two names. Home knows a machine by its own random id and by the ids of its spaces, not by its name, so renaming it in Herdr renames it on the tasks too.
57. An event that can't be applied (no such task, task archived, not linked) is reported back with the reason and doesn't hold up the ones after it. `flow events` lists waiting and refused events; the next `flow` command from the same terminal prints its new refusals first. Results are kept for 7 days.
58. `--wait` or `--wait=<seconds>` on a queued command (30 by default) waits for the result, prints it, and exits with an error if it was refused or hasn't come; one that hasn't come stays queued.
59. `flow new` on a remote machine asks home to create the task, always waits as in 58, and prints the new id. If no answer comes it says the request is queued, prints no id, and exits with an error; `flow events` shows the id later.
60. With the window closed or the connection down, events wait without limit and the copy ages. `flow` at home keeps working.

**The copy**

61. After applying events, home sends a read-only copy of its open tasks, readable only by the person's account on that machine. If nothing changed it sends only the time. Archived tasks are left out.
    - A task with a space on that machine is sent with its links, live status and needs, notes included.
    - Any other task is sent with only its id, title, short name, stage and the names of its spaces, enough to link to it by id.
62. `flow tasks`, `show` and `status` on a remote machine read the copy and say how old it is ("as of 20 seconds ago, from <home>"), also in `--json`. Events still waiting are listed below it, not mixed into it. Without a copy they say that home hasn't connected yet.
63. Without `--task`, the task is the one that lists the terminal's space in the copy, or in an attach still waiting from that machine, so `flow attach --task 8` followed by `flow link <url>` works at once. The event names that task, so a later move of the space doesn't redirect it.

**Two homes**

64. A home has a random id, and a name (its host name, or `flow role home --name <name>`). A remote machine keeps a queue, results and a copy for each home, and an exchange touches only its own. With one home, `--task 8` is enough. With more, a task is given as `<home>/8`; without `--task`, the terminal's space decides if exactly one home's copy lists it. Otherwise `flow` lists the choices and queues nothing. `flow homes` lists them, and `flow homes forget <name>` removes one, refusing while it has waiting events unless `--force` is given.

**What else changes**

65. **Files.** A path linked on a remote machine is checked and made absolute there, and saved with that machine's name, so the same path on two machines is two docs. The panel shows it as `box:~/docs/spec.md`. Clicking it says where the file is; nothing is copied.
66. **Spaces.** `attach` on a remote machine takes the space's id and name from herdr-core when no window is open there. Home saves it as `spaces()` names it (`box/<id>`); the copy gives that machine its own ids.
67. **Checkouts.** `flow checkout` on a remote machine makes the checkout at once (named `<top>-task-<home>-<id>` when it works for several homes), then queues a request for home to open a space there and attach it. Fix in the panel also works for a task's remote spaces, on machines that have `flow`.
68. **Refreshing.** Ticket and PR status is read only at home, with its `gh` and `twg`. `flow refresh` on a remote machine asks home for one and waits up to 2 minutes for the new copy. Home does it apart from the exchange, which stays short. A Tasks panel on a remote machine only reads the copy.
69. **Skills.** These need an answer at once, and get it:
    - `flow-review`: `flow comments` reads GitHub on the machine it runs on, with that machine's `gh`; nothing is queued. A number instead of a link is looked up in the copy.
    - `auto-dev`: it starts with `flow refresh`, and stops and tells the person if that fails, since the ticket list may be old. Its PR and ADR links are queued; before its final report it runs `flow events` and lists any still waiting or refused.
    - `flow`: reports a link as queued, not linked, and looks at refusals.
70. **Tasks already saved on a remote machine** are left exactly as they are. `flow tasks --own` lists them there, and the panel says how many there are. `flow import <machine> <id>`, run by the person at home, copies one to a new id here, with its spaces and files marked as that machine's, and records where it came from so that it isn't imported twice. The original is never changed or deleted.
71. Home checks an event as it checks a command typed there. An event can do only what 52, 59, 67 and 68 name; it can't delete a task, start an agent or run a program at home.
72. **Installing there.** `./install.sh --agent` links only the `flow` command and the three skills. It doesn't need the Herdr app and changes nothing in its folder, so a layout installed before stays. Until home has connected it says to wait for that before using `flow` there, and on a machine whose role is `home` it names `flow role remote`. `./install.sh --remove` takes out either kind of install, also without the Herdr app. Without the app, a plain `./install.sh` still stops, and names `--agent`.

**Decided 2026-12-31:** `flow new` asks home and waits (59); the copy holds detail only for tasks with a space there (61); the role is saved, not guessed (54); each home has its own queue (64); tasks already on a remote machine are imported by hand (70). Left for later: detecting PRs and shared checkouts in remote spaces, so requirements 22, 26 and New checkout in the panel still cover only spaces at home.

**Done when**

- In a space on a remote machine attached to task 8, an agent runs `flow link <url>` without `--task`; the PR appears on task 8 at home within 15 seconds, marked as added from that machine's terminal.
- Cutting the connection after an event is applied but before its result is sent back leaves it applied once, and the next exchange clears it from the queue.
- Linking to an archived task from a remote machine shows the reason there, and the events after it still apply.
- With the window closed, links made on a remote machine wait, `flow show` there says how old its copy is, and both catch up when the window opens.
- `flow new` on a remote machine creates the task at home, and no task file on that machine changes.
- Two homes with a task 8 each get only the events meant for them.
- On a machine where the Herdr app has never run, `./install.sh --agent` makes `flow` and the skills work, and `--remove` takes them out again.

### Later: automation on status changes (idea)

React when a refresh sees a status change, such as a PR merging, a review arriving or a ticket moving: notify the person, suggest the next stage, or start an agent. What to automate is to be explored once step 1 is in use; the rules that stay still apply.

## Out of scope

- Moving Jira tickets, or creating tickets from the `flow` command or the panel. Agents still file findings as tickets (requirement 33).
- Tracking deploys per environment or stack, running deploys, or approving deploy gates; the Deploy stage is the only deploy tracking.
- Chasing reviewers or tracking how long a review has waited.
- Bitbucket, GitLab, GitHub Enterprise, and Jira sites other than the one `twg` is signed in to.
- Sharing tasks with teammates; Flow is personal and local.

## Rules that stay

- Flow never merges, deploys or changes a ticket on its own.
- The review agent shows its fixes and replies before pushing or posting, and never resolves threads or merges.
- Never answer Claude Code's trust or permission prompts for the person.

## Decisions

- **Where in Herdr:** Tasks joins Files and Changes in Herdr's right panel, a stack switched by their tab-bar buttons; clicking the shown one folds the panel. The panel lists tasks, needs-you first, one row each; a task's detail opens inside the panel (list, then task, then back), so terminals stay in view and no space is needed. Row content is settled when building, against real data.
- **Storage:** `~/.config/herdr-flow/tasks/<id>.json`.
- **Ticket status:** each ticket's own status category; the task's stage is set separately by the person.
- **One stage before Build,** changed 2026-12-21: Problem, Spec and Split looked and behaved the same, and a task's docs and tickets already show how far its planning is. Tasks saved at one of them read as Plan.
- **GitHub issues are tickets,** added 2026-12-18 after issue #6 was filed as a doc and showed no status.
- **Agents link through the `flow` command,** not by editing task files, so every link is recorded with its source.
- **A space belongs to at most one task;** a folder can still serve several tasks through several spaces.
- **The `flow` skill** lives in this repo and is linked into `~/.claude/skills/flow` by `install.sh`.
