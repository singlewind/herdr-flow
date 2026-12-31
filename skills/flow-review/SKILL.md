---
name: flow-review
description: "Answer the review comments waiting on the person on one of their GitHub pull requests: read the unanswered threads with `flow comments`, put the PR's branch in the working copy, judge and fix each comment, review your own change, then show verdicts, changes and draft replies, and push and reply only after the person approves. Use when started by Flow's Fix button (`/flow-review <PR link>`), or when the person asks you to address a PR's review comments."
---

# Answering a PR's review comments

Flow's Fix button starts you in one of the task's spaces, in a checkout of the PR's repository, with `/flow-review <PR link>`. Nothing you do reaches GitHub until the person approves it in this conversation.

## 1. Read the threads

```sh
flow comments --json <PR link>
```

This reads GitHub directly, also on a connected machine, where nothing is queued; it needs `gh` signed in there.

Each thread waiting on the person has its file and line, author, first comment, whether it is outdated, and the ids you reply with (`comment`). If there are none, say so and stop.

## 2. Work in a checkout of your own

Another agent may be working in this folder, so never switch its working copy to another branch. Work in a separate checkout of the PR's head instead.

`gh pr view <PR link> --json headRefName,headRefOid,isCrossRepository,headRepository,headRepositoryOwner` gives the branch, its head commit, and whether it lives in a fork. The **head remote** is the remote whose URL is the head repository (`jj git remote list` or `git remote -v`); for a fork PR that may not be `origin`. If none has it, add one named after the head owner, `https://github.com/<owner>/<name>.git`.

Use jj when `jj root` succeeds and its folder is at or below `git rev-parse --show-toplevel` (or git has none); otherwise git. `<n>` is the PR number, `<top>` the repository's top folder.

- **jj:** `jj git remote add <owner> <url>` if needed, `jj git fetch --remote <head remote> --branch <branch>` (only the PR's branch), then `jj workspace add --revision <branch>@<head remote> <top>-pr-<n>` and work in that folder. Don't track, create or move bookmarks yourself: local bookmarks are shared by every workspace.
- **git:** `git remote add <owner> <url>` if needed, `git fetch <head remote> <branch>`, then `git worktree add --detach <top>-pr-<n> <head remote>/<branch>` and work in that folder.

If `<top>-pr-<n>` already exists from an earlier run, reuse it instead: make sure it has no uncommitted work (ask if it has), and fetch as above. With jj, an earlier run may also have left commits that were never pushed; after the fetch, so pushed ones count as pushed, list them with `jj log -r '::@ ~ ::remote_bookmarks() ~ empty()'`, ask the person, then `jj abandon` them so they aren't mistaken for someone else's work later. Then move it to the head with `jj new <branch>@<head remote>` (jj) or `git checkout --detach <head remote>/<branch>` (git).

Check that the head commit there (`jj log -r @- -T commit_id`, or `git rev-parse HEAD`) is `headRefOid`; if it isn't, stop and tell the person. Starting from the fetched head means nothing local and unpushed can ride along with your fixes.

## 3. Judge each comment

Read the code at each thread's file and line; for an outdated thread the code may have moved or already be fixed. Decide for each:

- **valid:** the comment is right; fix it.
- **partly valid:** fix the part that is right, and say what you left and why.
- **not valid:** change nothing, and explain why in the reply, politely and specifically.

Keep each fix as small as the comment needs. Only fix code of the PR's own change; anything else follows the `flow` skill's "Other tasks' code".

## 4. Check, then review your own change

Run the repository's checks (its README or AGENTS.md says which). Then review your change as the `flow` skill's "Before you push" says: the `code-review` skill, fixing valid findings in your change, at most three rounds.

## 5. Show the person, then wait

For each thread, in order:

- `path:line`, the reviewer, and the comment in a line
- your verdict and why
- the change you made, or "no change"
- the draft reply

Then what your own review found, fixed and dismissed. Ask which fixes to push and which replies to post, and take any edits they want. Do nothing more until they answer.

## 6. After approval only

First check whether the person has an unsubmitted review open on the PR. GitHub allows one per person, and while it is open, posting replies fails with 422 "can only have one pending review per pull request":

```sh
gh api graphql -f query='query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){pullRequest(number:$number){reviews(states:PENDING,first:1){totalCount}}}}' -f owner=<owner> -f name=<repo> -F number=<number> --jq '.data.repository.pullRequest.reviews.totalCount'
```

`<owner>`, `<repo>` and `<number>` are the PR's own, as in its link: the base repository, not a fork's head. A number above 0 means a pending review: ask the person to submit or discard it on GitHub, and wait before pushing anything, so fixes and replies go out together. If the command fails or prints anything but a number (`null`), tell the person the check failed and ask whether to go ahead; don't treat it as a pending review.

1. Leave only the approved fixes in your checkout. Undo the rest, including any change from your own review that the person didn't approve: jj has no staging area, so everything in the working copy gets committed (`jj restore <path>` puts back a whole file; otherwise edit it back). Check against the fetched head, which also shows earlier commits and staged changes, that only approved changes remain: `jj diff --from <branch>@<head remote>` or `git diff <head remote>/<branch>`. Then commit, following the repository's commit conventions. If its PRs are merged with rebase, every commit lands on the main branch, so write one that reads well on its own, such as "Address review comments on PR #<n>" with a line per fix.
2. Before pushing, make sure nobody has unpushed work on the PR's branch, such as the agent that opened the PR. Your push would leave theirs behind:
   - jj: `jj log --no-graph -r '(<branch>@<head remote>):: & ::(working_copies() | present(<branch>)) ~ ::remote_bookmarks() ~ ::@ ~ empty()'` must print nothing. It shows unpushed commits built on the PR in other workspaces or on the branch's bookmark, but not yours, pushed ones such as a stacked PR's, nor edits another workspace hasn't snapshotted yet. Leave out `| present(<branch>)` unless `jj bookmark list --tracked <branch>` shows it tracking `<branch>@<head remote>`, so a fork's branch named like one of yours (`main`) doesn't count.
   - git: only if a local branch `<branch>` has `<head remote>/<branch>` as its upstream (`git rev-parse --abbrev-ref <branch>@{upstream}`), `git rev-list <head remote>/<branch>..<branch>` must print nothing.
   If either prints commits, stop and ask the person.
3. Push to the PR's branch in its head repository:
   - jj: `jj describe -m ...` and `jj new`, so later edits don't rewrite the pushed commit. Then `git --git-dir="$(jj git root)" push <head remote> "$(jj log -r @- --no-graph -T commit_id):refs/heads/<branch>"`. In a repo with `.git` beside `.jj`, every workspace's local `<branch>` bookmark jumps to your commit on its next jj command, which isn't under that workspace's own work. Tell the person that the agent that owns the branch must rebase onto `<branch>@<head remote>` before its next push; otherwise it would push your fixes away.
   - git: `git commit`, then `git push <head remote> HEAD:<branch>`.
   If the push is refused because the branch moved, stop and tell the person; never force-push.
4. If the person submitted or discarded a pending review earlier in this step, read the threads again (`flow comments --json <PR link>`): a submitted review may have answered some. Skip those, or ask about them, so no thread gets two replies.
5. Reply in each approved thread, with the comment id from section 1:

   ```sh
   gh api -X POST repos/<owner>/<repo>/pulls/<number>/comments/<comment>/replies -f body='<reply>'
   ```

   If a reply fails, keep going with the others, then tell the person which ones failed and the error; don't retry in a loop.

6. Tell the person what was pushed and which threads got replies, and offer to remove your checkout (`jj workspace forget` and delete the folder, or `git worktree remove`). Flow drops the count within a minute.

## Never

- Push, or post a reply, the person has not approved.
- Resolve a thread, approve or merge the PR, or close it.
- Answer Claude Code's trust or permission prompts for the person.
