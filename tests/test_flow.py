"""Tests for bin/flow, run against a temporary store."""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

FLOW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "flow")
PR1 = "https://github.com/acme/infra/pull/42"
PR2 = "https://github.com/acme/toolbelt/pull/7/files"
ISSUE_URL = "https://github.com/acme/infra/issues/9"
CLOSES = ["acme/infra#9", "acme/infra#10", "acme/infra#11"]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {**os.environ, "FLOW_HOME": self.tmp.name}
        self.env.pop("HC_TERMINAL_ID", None)

    def tearDown(self):
        self.tmp.cleanup()

    def run_flow(self, *args, ok=True, env=None):
        r = subprocess.run([sys.executable, FLOW, *args], capture_output=True, text=True,
                           env=env or self.env, cwd=self.tmp.name)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        else:
            self.assertNotEqual(r.returncode, 0, r.stdout)
        return r

    def task(self, tid):
        return json.loads(self.run_flow("show", str(tid), "--json").stdout)

    def new(self, title="Rotate keys", *args):
        return int(self.run_flow("new", title, *args).stdout)


class FlowTest(Base):

    def test_new_task_starts_at_plan_with_no_links(self):
        tid = self.new("Investigate cold starts", "--notes", "PoC first")
        t = self.task(tid)
        self.assertEqual((t["id"], t["stage"], t["notes"], t["archived"]), (1, "plan", "PoC first", False))
        self.assertEqual([t[k] for k in ("docs", "tickets", "prs")], [[], [], []])
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "tasks", "1.json")))
        self.assertEqual(self.new("Second"), 2)

    def test_edit_title_notes_and_stage(self):
        tid = self.new()
        self.run_flow("edit", str(tid), "--title", "Rotate KMS keys", "--stage", "build", "--notes", "n")
        t = self.task(tid)
        self.assertEqual((t["title"], t["stage"], t["notes"]), ("Rotate KMS keys", "build", "n"))
        self.run_flow("edit", str(tid), "--stage", "nonsense", ok=False)
        self.run_flow("edit", str(tid), ok=False)

    def test_stages_before_build_read_as_plan(self):
        tid = self.new()
        path = os.path.join(self.tmp.name, "tasks", f"{tid}.json")
        for old in ("problem", "spec", "split"):
            with open(path) as f:
                saved = json.load(f)
            with open(path, "w") as f:
                json.dump({**saved, "stage": old}, f)
            self.assertEqual(self.task(tid)["stage"], "plan")
            status = json.loads(self.run_flow("status", "--json", "--all").stdout)
            self.assertEqual(status["tasks"][0]["stage"], "plan")
            self.run_flow("edit", str(tid), "--stage", old, ok=False)

    def test_archive_hides_from_tasks_and_unarchive_restores(self):
        a, b = self.new("Kept"), self.new("Old PoC")
        self.run_flow("link", "--task", str(b), "PROJ-1")
        self.run_flow("archive", str(b))
        self.assertNotIn("Old PoC", self.run_flow("tasks").stdout)
        self.assertIn("Old PoC", self.run_flow("tasks", "--all").stdout)
        self.assertNotIn("Kept", self.run_flow("tasks", "--archived").stdout)
        self.run_flow("unarchive", str(b))
        t = self.task(b)
        self.assertFalse(t["archived"])
        self.assertEqual(t["tickets"][0]["key"], "PROJ-1")
        self.assertEqual(len(json.loads(self.run_flow("tasks", "--json").stdout)), 2)

    def test_link_classifies_prs_tickets_and_docs(self):
        tid = self.new()
        spec = os.path.join(self.tmp.name, "SPEC.md")
        open(spec, "w").close()
        for ref in (PR1, PR2, "PROJ-12", "https://acme.atlassian.net/browse/OPS-3",
                    "https://acme.atlassian.net/jira/software/projects/OPS/boards/1?selectedIssue=OPS-4",
                    "https://acme.atlassian.net/jira/browse/OPS-5",
                    "https://acme.atlassian.net/wiki/spaces/X/pages/1", "SPEC.md"):
            self.run_flow("link", "--task", str(tid), ref)
        t = self.task(tid)
        self.assertEqual([(p["repo"], p["number"], p["url"]) for p in t["prs"]],
                         [("acme/infra", 42, PR1), ("acme/toolbelt", 7, "https://github.com/acme/toolbelt/pull/7")])
        self.assertEqual([k["key"] for k in t["tickets"]], ["PROJ-12", "OPS-3", "OPS-4", "OPS-5"])
        self.assertEqual(t["tickets"][1]["url"], "https://acme.atlassian.net/browse/OPS-3")
        self.assertEqual(t["tickets"][3]["url"], "https://acme.atlassian.net/browse/OPS-5")
        self.assertEqual([d["ref"] for d in t["docs"]],
                         ["https://acme.atlassian.net/wiki/spaces/X/pages/1", os.path.realpath(spec)])

    def test_self_hosted_jira_keeps_its_path_prefix(self):
        tid = self.new()
        self.run_flow("link", "--task", str(tid), "https://jira.example.com/jira/browse/OPS-7")
        self.assertEqual([(k["key"], k["url"]) for k in self.task(tid)["tickets"]],
                         [("OPS-7", "https://jira.example.com/jira/browse/OPS-7")])

    def test_unlink_removes_an_old_doc_before_the_ticket_it_names(self):
        tid = self.new()
        url = "https://acme.atlassian.net/jira/browse/OPS-5"
        path = os.path.join(self.tmp.name, "tasks", f"{tid}.json")
        with open(path) as f:
            t = json.load(f)
        t["docs"].append({"ref": url, "added": {"by": "panel", "at": t["created"]}})
        with open(path, "w") as f:
            json.dump(t, f)
        self.run_flow("link", "--task", str(tid), url)
        self.run_flow("unlink", "--task", str(tid), url)
        t = self.task(tid)
        self.assertEqual((t["docs"], [k["key"] for k in t["tickets"]]), ([], ["OPS-5"]))
        self.run_flow("unlink", "--task", str(tid), url)
        self.assertEqual(self.task(tid)["tickets"], [])

    def test_github_issues_are_tickets(self):
        tid = str(self.new())
        self.run_flow("link", "--task", tid, "https://github.com/Acme/Infra/issues/6")
        r = self.run_flow("link", "--task", tid, "https://github.com/acme/infra/issues/6/")
        self.assertIn("already linked", r.stdout)
        t = self.task(int(tid))
        self.assertEqual(t["docs"], [])
        self.assertEqual([(k["key"], k["github"], k["url"]) for k in t["tickets"]],
                         [("Acme/Infra#6", True, "https://github.com/Acme/Infra/issues/6")])

    def test_unlink_short_refs_find_prs_and_issues(self):
        tid = str(self.new())
        self.run_flow("link", "--task", tid, "https://github.com/acme/infra/issues/6")
        self.run_flow("link", "--task", tid, "https://github.com/acme/toolbelt/pull/6")
        r = self.run_flow("unlink", "--task", tid, "#6", ok=False)
        self.assertIn("more than one", r.stderr)
        self.run_flow("unlink", "--task", tid, "acme/infra#6")
        t = self.task(int(tid))
        self.assertEqual((t["tickets"], len(t["prs"])), ([], 1))
        self.run_flow("unlink", "--task", tid, "#6")
        self.assertEqual(self.task(int(tid))["prs"], [])

    def test_unlink_a_doc_saved_before_its_kind_was_known(self):
        tid = str(self.new())
        path = os.path.join(self.tmp.name, "tasks", f"{tid}.json")
        with open(path) as f:
            t = json.load(f)
        t["docs"].append({"ref": ISSUE_URL, "added": {"by": "command", "at": "2026-12-18T00:00:00+00:00"}})
        with open(path, "w") as f:
            json.dump(t, f)
        self.run_flow("unlink", "--task", tid, ISSUE_URL)
        self.assertEqual(self.task(int(tid))["docs"], [])

    def test_link_rejects_unknown_refs(self):
        tid = self.new()
        r = self.run_flow("link", "--task", str(tid), "no-such-file.md", ok=False)
        self.assertIn("not a GitHub PR or issue link", r.stderr)
        self.run_flow("link", "--task", "99", "PROJ-1", ok=False)

    def test_link_without_task_lists_open_tasks_and_links_nothing(self):
        self.new("Open one")
        b = self.new("Archived one")
        self.run_flow("archive", str(b))
        r = self.run_flow("link", PR1, ok=False)
        self.assertIn("needs --task", r.stderr)
        self.assertIn("Open one", r.stderr)
        self.assertNotIn("Archived one", r.stderr)
        self.assertEqual(self.task(1)["prs"], [])

    def test_linking_twice_does_nothing_but_another_task_may_link_it(self):
        a, b = self.new(), self.new()
        self.run_flow("link", "--task", str(a), PR1)
        r = self.run_flow("link", "--task", str(a), PR1 + "/files")
        self.assertIn("already linked", r.stdout)
        self.assertEqual(len(self.task(a)["prs"]), 1)
        self.run_flow("link", "--task", str(b), PR1)
        self.assertEqual(len(self.task(b)["prs"]), 1)

    def test_link_records_its_source(self):
        tid = self.new()
        self.run_flow("link", "--task", str(tid), "PROJ-1", env={**self.env, "HC_TERMINAL_ID": "t43"})
        self.run_flow("link", "--task", str(tid), "PROJ-2")
        self.run_flow("link", "--task", str(tid), "--by", "panel", "PROJ-3")
        added = [k["added"] for k in self.task(tid)["tickets"]]
        self.assertEqual([(a["by"], a.get("terminal")) for a in added],
                         [("command", "t43"), ("command", None), ("panel", None)])
        self.assertTrue(all(a["at"] for a in added))
        self.assertIn("command in terminal t43", self.run_flow("show", str(tid)).stdout)

    def test_unlink(self):
        tid = self.new()
        for ref in (PR1, PR2, "PROJ-1"):
            self.run_flow("link", "--task", str(tid), ref)
        self.run_flow("unlink", "--task", str(tid), "PROJ-1")
        self.run_flow("unlink", "--task", str(tid), "acme/toolbelt#7")
        self.run_flow("unlink", "--task", str(tid), "#42")
        t = self.task(tid)
        self.assertEqual((t["tickets"], t["prs"]), ([], []))
        self.run_flow("unlink", "--task", str(tid), "PROJ-1", ok=False)
        self.run_flow("unlink", "PROJ-1", ok=False)

    def test_an_unreadable_task_file_leaves_the_others_working(self):
        good, bad = self.new("Good"), self.new("Bad")
        with open(os.path.join(self.tmp.name, "tasks", f"{bad}.json"), "w"):
            pass
        r = self.run_flow("tasks")
        self.assertIn("Good", r.stdout)
        self.assertIn(f"skipping", r.stderr)
        self.run_flow("link", "--task", str(good), "PROJ-1")
        self.assertIn("can't read", self.run_flow("show", str(bad), ok=False).stderr)
        r = json.loads(self.run_flow("status", "--json", "--all", ok=False).stdout)
        self.assertTrue(any(f"{bad}.json" in e for e in r["errors"]))
        self.assertEqual(self.new("Next"), bad + 1)

    def test_concurrent_links_are_all_kept(self):
        tid = str(self.new())
        procs = [subprocess.Popen([sys.executable, FLOW, "link", "--task", tid, f"PROJ-{n}"],
                                  env=self.env, stdout=subprocess.DEVNULL) for n in range(1, 21)]
        self.assertEqual([p.wait() for p in procs], [0] * 20)
        self.assertEqual(len(self.task(int(tid))["tickets"]), 20)



FAKE_GH = """
import json, os, sys
fx = json.load(open(os.environ["FLOW_FAKE"]))
a = sys.argv[1:]
if a[:2] == ["api", "user"]:
    print(fx.get("login", "me")); sys.exit(0)
if fx.get("gh_delay"):
    import time; time.sleep(fx["gh_delay"])
if fx.get("gh_down"):
    print("To get started with GitHub CLI, please run:  gh auth login", file=sys.stderr); sys.exit(4)
if a[:2] == ["api", "graphql"]:
    v = dict(a[i + 1].split("=", 1) for i, x in enumerate(a[:-1]) if x in ("-f", "-F") and "=" in a[i + 1])
    query = next(x for x in a if x.startswith("query="))
    if "reviewThreads" in query:
        if fx.get("threads_down"):
            print("gh: HTTP 502", file=sys.stderr); sys.exit(1)
        nodes = fx.get("threads", {}).get(f"https://github.com/{v['owner']}/{v['name']}/pull/{v['number']}", [])
        start, size = int(v.get("after", 0)), fx.get("page_size", 100)
        page = {"nodes": nodes[start:start + size],
                "pageInfo": {"hasNextPage": start + size < len(nodes), "endCursor": str(start + size)}}
        print(json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": page}}}})); sys.exit(0)
    issue = fx.get("issues", {}).get(f"https://github.com/{v['owner']}/{v['name']}/issues/{v['number']}")
    if issue is None:
        print("GraphQL: Could not resolve to an Issue with the number of " + v["number"], file=sys.stderr); sys.exit(1)
    if fx.get("no_status") and "status {" in query:
        print("GraphQL: Field 'status' doesn't exist on type 'Issue'", file=sys.stderr); sys.exit(1)
    if fx.get("no_project_scope") and "projectItems" in query:
        print("gh: Your token has not been granted the required scopes: ['read:project']", file=sys.stderr); sys.exit(1)
    issue = {k: v for k, v in issue.items()
             if not (k == "status" and "status {" not in query) and not (k == "projectItems" and "projectItems" not in query)}
    print(json.dumps({"data": {"repository": {"issue": issue}}})); sys.exit(0)
if a[:2] == ["pr", "list"]:
    repo = a[a.index("--repo") + 1]
    found = fx.get("branches", {}).get(repo + ":" + a[a.index("--head") + 1], [])
    # Unless a fixture says otherwise, a PR's head is the repository it was listed from.
    print(json.dumps([{"headRepository": {"name": repo.split("/")[1]}, "headRepositoryOwner": {"login": repo.split("/")[0]},
                       **p} for p in found])); sys.exit(0)
if "commits" in a:
    print(chr(10).join(fx.get("commits", {}).get(a[2], []))); sys.exit(0)
pr = fx["prs"].get(a[2])
if pr is None:
    print("GraphQL: Could not resolve to a PullRequest", file=sys.stderr); sys.exit(1)
print(json.dumps(pr))
"""

FAKE_TWG = """
import json, os, sys
fx = json.load(open(os.environ["FLOW_FAKE"]))
a = sys.argv[1:]
keys = []
for x in a[3:]:
    if x.startswith("-"):
        break
    keys.append(x)
if fx.get("twg_down") or set(keys) & set(fx.get("twg_fails_with", [])):
    print("Error: Unauthorized", file=sys.stderr); sys.exit(1)
found = {k: fx["tickets"][k] for k in keys if k in fx["tickets"]}
if len(keys) == 1:
    if not found:
        print("Error: Issue does not exist or you do not have permission to see it.", file=sys.stderr); sys.exit(1)
    print(json.dumps({"data": [found[keys[0]]]})); sys.exit(0)
items = [{"input": k, "ok": True, "data": found[k]} if k in found else
         {"input": k, "ok": False, "error": {"message": "Issue does not exist", "status": "404"}} for k in keys]
print(json.dumps({"data": {"items": items}}))
sys.exit(3 if len(found) < len(keys) else 0)
"""


def issue(key, status, category, summary="Do it", assignee="Sam"):
    return {"key": key, "summary": summary, "url": f"https://acme.atlassian.net/browse/{key}",
            "project": {"key": key.split("-")[0]}, "assignee": {"displayName": assignee},
            "status": {"name": status, "statusCategory": {"key": category}}}


def pull(number, state="OPEN", author="me", review="", checks=(), requested=(), draft=False,
         title=None, branch="", closes=()):
    """closes: issues as "owner/repo#n"."""
    refs = [(c.split("#")[0].split("/"), int(c.split("#")[1])) for c in closes]
    return {"number": number, "title": title or f"PR {number}", "state": state, "isDraft": draft,
            "headRefName": branch, "headRepository": {"name": "infra"}, "headRepositoryOwner": {"login": "fork"},
            "closingIssuesReferences": [{"number": n, "repository": {"owner": {"login": o}, "name": r}}
                                        for (o, r), n in refs],
            "author": {"login": author}, "reviewDecision": review, "statusCheckRollup": list(checks),
            "reviewRequests": [{"__typename": "User", "login": r} for r in requested],
            "mergedAt": "2026-12-18T01:00:00Z" if state == "MERGED" else None}


def gh_issue(title="Fix it", state="OPEN", reason=None, assignees=(), board=None, status=None):
    return {"title": title, "state": state, "stateReason": reason,
            "assignees": {"nodes": [{"login": a, "name": ""} for a in assignees]},
            "status": {"name": status[0], "category": {"key": status[1]}} if status else None,
            "projectItems": {"nodes": [{"fieldValueByName": {"name": board}}] if board else []}}


def thread(author="copilot", last=None, resolved=False, outdated=False, path="main.tf", line=3, body="Use a variable.",
           cid=1, draft=None, unsent=False):
    """A review thread as GraphQL returns it; last is the last comment's author (default: the first's), draft the
    author of a reply saved in a review that isn't submitted yet, unsent a thread started in one."""
    return {"id": f"PRRT_{cid}", "isResolved": resolved, "isOutdated": outdated, "path": path, "line": line,
            "originalLine": line,
            "first": {"nodes": [{"databaseId": cid, "author": {"login": author}, "body": body,
                                 "url": f"https://github.com/acme/infra/pull/42#discussion_r{cid}"}]},
            "last": {"nodes": [{"state": "PENDING" if unsent else "SUBMITTED", "author": {"login": last or author}}]
                     + ([{"state": "PENDING", "author": {"login": draft}}] if draft else [])}}


ISSUE1 = "https://github.com/acme/infra/issues/6"
PASS = {"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "SUCCESS"}
FAIL = {"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "FAILURE"}
RUNNING = {"__typename": "CheckRun", "status": "IN_PROGRESS", "conclusion": ""}


FAKE_HERDR = """
import json, os, sys
fx = json.load(open(os.environ["FLOW_FAKE"]))
if fx.get("herdr_down"):
    print("Herdr is not running", file=sys.stderr); sys.exit(1)
if sys.argv[1:] == ["ls"]:
    print(json.dumps({"spaces": fx.get("spaces", [])})); sys.exit(0)
if sys.argv[1:3] == ["do", "space.new"]:
    a = sys.argv[3:]
    arg = lambda k: a[a.index("--" + k) + 1]
    fx.setdefault("spaces", []).append({"id": "spnew", "name": arg("name"), "folder": arg("folder"),
                                        "machine": arg("machine") or None, "active": True, "tabs": []})
    json.dump(fx, open(os.environ["FLOW_FAKE"], "w")); sys.exit(0)
sys.exit(2)
"""


FAKE_HC = """
import json, os, sys
fx = json.load(open(os.environ["FLOW_FAKE"]))
if sys.argv[1:2] == ["get"] and sys.argv[2] in fx.get("terminals", {}):
    t = fx["terminals"][sys.argv[2]]
    t = t if isinstance(t, dict) else {"space": t}
    print(json.dumps({"address": sys.argv[2], "cwd": "/", "foreground": {"cwd": t.get("cwd")},
                      "labels": {"herdr.space": t["space"]}})); sys.exit(0)
print("no such terminal", file=sys.stderr); sys.exit(1)
"""


def space(sid, name, terminals=(), machine=None):
    return {"id": sid, "name": name, "folder": "/src/" + name, "machine": machine, "active": False,
            "tabs": [{"terminals": [{"terminal": t} for t in terminals]}]}


def repo(path, branch, remote="git@github.com:acme/infra.git", detached=False):
    """A real git checkout on branch, optionally with HEAD detached on it as jj leaves it."""
    g = lambda *a: subprocess.run(["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                  check=True, capture_output=True)
    os.makedirs(path)
    g("init", "-q", "-b", "main")
    g("commit", "-q", "--allow-empty", "-m", "start")
    g("remote", "add", "origin", remote)
    # As a clone has: the default branch's remote head, which auto-detect measures merged PRs against.
    g("update-ref", "refs/remotes/origin/main", "HEAD")
    if branch != "main":
        g("checkout", "-q", "-b", branch)
    if detached:
        g("checkout", "-q", "--detach")
    return path


def head(path):
    return subprocess.run(["git", "-C", path, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


class StatusTest(Base):
    def setUp(self):
        super().setUp()
        bin_dir = os.path.join(self.tmp.name, "fakebin")
        os.makedirs(bin_dir)
        for name, body in (("gh", FAKE_GH), ("twg", FAKE_TWG), ("herdr-app", FAKE_HERDR), ("hc", FAKE_HC)):
            path = os.path.join(bin_dir, name)
            with open(path, "w") as f:
                f.write(f"#!{sys.executable}\n{body}")
            os.chmod(path, 0o755)
        self.fixture = os.path.join(self.tmp.name, "fixture.json")
        self.env.update(PATH=bin_dir + os.pathsep + "/usr/bin:/bin", FLOW_FAKE=self.fixture)
        self.fake(tickets={}, prs={})

    def fake(self, **fx):
        fx.setdefault("login", "me")
        with open(self.fixture, "w") as f:
            json.dump(fx, f)

    def status(self, *args, ok=True):
        return json.loads(self.run_flow("status", "--json", *args, ok=ok).stdout)

    def needs_of(self, tid):
        return next(t["needs"] for t in self.status()["tasks"] if t["id"] == tid)

    def test_refresh_fills_live_ticket_and_pr_status(self):
        tid = self.new()
        for ref in ("PROJ-1", "OPS-2", PR1):
            self.run_flow("link", "--task", str(tid), ref)
        self.fake(tickets={"PROJ-1": issue("PROJ-1", "In Review", "indeterminate"),
                           "OPS-2": issue("OPS-2", "Done", "done", assignee="")},
                  prs={PR1: pull(42, review="APPROVED", checks=[PASS, RUNNING])})
        self.run_flow("refresh")
        t = self.task(tid)
        self.assertEqual(t["tickets"][0]["live"]["status"], "In Review")
        self.assertEqual(t["tickets"][0]["live"]["category"], "indeterminate")
        self.assertEqual(t["tickets"][1]["live"]["project"], "OPS")
        self.assertEqual((t["prs"][0]["live"]["state"], t["prs"][0]["live"]["ci"]), ("OPEN", "pending"))
        self.assertTrue(t["refreshed"])
        out = self.run_flow("show", str(tid)).stdout
        self.assertIn("PROJ-1  In Review  Do it  (Sam)", out)
        self.assertIn("OPS-2  Done  Do it  (unassigned)", out)
        self.assertIn("acme/infra#42  open, approved, CI pending  PR 42  (by me)", out)
        self.assertIn("refreshed just now", out)

    def test_single_ticket_and_missing_ticket(self):
        a, b = self.new(), self.new()
        self.run_flow("link", "--task", str(a), "PROJ-1")
        self.fake(tickets={"PROJ-1": issue("PROJ-1", "To Do", "new")}, prs={})
        self.run_flow("refresh")
        self.assertEqual(self.task(a)["tickets"][0]["live"]["status"], "To Do")
        self.run_flow("link", "--task", str(b), "PROJ-404")
        r = self.run_flow("refresh", ok=False)
        self.assertIn("Issue does not exist", r.stderr)
        self.assertEqual(self.task(a)["tickets"][0]["live"]["status"], "To Do")
        self.assertIn("error", self.task(b)["tickets"][0])

    def test_github_issue_status(self):
        tid = str(self.new())
        urls = [f"https://github.com/acme/infra/issues/{n}" for n in range(1, 8)]
        for u in urls:
            self.run_flow("link", "--task", tid, u)
        self.fake(tickets={}, prs={}, issues={
            urls[0]: gh_issue(), urls[1]: gh_issue(assignees=["sam"]),
            urls[2]: gh_issue(state="CLOSED", reason="COMPLETED"),
            urls[3]: gh_issue(state="CLOSED", reason="NOT_PLANNED"),
            urls[4]: gh_issue(board="In Progress"), urls[5]: gh_issue(board="Done"), urls[6]: gh_issue(board="Todo")})
        self.run_flow("refresh")
        live = [k["live"] for k in self.task(int(tid))["tickets"]]
        self.assertEqual([(l["status"], l["category"]) for l in live], [
            ("Open", "new"), ("Open", "indeterminate"), ("Closed", "done"), ("Closed (not planned)", "done"),
            ("In Progress", "indeterminate"), ("Done", "done"), ("Todo", "new")])
        self.assertEqual((live[1]["assignee"], live[0]["project"], live[0]["url"]), ("sam", "acme/infra", urls[0]))
        self.assertIn("acme/infra#2  Open  Fix it  (sam)", self.run_flow("show", tid).stdout)

    def test_github_issue_own_status_wins(self):
        tid = str(self.new())
        urls = [f"https://github.com/acme/infra/issues/{n}" for n in range(1, 7)]
        for u in urls:
            self.run_flow("link", "--task", tid, u)
        issues = {
            urls[0]: gh_issue(status=("Draft", "backlog"), board="In Progress"),
            urls[1]: gh_issue(status=("Todo", "planned")),
            urls[2]: gh_issue(status=("In review", "started")),
            urls[3]: gh_issue(state="CLOSED", reason="DUPLICATE", status=("Duplicate", "duplicate")),
            urls[4]: gh_issue(status=("Blocked", "something_new")),
            urls[5]: gh_issue(state="CLOSED", status=("Shipped", "something_new"))}
        self.fake(tickets={}, prs={}, issues=issues)
        self.run_flow("refresh")
        live = [k["live"] for k in self.task(int(tid))["tickets"]]
        self.assertEqual([(l["status"], l["category"]) for l in live], [
            ("Draft", "new"), ("Todo", "new"), ("In review", "indeterminate"), ("Duplicate", "done"),
            ("Blocked", "indeterminate"), ("Shipped", "done")])
        self.fake(tickets={}, prs={}, issues=issues, no_project_scope=True)
        self.run_flow("refresh")
        live = [k["live"] for k in self.task(int(tid))["tickets"]]
        self.assertEqual([l["status"] for l in live], ["Draft", "Todo", "In review", "Duplicate", "Blocked", "Shipped"])
        board = {urls[0]: gh_issue(board="In Progress")}
        self.fake(tickets={}, prs={}, issues=board, no_project_scope=True)
        self.run_flow("refresh", "--task", tid, ok=False)
        self.assertEqual(self.task(int(tid))["tickets"][0]["live"]["status"], "Open")
        self.fake(tickets={}, prs={}, issues=issues, no_status=True)
        self.run_flow("refresh")
        live = [k["live"] for k in self.task(int(tid))["tickets"]]
        self.assertEqual([l["status"] for l in live], ["Open"] * 3 + ["Closed"] + ["Open", "Closed"])

    def test_open_issue_after_a_merge_needs_you_and_missing_issue_is_stale(self):
        tid = str(self.new())
        self.run_flow("link", "--task", tid, PR1)
        self.run_flow("link", "--task", tid, ISSUE1)
        self.run_flow("edit", tid, "--stage", "deploy")
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED", closes=["acme/infra#6"])}, issues={ISSUE1: gh_issue()})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), ["#6 is still Open but #42 is merged"])
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED")}, issues={})
        r = self.run_flow("refresh", ok=False)
        self.assertIn("Could not resolve to an Issue", r.stderr)
        k = self.task(int(tid))["tickets"][0]
        self.assertEqual((k["live"]["status"], bool(k["error"])), ("Open", True))

    def test_refresh_prs_fetches_only_open_prs(self):
        tid = str(self.new())
        pr2 = "https://github.com/acme/infra/pull/43"
        for ref in (PR1, pr2, "PROJ-1"):
            self.run_flow("link", "--task", tid, ref)
        self.fake(tickets={"PROJ-1": issue("PROJ-1", "To Do", "new")}, prs={PR1: pull(42, state="MERGED"), pr2: pull(43)})
        self.run_flow("refresh")
        full = self.task(int(tid))["refreshed"]
        self.fake(tickets={}, prs={pr2: pull(43, state="MERGED")}, twg_down=True)
        self.status("--refresh-prs")
        t = self.task(int(tid))
        self.assertEqual([p["live"]["state"] for p in t["prs"]], ["MERGED", "MERGED"])
        self.assertNotIn("error", t["prs"][0])
        self.assertNotIn("error", t["tickets"][0])
        self.assertEqual(t["refreshed"], full)
        self.fake(tickets={}, prs={}, gh_down=True)
        self.status("--refresh-prs")

    def test_status_names_the_tasks_folder(self):
        self.assertEqual(self.status()["tasks_dir"], os.path.join(self.tmp.name, "tasks"))
        self.assertLess(self.status()["read_at"], self.status()["read_at"])

    def test_a_ticket_not_yet_read_keeps_a_merged_task_from_moving_on(self):
        tid = str(self.new())
        self.run_flow("link", "--task", tid, PR1)
        self.run_flow("link", "--task", tid, "PROJ-1")
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED")}, twg_down=True)
        self.run_flow("refresh", ok=False)
        self.assertEqual(self.needs_of(int(tid)), [])
        self.fake(tickets={"PROJ-1": issue("PROJ-1", "Done", "done")}, prs={PR1: pull(42, state="MERGED")})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), ["all PRs are merged; move the task to deploy or done"])

    def test_refresh_keeps_status_written_after_it_started(self):
        tid = self.new()
        self.run_flow("link", "--task", str(tid), PR1)
        path = os.path.join(self.tmp.name, "tasks", f"{tid}.json")

        def rewrite(**fields):
            with open(path) as f:
                t = json.load(f)
            t["prs"][0].update(live={"state": "MERGED"}, checked=fields.pop("checked"))
            t.update(fields)
            with open(path, "w") as f:
                json.dump(t, f)

        # A refresh that started later writes while this slow one is still fetching.
        self.fake(tickets={}, prs={PR1: pull(42)}, gh_delay=2)
        slow = subprocess.Popen([sys.executable, FLOW, "refresh"], env=self.env, cwd=self.tmp.name,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
        later = datetime.datetime.now(datetime.timezone.utc).isoformat()
        rewrite(checked=later, refreshed=later)
        slow.wait()
        t = self.task(tid)
        self.assertEqual((t["prs"][0]["live"]["state"], t["refreshed"]), ("MERGED", later))
        # A time ahead of the clock (it was set back since) is old data, not newer.
        rewrite(checked="2999-01-01T00:00:00+00:00", refreshed="2999-01-01T00:00:00+00:00")
        self.fake(tickets={}, prs={PR1: pull(42)})
        self.run_flow("refresh")
        t = self.task(tid)
        self.assertEqual(t["prs"][0]["live"]["state"], "OPEN")
        self.assertNotEqual(t["refreshed"], "2999-01-01T00:00:00+00:00")

    def test_attach_by_id_or_name_and_detach(self):
        tid = str(self.new())
        self.fake(spaces=[space("sp1", "infra"), space("sp2", "api")])
        self.run_flow("attach", "--task", tid, "sp1")
        self.assertIn("already attached", self.run_flow("attach", "--task", tid, "infra").stdout)
        self.run_flow("attach", "--task", tid, "api")
        spaces = self.task(int(tid))["spaces"]
        self.assertEqual([(s["id"], s["name"], s["machine"], s["added"]["by"]) for s in spaces],
                         [("sp1", "infra", None, "command"), ("sp2", "api", None, "command")])
        self.run_flow("detach", "--task", tid, "infra")
        self.assertEqual([s["id"] for s in self.task(int(tid))["spaces"]], ["sp2"])
        r = self.run_flow("detach", "--task", tid, "infra", ok=False)
        self.assertIn("is not attached to task", r.stderr)

    def test_attaching_a_space_on_another_task_moves_it(self):
        a, b = str(self.new("A")), str(self.new("B"))
        self.fake(spaces=[space("sp1", "infra")])
        self.run_flow("attach", "--task", a, "sp1")
        r = self.run_flow("attach", "--task", b, "sp1")
        self.assertIn(f"moved from task {a}: infra", r.stdout)
        self.assertEqual(self.task(int(a))["spaces"], [])
        self.assertEqual([s["id"] for s in self.task(int(b))["spaces"]], ["sp1"])

    def test_attach_refuses_unknown_ambiguous_or_unlisted_spaces(self):
        tid = str(self.new())
        self.fake(spaces=[space("sp1", "infra"), space("sp2", "infra")])
        self.assertIn("no open Herdr space", self.run_flow("attach", "--task", tid, "nope", ok=False).stderr)
        self.assertIn("2 spaces are called 'infra'", self.run_flow("attach", "--task", tid, "infra", ok=False).stderr)
        self.fake(herdr_down=True)
        self.assertIn("can't list Herdr's spaces", self.run_flow("attach", "--task", tid, "sp1", ok=False).stderr)
        self.run_flow("archive", tid)
        self.fake(spaces=[space("sp1", "infra")])
        self.assertIn("is archived", self.run_flow("attach", "--task", tid, "sp1", ok=False).stderr)
        self.assertIn("needs --task", self.run_flow("attach", "sp1", ok=False).stderr)

    def test_link_without_task_uses_the_terminals_space(self):
        a, b = str(self.new("A")), str(self.new("B"))
        self.fake(spaces=[space("sp1", "infra"), space("sp2", "api")], terminals={"t1": "sp1", "t2": "sp2"})
        self.run_flow("attach", "--task", b, "sp1")
        env = {**self.env, "HC_TERMINAL_ID": "t1"}
        self.assertIn(f"linked to task {b}", self.run_flow("link", PR1, env=env).stdout)
        pr = self.task(int(b))["prs"][0]
        self.assertEqual((pr["added"]["by"], pr["added"]["terminal"]), ("command", "t1"))
        self.run_flow("unlink", PR1, env=env)
        self.assertEqual(self.task(int(b))["prs"], [])
        self.assertIn(f"linked to task {a}", self.run_flow("link", "--task", a, PR1, env=env).stdout)
        self.run_flow("archive", b)
        r = self.run_flow("link", PR2, env=env, ok=False)
        self.assertIn("this terminal's space is on no task", r.stderr)

    def test_link_without_task_elsewhere_lists_tasks_and_links_nothing(self):
        tid = str(self.new("A"))
        self.fake(spaces=[space("sp1", "infra")], terminals={"t1": "sp1"})
        r = self.run_flow("link", PR1, env={**self.env, "HC_TERMINAL_ID": "t1"}, ok=False)
        self.assertIn("this terminal's space is on no task", r.stderr)
        self.assertIn(" A", r.stderr)
        r = self.run_flow("link", PR1, env={**self.env, "HC_TERMINAL_ID": "gone"}, ok=False)
        self.assertIn("not run in a Herdr terminal", r.stderr)
        self.assertIn("not run in a Herdr terminal", self.run_flow("link", PR1, ok=False).stderr)
        self.assertEqual(self.task(int(tid))["prs"], [])

    def test_attach_without_space_attaches_the_terminals_space(self):
        tid = str(self.new())
        self.fake(spaces=[space("sp1", "infra")], terminals={"t1": "sp1"})
        env = {**self.env, "HC_TERMINAL_ID": "t1"}
        self.assertIn(f"attached to task {tid}: infra", self.run_flow("attach", "--task", tid, env=env).stdout)
        self.assertIn("already attached", self.run_flow("attach", env=env).stdout)
        self.assertIn("give a space id or name", self.run_flow("attach", "--task", tid, ok=False).stderr)
        self.assertIn("give a space id or name", self.run_flow("detach", "--task", tid, ok=False).stderr)
        self.assertIn(f"detached from task {tid}: infra", self.run_flow("detach", env=env).stdout)

    def auto(self, checkout, prs, tickets=None, issues=None, **fx):
        """A task with space sp1 attached, whose one terminal works in checkout."""
        tid = str(self.new())
        fixture = dict(spaces=[space("sp1", "infra", ["t1"])], terminals={"t1": {"space": "sp1", "cwd": checkout}},
                       prs=prs, tickets=tickets or {}, issues=issues or {}, **fx)
        self.fake(**fixture)
        self.run_flow("attach", "--task", tid, "sp1")
        return tid, fixture

    def test_short_name_defaults_to_the_titles_first_words(self):
        tid = str(self.new("Rotate the signing keys for prod"))
        short = lambda: next(t["short"] for t in self.status()["tasks"] if t["id"] == int(tid))
        self.assertEqual(short(), "Rotate the signing")
        self.run_flow("edit", tid, "--short", "Keys")
        self.assertEqual(short(), "Keys")
        self.run_flow("edit", tid, "--short", "")
        self.assertEqual(short(), "Rotate the signing")

    def test_new_tasks_take_the_least_used_color_and_it_can_change(self):
        color = lambda tid: next(t["color"] for t in self.status("--all")["tasks"] if t["id"] == tid)
        ids = [self.new(f"T{n}") for n in range(7)]
        self.assertEqual([color(i) for i in ids], ["ansi6", "ansi3", "ansi4", "ansi5", "ansi2", "ansi1", "ansi6"])
        self.run_flow("archive", str(ids[1]))
        self.assertEqual(color(self.new("T7")), "ansi3")
        self.run_flow("edit", str(ids[0]), "--color", "ansi1")
        self.assertEqual(color(ids[0]), "ansi1")
        self.run_flow("edit", str(ids[0]), "--color", "pink", ok=False)

    def test_auto_detect_links_the_branch_pr_and_its_tickets(self):
        path = repo(os.path.join(self.tmp.name, "infra", "sub"), "feat/plt-7-keys")
        tid, fx = self.auto(path, branches={"acme/infra:feat/plt-7-keys": [
                                {"url": "https://github.com/acme/infra/pull/40", "state": "CLOSED", "number": 40},
                                {"url": PR1, "state": "OPEN", "number": 42}]},
                            prs={PR1: pull(42, title="PLT-7: rotate keys, UTF-8 safe", branch="feat/plt-7-keys",
                                           closes=["acme/infra#6"])},
                            tickets={"PLT-7": issue("PLT-7", "In Progress", "indeterminate")},
                            issues={ISSUE1: gh_issue()})
        self.run_flow("refresh")
        t = self.task(int(tid))
        self.assertEqual([(p["url"], p["added"]["by"]) for p in t["prs"]], [(PR1, "auto")])
        self.assertEqual(sorted((k["key"], k["added"]["by"], k["live"]["status"]) for k in t["tickets"]),
                         [("PLT-7", "auto", "In Progress"), ("acme/infra#6", "auto", "Open")])
        self.assertIn("auto-detected", self.run_flow("show", tid).stdout)

    def test_unlinked_auto_items_stay_off_until_linked_by_hand(self):
        path = repo(os.path.join(self.tmp.name, "infra"), "feat/plt-7-keys")
        tid, fx = self.auto(path, branches={"acme/infra:feat/plt-7-keys": [{"url": PR1, "state": "MERGED", "number": 42,
                                                                             "headRefOid": head(path)}]},
                            prs={PR1: pull(42, state="MERGED", title="PLT-7: rotate keys")},
                            tickets={"PLT-7": issue("PLT-7", "Done", "done")})
        self.run_flow("refresh")
        self.run_flow("unlink", "--task", tid, PR1)
        self.run_flow("unlink", "--task", tid, "PLT-7")
        self.run_flow("refresh")
        t = self.task(int(tid))
        self.assertEqual((t["prs"], t["tickets"]), ([], []))
        self.run_flow("link", "--task", tid, PR1)
        self.run_flow("refresh")
        t = self.task(int(tid))
        self.assertEqual([p["added"]["by"] for p in t["prs"]], ["command"])
        self.assertEqual(t["tickets"], [])

    def test_auto_detect_reads_jj_style_detached_heads_and_skips_main(self):
        jj = repo(os.path.join(self.tmp.name, "jj"), "feat/x", detached=True)
        on_main = repo(os.path.join(self.tmp.name, "main"), "main")
        branches = {"acme/infra:feat/x": [{"url": PR1, "state": "OPEN", "number": 42}],
                    "acme/infra:main": [{"url": PR2, "state": "OPEN", "number": 7}]}
        tid, fx = self.auto(jj, branches=branches, prs={PR1: pull(42), PR2: pull(7)})
        self.run_flow("refresh")
        self.assertEqual([p["number"] for p in self.task(int(tid))["prs"]], [42])
        other = str(self.new("Other"))
        self.fake(**{**fx, "spaces": [space("sp1", "infra", ["t1"]), space("sp2", "main", ["t2"])],
                     "terminals": {"t1": {"space": "sp1", "cwd": jj}, "t2": {"space": "sp2", "cwd": on_main}}})
        self.run_flow("attach", "--task", other, "sp2")
        self.run_flow("refresh")
        self.assertEqual(self.task(int(other))["prs"], [])

    def test_auto_detect_ignores_spaces_on_other_machines_and_non_github_checkouts(self):
        gitlab = repo(os.path.join(self.tmp.name, "gl"), "feat/x", remote="git@gitlab.com:acme/infra.git")
        tid, fx = self.auto(gitlab, branches={"acme/infra:feat/x": [{"url": PR1, "state": "OPEN", "number": 42}]},
                            prs={PR1: pull(42)})
        self.run_flow("refresh")
        self.assertEqual(self.task(int(tid))["prs"], [])
        hub = repo(os.path.join(self.tmp.name, "gh"), "feat/x")
        self.fake(**{**fx, "spaces": [space("sp1", "infra", ["t1"], machine="box")],
                     "terminals": {"t1": {"space": "sp1", "cwd": hub}}})
        self.run_flow("refresh")
        self.assertEqual(self.task(int(tid))["prs"], [])

    def test_auto_detect_skips_fork_prs_and_old_merged_prs_on_a_reused_branch(self):
        path = repo(os.path.join(self.tmp.name, "infra"), "feat/x")
        fork = {"url": PR1, "state": "OPEN", "number": 42, "headRepository": {"name": "infra"},
                "headRepositoryOwner": {"login": "stranger"}}
        old = {"url": "https://github.com/acme/infra/pull/9", "state": "MERGED", "number": 9, "headRefOid": "0" * 40}
        tid, fx = self.auto(path, branches={"acme/infra:feat/x": [fork, old]}, prs={PR1: pull(42)})
        self.run_flow("refresh")
        self.assertEqual(self.task(int(tid))["prs"], [])
        mine = {"url": "https://github.com/acme/infra/pull/8", "state": "MERGED", "number": 8, "headRefOid": head(path)}
        self.fake(**{**fx, "branches": {"acme/infra:feat/x": [fork, old, mine]},
                     "prs": {"https://github.com/acme/infra/pull/8": pull(8, state="MERGED")}})
        self.run_flow("refresh")
        self.assertEqual([p["number"] for p in self.task(int(tid))["prs"]], [8])

    def test_a_merged_pr_whose_last_commit_was_made_on_github_still_links(self):
        path = repo(os.path.join(self.tmp.name, "infra"), "feat/x")
        merged = {"url": PR1, "state": "MERGED", "number": 42, "headRefOid": "f" * 40}
        tid, fx = self.auto(path, branches={"acme/infra:feat/x": [merged]}, prs={PR1: pull(42, state="MERGED")},
                            commits={PR1: [head(path), "f" * 40]})
        self.run_flow("refresh")
        self.assertEqual([p["number"] for p in self.task(int(tid))["prs"]], [42])

    def test_an_old_pr_merged_with_a_merge_commit_stays_off_a_reused_branch(self):
        path = repo(os.path.join(self.tmp.name, "infra"), "main")
        g = lambda *a: subprocess.run(["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                      check=True, capture_output=True)
        g("checkout", "-q", "-b", "feat/x")
        g("commit", "-q", "--allow-empty", "-m", "old work")
        old = head(path)
        g("checkout", "-q", "main")
        g("merge", "-q", "--no-ff", "-m", "Merge PR 9", "feat/x")
        g("update-ref", "refs/remotes/origin/main", "HEAD")
        g("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        g("branch", "-q", "-D", "feat/x")
        g("checkout", "-q", "-b", "feat/x")
        g("commit", "-q", "--allow-empty", "-m", "new work")
        merged = {"url": PR1, "state": "MERGED", "number": 42, "headRefOid": old}
        tid, fx = self.auto(path, branches={"acme/infra:feat/x": [merged]}, prs={PR1: pull(42, state="MERGED")})
        self.run_flow("refresh")
        self.assertEqual(self.task(int(tid))["prs"], [])
        # Without origin/HEAD, origin/main is the default; with no default at all, a merged PR isn't guessed at.
        g("symbolic-ref", "-d", "refs/remotes/origin/HEAD")
        self.run_flow("refresh")
        self.assertEqual(self.task(int(tid))["prs"], [])
        g("update-ref", "-d", "refs/remotes/origin/main")
        self.run_flow("refresh")
        self.assertEqual(self.task(int(tid))["prs"], [])

    def test_a_bad_key_guessed_from_a_pr_title_leaves_linked_tickets_fresh(self):
        path = repo(os.path.join(self.tmp.name, "infra"), "feat/x")
        tid, fx = self.auto(path, branches={"acme/infra:feat/x": [{"url": PR1, "state": "OPEN", "number": 42}]},
                            prs={PR1: pull(42, title="BAD-9: rotate keys")},
                            tickets={"PROJ-1": issue("PROJ-1", "In Review", "indeterminate")}, twg_fails_with=["BAD-9"])
        self.run_flow("link", "--task", tid, "PROJ-1")
        self.run_flow("refresh")
        k = next(k for k in self.task(int(tid))["tickets"] if k["key"] == "PROJ-1")
        self.assertEqual((k["live"]["status"], k.get("error")), ("In Review", None))

    def test_tickets_closed_without_being_done_are_marked_dropped(self):
        tid = str(self.new())
        for ref in ("PROJ-1", "PROJ-2", ISSUE1):
            self.run_flow("link", "--task", tid, ref)
        self.fake(tickets={"PROJ-1": issue("PROJ-1", "Won't Do", "done"), "PROJ-2": issue("PROJ-2", "Done", "done")},
                  prs={}, issues={ISSUE1: gh_issue(state="CLOSED", reason="NOT_PLANNED")})
        self.run_flow("refresh")
        got = {k["key"]: k["live"]["dropped"] for k in self.task(int(tid))["tickets"]}
        self.assertEqual(got, {"PROJ-1": True, "PROJ-2": False, "acme/infra#6": True})

    def test_values_starting_with_a_dash_save(self):
        tid = str(self.new())
        self.run_flow("edit", tid, "--notes=-wip", "--title=-later", "--short=-x")
        t = self.task(int(tid))
        self.assertEqual((t["notes"], t["title"], t["short"]), ("-wip", "-later", "-x"))
        new = int(self.run_flow("new", "--", "-draft").stdout)
        self.assertEqual(self.task(new)["title"], "-draft")

    def test_auto_detect_leaves_a_pr_on_the_task_that_has_it(self):
        path = repo(os.path.join(self.tmp.name, "infra"), "feat/plt-7-keys")
        owner = str(self.new("Owner"))
        self.run_flow("link", "--task", owner, PR1)
        self.run_flow("archive", owner)
        tid, fx = self.auto(path, branches={"acme/infra:feat/plt-7-keys": [{"url": PR1, "state": "OPEN", "number": 42}]},
                            prs={PR1: pull(42, title="PLT-7: rotate keys")},
                            tickets={"PLT-7": issue("PLT-7", "In Progress", "indeterminate")})
        self.run_flow("refresh")
        t = self.task(int(tid))
        self.assertEqual((t["prs"], t["tickets"]), ([], []))
        self.run_flow("link", "--task", tid, PR1)
        self.assertEqual([p["number"] for p in self.task(int(tid))["prs"]], [42])

    def test_spaces_of_two_tasks_in_one_checkout_need_the_person_and_detect_nothing(self):
        path = repo(os.path.join(self.tmp.name, "infra"), "feat/x")
        tid, fx = self.auto(path, branches={"acme/infra:feat/x": [{"url": PR1, "state": "OPEN", "number": 42}]},
                            prs={PR1: pull(42)})
        other = str(self.new("Other"))
        fx = {**fx, "spaces": [space("sp1", "infra", ["t1"]), space("sp2", "infra-2", ["t2"])],
              "terminals": {"t1": {"space": "sp1", "cwd": path},
                            "t2": {"space": "sp2", "cwd": os.path.join(path, ".git", "..")}}}
        self.fake(**fx)
        self.run_flow("attach", "--task", other, "sp2")
        self.run_flow("refresh")
        rows = {t["id"]: t for t in self.status()["tasks"]}
        top = os.path.realpath(path)
        self.assertEqual(rows[int(tid)]["needs"], [f"infra shares its checkout {top} with task {other}"])
        self.assertEqual(rows[int(other)]["checkouts"], [{"need": f"infra-2 shares its checkout {top} with task {tid}",
                                                          "folder": top}])
        self.assertEqual((self.task(int(tid))["prs"], self.task(int(other))["prs"]), ([], []))
        self.fake(**{**fx, "terminals": {"t1": {"space": "sp1", "cwd": path}}})
        self.run_flow("refresh")
        self.assertEqual(len(self.needs_of(int(tid))), 1, "an unread terminal keeps the last known sharing")
        self.assertEqual(self.task(int(tid))["prs"], [])
        self.fake(**fx)
        self.run_flow("detach", "--task", other, "sp2")
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), [])
        self.assertEqual([p["number"] for p in self.task(int(tid))["prs"]], [42])

    def test_a_shared_checkout_without_a_github_remote_still_needs_the_person(self):
        path = repo(os.path.join(self.tmp.name, "tool"), "feat/x", remote="git@gitlab.com:acme/tool.git")
        tid, fx = self.auto(path, prs={})
        other = str(self.new("Other"))
        self.fake(**{**fx, "spaces": [space("sp1", "tool", ["t1"]), space("sp2", "tool-2", ["t2"])],
                     "terminals": {"t1": {"space": "sp1", "cwd": path}, "t2": {"space": "sp2", "cwd": path}}})
        self.run_flow("attach", "--task", other, "sp2")
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), [f"tool shares its checkout {os.path.realpath(path)} with task {other}"])

    def test_checkout_makes_a_worktree_for_the_task_and_attaches_a_space_there(self):
        origin = repo(os.path.join(self.tmp.name, "origin"), "main")
        path = os.path.join(self.tmp.name, "infra")
        subprocess.run(["git", "clone", "-q", origin, path], check=True, capture_output=True)
        tid = str(self.new())
        out = self.run_flow("checkout", "--task", tid, os.path.join(path, ".git", "..")).stdout
        dest = os.path.realpath(path) + f"-task-{tid}"
        self.assertIn(f"made {dest}", out)
        self.assertEqual(head(dest), head(origin))
        self.assertEqual([(sp["id"], sp["name"]) for sp in self.task(int(tid))["spaces"]], [("spnew", f"infra-task-{tid}")])
        self.assertIn("already exists", self.run_flow("checkout", "--task", tid, path, ok=False).stderr)
        other = str(self.new("Other"))
        self.fake(tickets={}, prs={}, herdr_down=True)
        self.assertIn("Herdr isn't running", self.run_flow("checkout", "--task", other, path, ok=False).stderr)

    @unittest.skipUnless(shutil.which("jj"), "jj is not installed")
    def test_auto_detect_and_checkout_read_jj_workspaces(self):
        os.symlink(shutil.which("jj"), os.path.join(self.tmp.name, "fakebin", "jj"))
        origin = repo(os.path.join(self.tmp.name, "origin"), "main")
        subprocess.run(["git", "-C", origin, "branch", "feat/x"], check=True)
        path = os.path.join(self.tmp.name, "infra")
        env = {**os.environ, "JJ_CONFIG": os.path.join(self.tmp.name, "jj.toml")}
        with open(env["JJ_CONFIG"], "w") as f:
            f.write('user.name = "t"\nuser.email = "t@t"\n')
        self.env["JJ_CONFIG"] = env["JJ_CONFIG"]
        jjr = lambda *a, cwd=path: subprocess.run(["jj", *a], cwd=cwd, env=env, check=True, capture_output=True)
        jjr("git", "clone", origin, path, cwd=self.tmp.name)
        jjr("git", "remote", "set-url", "origin", "git@github.com:acme/infra.git")
        jjr("new", "feat/x@origin")
        tid = str(self.new())
        out = self.run_flow("checkout", "--task", tid, path).stdout
        dest = os.path.realpath(path) + f"-task-{tid}"
        self.assertIn(f"made {dest}", out)
        jjr("bookmark", "create", "feat/y", "-r", "@", cwd=dest)
        self.fake(spaces=[space("spnew", "infra", ["t1"])], terminals={"t1": {"space": "spnew", "cwd": dest}},
                  branches={"acme/infra:feat/y": [{"url": PR1, "state": "OPEN", "number": 42}]},
                  prs={PR1: pull(42)}, tickets={})
        self.run_flow("refresh")
        self.assertEqual([p["number"] for p in self.task(int(tid))["prs"]], [42])
        # A failed checkout leaves a workspace of the same name elsewhere registered.
        other = str(self.new("Other"))
        jjr("workspace", "add", "--name", f"infra-task-{other}", os.path.join(self.tmp.name, "elsewhere"))
        self.assertIn("can't make", self.run_flow("checkout", "--task", other, path, ok=False).stderr)
        self.assertIn(f"infra-task-{other}:", jjr("workspace", "list").stdout.decode())

    def test_closed_space_shows_closed_and_still_detaches(self):
        tid = str(self.new())
        self.fake(spaces=[space("sp1", "infra")])
        self.run_flow("attach", "--task", tid, "sp1")
        self.assertNotIn("(closed)", self.run_flow("show", tid).stdout)
        self.fake(spaces=[])
        self.assertIn("infra  sp1  (closed)", self.run_flow("show", tid).stdout)
        self.fake(herdr_down=True)
        self.assertNotIn("(closed)", self.run_flow("show", tid).stdout)
        self.run_flow("detach", "--task", tid, "sp1")
        self.assertEqual(self.task(int(tid))["spaces"], [])

    def test_refresh_records_the_machine_of_spaces_attached_before_machines_were_kept(self):
        tid = str(self.new())
        self.fake(spaces=[space("sp1", "infra"), space("sp2", "api", machine="box")])
        self.run_flow("attach", "--task", tid, "sp1")
        self.run_flow("attach", "--task", tid, "sp2")
        path = os.path.join(self.tmp.name, "tasks", f"{tid}.json")
        with open(path) as f:
            t = json.load(f)
        for sp in t["spaces"]:
            del sp["machine"]
        with open(path, "w") as f:
            json.dump(t, f)
        self.fake(spaces=[space("sp2", "api", machine="box")], tickets={}, prs={})
        self.status("--refresh")
        self.assertEqual([(s["id"], s.get("machine", "unknown")) for s in self.task(int(tid))["spaces"]],
                         [("sp1", "unknown"), ("sp2", "box")])

    def test_an_unreadable_state_file_is_relearned_not_a_crash(self):
        tid = str(self.new())
        self.run_flow("link", "--task", tid, PR1)
        with open(os.path.join(self.tmp.name, "state.json"), "w") as f:
            f.write('{"github_lo')
        self.fake(tickets={}, prs={PR1: pull(42, review="APPROVED")})
        self.assertEqual(self.needs_of(int(tid)), [])
        self.run_flow("show", tid)
        self.run_flow("refresh")
        with open(os.path.join(self.tmp.name, "state.json")) as f:
            self.assertEqual(json.load(f), {"github_login": "me"})
        self.assertEqual(self.needs_of(int(tid)), ["acme/infra#42 is approved and ready to merge"])
        self.assertEqual([n for n in os.listdir(self.tmp.name) if n.endswith(".tmp")], [])

    def test_tasks_saved_before_spaces_existed_load_with_none(self):
        tid = str(self.new())
        path = os.path.join(self.tmp.name, "tasks", f"{tid}.json")
        with open(path) as f:
            t = json.load(f)
        del t["spaces"]
        with open(path, "w") as f:
            json.dump(t, f)
        self.assertEqual(self.task(int(tid))["spaces"], [])
        self.fake(spaces=[space("sp1", "infra")])
        self.run_flow("attach", "--task", tid, "sp1")
        listed = json.loads(self.run_flow("status", "--json", "--all").stdout)["tasks"]
        self.assertEqual([s["id"] for s in listed[0]["spaces"]], ["sp1"])

    def test_ci_results(self):
        tid = str(self.new())
        urls = [f"https://github.com/acme/infra/pull/{n}" for n in range(1, 6)]
        for u in urls:
            self.run_flow("link", "--task", tid, u)
        self.fake(tickets={}, prs={
            urls[0]: pull(1), urls[1]: pull(2, checks=[PASS]), urls[2]: pull(3, checks=[PASS, FAIL]),
            urls[3]: pull(4, checks=[RUNNING]),
            urls[4]: pull(5, checks=[{"__typename": "StatusContext", "state": "PENDING"}])})
        self.run_flow("refresh")
        self.assertEqual([p["live"]["ci"] for p in self.task(int(tid))["prs"]],
                         ["none", "passing", "failing", "pending", "pending"])

    def test_failed_refresh_keeps_last_status_marks_stale_and_reports_once(self):
        tid = self.new()
        pr2 = "https://github.com/acme/infra/pull/43"
        for ref in (PR1, pr2, "PROJ-1"):
            self.run_flow("link", "--task", str(tid), ref)
        self.fake(tickets={"PROJ-1": issue("PROJ-1", "To Do", "new")}, prs={PR1: pull(42), pr2: pull(43)})
        self.run_flow("refresh")
        self.fake(tickets={}, prs={}, gh_down=True, twg_down=True)
        r = self.run_flow("status", "--refresh", ok=False)
        self.assertEqual(r.stderr.count("gh auth login"), 1)
        self.assertEqual(r.stderr.count("Unauthorized"), 1)
        self.assertIn("stale", r.stdout)
        t = self.task(tid)
        self.assertEqual(t["prs"][0]["live"]["state"], "OPEN")
        self.assertEqual(t["tickets"][0]["live"]["status"], "To Do")
        self.assertTrue(all(i["error"] for i in t["prs"] + t["tickets"]))
        self.assertIn("stale: gh: To get started", self.run_flow("show", str(tid)).stdout)
        self.fake(tickets={"PROJ-1": issue("PROJ-1", "To Do", "new")}, prs={PR1: pull(42), pr2: pull(43)})
        self.run_flow("refresh")
        self.assertFalse(self.status()["tasks"][0]["stale"])

    def test_missing_tools_are_reported_not_fatal(self):
        tid = self.new()
        self.run_flow("link", "--task", str(tid), "PROJ-1")
        self.run_flow("link", "--task", str(tid), PR1)
        env = {**self.env, "PATH": "/usr/bin:/bin"}
        r = self.run_flow("refresh", ok=False, env=env)
        self.assertIn("twg is not installed", r.stderr)
        self.assertIn("gh is not installed", r.stderr)
        self.assertEqual(len(json.loads(self.run_flow("tasks", "--json", env=env).stdout)), 1)

    def test_ticket_left_behind_after_a_merge(self):
        tid = str(self.new())
        for ref in (PR1, "PROJ-1", "PROJ-2", "PROJ-3", "PROJ-4"):
            self.run_flow("link", "--task", tid, ref)
        self.fake(tickets={"PROJ-1": issue("PROJ-1", "In Review", "indeterminate"),
                           "PROJ-2": issue("PROJ-2", "Backlog", "new"),
                           "PROJ-3": issue("PROJ-3", "Closed", "done"),
                           "PROJ-4": issue("PROJ-4", "Backlog", "new")},
                  prs={PR1: pull(42)})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), [])
        self.fake(tickets={"PROJ-1": issue("PROJ-1", "In Review", "indeterminate"),
                           "PROJ-2": issue("PROJ-2", "Backlog", "new"),
                           "PROJ-3": issue("PROJ-3", "Closed", "done"),
                           "PROJ-4": issue("PROJ-4", "Backlog", "new")},
                  prs={PR1: pull(42, state="MERGED", title="PROJ-1 and PROJ-3: rotate keys", branch="feat/proj-2-keys")})
        self.run_flow("refresh")
        needs = self.needs_of(int(tid))
        self.assertEqual(needs, ["PROJ-1 is still In Review but acme/infra#42 is merged",
                                 "PROJ-2 is still Backlog but acme/infra#42 is merged"])

    def test_merged_pr_flags_only_tickets_it_names_or_closes(self):
        tid = str(self.new())
        own, other = "https://github.com/acme/infra/issues/8", "https://github.com/acme/infra/issues/9"
        for ref in (own, other, PR1):
            self.run_flow("link", "--task", tid, ref)
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED", closes=["acme/infra#8"])},
                  issues={own: gh_issue(state="CLOSED", status=("Done", "completed")),
                          other: gh_issue(status=("Backlog", "backlog"))})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), [])

    def test_waiting_tickets_share_one_line_per_status(self):
        tid = str(self.new())
        issues = [f"https://github.com/acme/infra/issues/{n}" for n in (9, 10, 11)]
        for ref in (*issues, PR1):
            self.run_flow("link", "--task", tid, ref)
        self.run_flow("edit", tid, "--stage", "build")
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED", closes=CLOSES)},
                  issues={u: gh_issue(status=("Backlog", "backlog")) for u in issues})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), ["#9, #10 and #11 are still Backlog but #42 is merged"])
        other = "https://github.com/acme/api/pull/9"
        self.run_flow("link", "--task", tid, other)
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED", closes=CLOSES), other: pull(9)},
                  issues={u: gh_issue(status=("Backlog", "backlog")) for u in issues})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), [
            "acme/infra#9, acme/infra#10 and acme/infra#11 are still Backlog but acme/infra#42 is merged"])
        self.run_flow("unlink", "--task", tid, other)
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED", closes=CLOSES)},
                  issues={u: gh_issue(state="CLOSED", status=("Done", "completed")) for u in issues})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), ["all PRs are merged; move the task to deploy or done"])

    def test_my_approved_pr_with_passing_ci_needs_merging(self):
        tid = str(self.new())
        urls = [f"https://github.com/acme/infra/pull/{n}" for n in range(1, 6)]
        for u in urls:
            self.run_flow("link", "--task", tid, u)
        self.fake(tickets={}, prs={
            urls[0]: pull(1, review="APPROVED", checks=[PASS]),
            urls[1]: pull(2, review="APPROVED"),
            urls[2]: pull(3, review="APPROVED", checks=[FAIL]),
            urls[3]: pull(4, review="APPROVED", draft=True),
            urls[4]: pull(5, review="APPROVED", author="sam")})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), ["acme/infra#1 is approved and ready to merge",
                                                   "acme/infra#2 is approved and ready to merge"])

    def test_unanswered_review_threads_on_my_open_pr_need_me(self):
        tid = str(self.new())
        theirs = "https://github.com/acme/infra/pull/43"
        for u in (PR1, theirs):
            self.run_flow("link", "--task", tid, u)
        self.fake(tickets={}, prs={PR1: pull(42), theirs: pull(43, author="sam")}, threads={
            PR1: [thread(cid=1, draft="me"), thread(cid=2, author="sam", outdated=True), thread(cid=3, last="me"),
                  thread(cid=4, resolved=True), thread(cid=6, author="me", unsent=True)],
            theirs: [thread(cid=5)]})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), ["acme/infra#42 has 2 unanswered review comments"])
        row = next(t for t in self.status()["tasks"] if t["id"] == int(tid))
        self.assertEqual([(p["number"], p["unanswered"]) for p in row["prs"]], [(42, 2), (43, 0)])
        self.assertEqual(row["reviews"], [{"need": "acme/infra#42 has 2 unanswered review comments", "pr": PR1,
                                           "repo": "acme/infra", "number": 42, "head_repo": "fork/infra"}])
        self.assertIn("2 unanswered review comments (flow comments acme/infra#42)", self.run_flow("show", tid).stdout)
        # The 1-minute PR refresh sees a reply; a failed thread read keeps the last count.
        self.fake(tickets={}, prs={PR1: pull(42), theirs: pull(43, author="sam")}, threads={PR1: [thread(cid=1, last="me"), thread(cid=2, author="sam")]})
        self.status("--refresh-prs")
        self.assertEqual(self.needs_of(int(tid)), ["acme/infra#42 has 1 unanswered review comment"])
        self.fake(tickets={}, prs={PR1: pull(42), theirs: pull(43, author="sam")}, threads_down=True)
        self.status("--refresh-prs", ok=False)
        self.assertEqual(self.needs_of(int(tid)), ["acme/infra#42 has 1 unanswered review comment"])
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED"), theirs: pull(43, author="sam")}, threads={PR1: [thread(cid=2, author="sam")]})
        self.status("--refresh-prs")
        self.assertEqual([n for n in self.needs_of(int(tid)) if "unanswered" in n], [])

    def test_comments_prints_unanswered_threads_by_link_or_number(self):
        tid = str(self.new())
        self.run_flow("link", "--task", tid, PR1)
        self.run_flow("link", "--task", tid, ISSUE1)
        self.fake(threads={PR1: [thread(cid=7, outdated=True, body="Use a variable.\nNot a literal."),
                                 thread(cid=8, last="me")]})
        out = self.run_flow("comments", PR1).stdout
        self.assertEqual(out.splitlines()[:5], [
            "acme/infra#42: 1 unanswered review comment", "", "main.tf:3  copilot  (outdated)",
            "  thread PRRT_7  comment 7  https://github.com/acme/infra/pull/42#discussion_r7", "  > Use a variable."])
        data = json.loads(self.run_flow("comments", "--task", tid, "--json", "#42").stdout)
        self.assertEqual([(th["id"], th["comment"], th["path"]) for th in data["threads"]], [("PRRT_7", 7, "main.tf")])
        self.assertIn("is an issue, not a PR", self.run_flow("comments", "--task", tid, "#6", ok=False).stderr)
        self.assertIn("needs --task", self.run_flow("comments", "42", ok=False).stderr)
        self.assertIn("is not a GitHub PR link", self.run_flow("comments", "--task", tid, ISSUE1, ok=False).stderr)
        self.assertIn("is not a PR link or number", self.run_flow("comments", "--task", tid, "abc", ok=False).stderr)

    def test_review_threads_are_read_past_the_first_page(self):
        tid = str(self.new())
        self.run_flow("link", "--task", tid, PR1)
        self.fake(tickets={}, prs={PR1: pull(42)}, page_size=2, threads={
            PR1: [thread(cid=1, resolved=True), thread(cid=2, resolved=True), thread(cid=3, resolved=True),
                  thread(cid=4), thread(cid=5)]})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), ["acme/infra#42 has 2 unanswered review comments"])

    def test_review_requested_from_me(self):
        tid = str(self.new())
        pr2 = "https://github.com/acme/infra/pull/43"
        self.run_flow("link", "--task", tid, PR1)
        self.run_flow("link", "--task", tid, pr2)
        self.fake(tickets={}, login="Me", prs={PR1: pull(42, author="sam", requested=["me"]),
                                               pr2: pull(43, author="sam", requested=["kim"])})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), ["acme/infra#42 by sam asks for your review"])

    def test_all_prs_merged_but_task_before_deploy(self):
        tid = str(self.new())
        pr2 = "https://github.com/acme/infra/pull/43"
        self.run_flow("link", "--task", tid, PR1)
        self.run_flow("link", "--task", tid, pr2)
        self.run_flow("edit", tid, "--stage", "build")
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED"), pr2: pull(43)})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), [])
        self.fake(tickets={}, prs={PR1: pull(42, state="MERGED"), pr2: pull(43, state="CLOSED")})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), ["all PRs are merged; move the task to deploy or done"])
        self.run_flow("edit", tid, "--stage", "deploy")
        self.assertEqual(self.needs_of(int(tid)), [])

    def test_closed_prs_alone_ask_nothing(self):
        tid = str(self.new())
        self.run_flow("link", "--task", tid, PR1)
        self.fake(tickets={}, prs={PR1: pull(42, state="CLOSED")})
        self.run_flow("refresh")
        self.assertEqual(self.needs_of(int(tid)), [])

    def test_archived_tasks_are_not_refreshed_and_never_need_you(self):
        a, b = self.new("Quiet"), self.new("Busy")
        self.run_flow("link", "--task", str(a), PR1)
        self.run_flow("link", "--task", str(b), PR1)
        self.run_flow("archive", str(a))
        self.fake(tickets={}, prs={PR1: pull(42, review="APPROVED")})
        self.run_flow("refresh")
        self.assertNotIn("live", self.task(a)["prs"][0])
        rows = self.status()["tasks"]
        self.assertEqual([r["id"] for r in rows], [b])
        rows = self.status("--all")["tasks"]
        self.assertEqual(sorted(r["id"] for r in rows), [a, b])
        quiet = next(r for r in rows if r["id"] == a)
        self.assertEqual((quiet["archived"], quiet["needs"], quiet["prs"][0]["url"]), (True, [], PR1))

    def test_status_lists_tasks_that_need_you_first(self):
        a, b = self.new("Calm"), self.new("Urgent")
        self.run_flow("link", "--task", str(b), PR1)
        self.fake(tickets={}, prs={PR1: pull(42, review="APPROVED")})
        self.run_flow("refresh")
        self.assertEqual([r["id"] for r in self.status()["tasks"]], [b, a])
        c = self.new("Newer calm")
        self.assertEqual([r["id"] for r in self.status()["tasks"]], [b, c, a])
        out = self.run_flow("status").stdout
        self.assertLess(out.index("Urgent"), out.index("Calm"))
        self.assertIn("! acme/infra#42 is approved and ready to merge", out)


if __name__ == "__main__":
    unittest.main()
