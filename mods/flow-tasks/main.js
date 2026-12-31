// The Tasks button beside the tab bar (props.view "button") and the Tasks panel in the right stack.
import { View, div, svg } from "gpui-kit";
import { h_flex, v_flex, InputState, Input } from "gpui-base";
import { agents, checking, exec, home, layout, machines, nextCommand, panes, props, run, settings, setShared, shared, spaces, theme, watchFolder, window } from "herdr";
import { STAGES, data, exchange, execOn, findNode, flow, hasOpenPrs, learnRole, load, machineState, needCount, reachable, tasksDir, warn } from "./data.js";

const REFRESH_MS = 5 * 60 * 1000;
const PR_REFRESH_MS = 60 * 1000;
const FOCUS_GAP_MS = 60 * 1000;
const EXCHANGE_MS = 15 * 1000;
const ICON = "mods/workspace-chrome/circle-check.svg";

function panelShowsTasks() {
  const root = layout();
  const panel = findNode(root, "panel"), body = findNode(root, "panel-body");
  return Boolean(panel && !panel.hidden && body?.active === "tasks");
}

function ago(stamp) {
  if (!stamp) return "never refreshed";
  const secs = (Date.now() - Date.parse(stamp)) / 1000;
  for (const [unit, size] of [["d", 86400], ["h", 3600], ["m", 60]]) {
    if (secs >= size) return `refreshed ${Math.floor(secs / size)}${unit} ago`;
  }
  return "refreshed just now";
}

function lastRefresh(tasks) {
  return tasks.map(t => t.refreshed).filter(Boolean).sort().pop() ?? null;
}

function plural(n, word) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function sourceText(added) {
  if (!added) return "";
  const who = { command: "command", panel: "panel", auto: "auto-detected" }[added.by] ?? added.by;
  return `added by ${who}${added.terminal ? ` in terminal ${added.terminal}` : ""}`;
}

// Shared by every panel, so none starts a second agent: PRs Fix is looking up, and when it opened each review tab.
const fixing = new Set();
const fixStarted = new Map();
const COLORS = ["ansi6", "ansi3", "ansi4", "ansi5", "ansi2", "ansi1"];

// The task's color mark, the same square the sidebar draws beside its group header.
function swatch(t, x, size = 12) {
  return div().size(size).flex_none().rounded(4).bg(t[x.color] ?? t.ansi6);
}

// A doc as flow names it: a file on another machine starts with the machine.
function docName(d) {
  return d.machine ? `${d.machine}:${d.ref}` : d.ref;
}

function prLabel(p) {
  return `${p.repo}#${p.number}`;
}

// Where the space's work happens: a pane's live folder, preferring a git checkout; else the space's own folder.
function startFolder(sp) {
  const tabs = new Set((sp?.tabs ?? []).map(tab => tab.id));
  const own = panes().filter(p => tabs.has(p.tab) && p.cwd);
  const pick = own.find(p => p.focused && p.branch) ?? own.find(p => p.branch) ?? own[0];
  return pick?.cwd || sp?.folder || null;
}

// A Done stage or a done ticket in the theme's ANSI green (some themes make "done" blue), or a strong green where
// that one is too pale on the panel.
function doneColor(t) {
  const lum = hex => /^#[0-9a-f]{6}/i.test(hex ?? "") ? [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(c => c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0) : null;
  const [g, bg] = [lum(t.ansi2), lum(t.surface)];
  if (g == null || bg == null) return t.ansi2;
  const contrast = (Math.max(g, bg) + 0.05) / (Math.min(g, bg) + 0.05);
  return contrast >= 3 ? t.ansi2 : bg > 0.4 ? "#1f7a43" : "#4cc27a";
}

// A stage's color from the theme; null for Plan.
function stageColor(t, stage) {
  return { build: t.working, deploy: t.accent, done: doneColor(t) }[stage] ?? null;
}

// "owner/repo" from a github.com remote URL (https, ssh:// or scp-like ssh), lower case; null for other hosts.
function githubRepo(url) {
  const m = /^(?:https?:\/\/(?:[^@/\s]+@)?github\.com\/|ssh:\/\/git@github\.com(?::\d+)?\/|git@github\.com:)([^/\s]+\/[^/\s]+?)(?:\.git)?\/?$/i
    .exec(url.trim());
  return m ? m[1].toLowerCase() : null;
}

// Every GitHub repository a folder's remotes point at, from whichever repository holds it most closely: a git clone
// inside a jj repo is the clone, a jj repo without .git inside a git clone is the jj repo.
async function repos(folder, on) {
  const run = async (cmd, args) => {
    try { return await execOn(on, cmd, args, { cwd: folder }); } catch { return { code: 1, stdout: "" }; }
  };
  const parse = r => r.code === 0 ? r.stdout.split("\n").map(line => githubRepo(line.trim().split(/\s+/)[1] ?? "")).filter(Boolean) : [];
  // --ignore-working-copy: never snapshot the working copy of an agent working there.
  const [jjTop, gitTop] = await Promise.all([run("jj", ["--ignore-working-copy", "root"]), run("git", ["rev-parse", "--show-toplevel"])]);
  const jj = jjTop.code === 0 ? jjTop.stdout.trim() : null;
  const git = gitTop.code === 0 ? gitTop.stdout.trim() : null;
  // A colocated repo has both at the same top; jj wins there, falling back to git if jj can't list remotes.
  if (jj && (!git || jj.length >= git.length)) {
    const found = parse(await run("jj", ["--ignore-working-copy", "git", "remote", "list"]));
    if (found.length || jj !== git) return found;
  }
  return git ? parse(await run("git", ["remote", "-v"])) : [];
}

// Same marks as the sidebar's agent list, so a state reads the same in both.
function mark(t, status) {
  const slot = h_flex().size(14).flex_none().items_center().justify_center();
  const dot = div().size(7).rounded_full();
  if (status === "blocked") return slot.child(div().px(3).rounded(4).bg(t.blocked + "26").text_color(t.blocked)
    .text_size(10.5).font_semibold().child("!"));
  if (status === "working") return slot.child(svg("mods/workspace-chrome/spinner.svg").size(12).text_color(t.working).spin(900));
  if (status === "idle") return slot.child(dot.border(1.5).border_color(t.idle ?? t.dim));
  return status === "done" ? slot.child(dot.bg(t.done)) : slot;
}

// Herdr may report a space in its machine's home as "".
function sameFolder(sp, r) {
  if (!r.folder) return true;
  // A remote home space is listed as "": match by its terminals' folders (at or below the one asked for), if known.
  if (sp.folder === "" && sp.machine) {
    const tabs = new Set((sp.tabs ?? []).map(tab => tab.id));
    const want = r.folder.replace(/\/+$/, "");
    const cwds = panes().filter(p => tabs.has(p.tab) && p.cwd).map(p => p.cwd.replace(/\/+$/, ""));
    return !cwds.length || cwds.some(c => c === want || c.startsWith(want + "/"));
  }
  const norm = (f, machine) => (f === "" && !machine ? home() : f).replace(/\/+$/, "");
  return norm(sp.folder, sp.machine) === norm(r.folder, r.machine);
}

export default class Tasks extends View {
  init(_props, cx) {
    this.view = props()?.view === "button" ? "button" : "panel";
    if (this.view === "button") return this.initButton(cx);
    // Kept across a re-created panel, so a task stays open.
    try { const id = localStorage.getItem("open"); this.open = /^\d+$/.test(id ?? "") ? Number(id) : id || null; } catch { this.open = null; }
    this.editing = null;
    this.message = null;
    this.creating = false;
    this.picking = false;
    this.focusedInput = null;
    try { this.showArchived = localStorage.getItem("archived") === "1"; } catch { this.showArchived = false; }
    this.newInput = this.input("New task title", cx => this.createTask(cx));
    this.linkInput = this.input("Paste a PR or issue link, Jira key, URL or file path", cx => this.link(cx));
    this.editInput = this.input("", cx => this.saveEdit(cx));
    // "flow-tasks.open-<id>" opens a task's detail, for the sidebar's group headers.
    if (!checking()) cx.spawn(async cx => {
      for (;;) {
        const m = /^open-(\d+)$/.exec(await nextCommand());
        if (!m) continue;
        this.show(Number(m[1]));
        this.message = null;
        this.editing = null;
        this.picking = false;
        cx.notify();
      }
    });
  }

  show(id) {
    this.open = id;
    try { localStorage.setItem("open", id == null ? "" : String(id)); } catch {}
  }

  input(placeholder, submit) {
    const state = InputState.new({ placeholder });
    state.on("submit", (_e, cx) => submit(cx));
    state.on("focus", (_e, cx) => { this.focusedInput = state; cx.notify(); });
    state.on("blur", (_e, cx) => { if (this.focusedInput === state) this.focusedInput = null; cx.notify(); });
    return state;
  }

  initButton(cx) {
    if (checking()) return;
    this.wasShown = panelShowsTasks();
    this.wasActive = window()?.active ?? true;
    cx.spawn(async cx => { await learnRole(); this.homeSet = data().role === "home"; cx.notify(); });
    cx.timer.every(EXCHANGE_MS, cx => {
      // Once a minute while the window can't be seen.
      const due = window()?.visible !== false || Date.now() - (this.exchangedAt ?? 0) >= PR_REFRESH_MS - 5000;
      if (due) this.exchangeAll(cx);
    });
    cx.spawn(async cx => {
      // Local status first: it is quick and names the tasks folder ($FLOW_HOME) even when Jira or GitHub are slow.
      await load(false);
      await exec("mkdir", ["-p", tasksDir()]);
      cx.notify();
      this.refreshAll(cx);
      for (;;) {
        try {
          await watchFolder(tasksDir());
        } catch {
          // Herdr can refuse a watch (too many at once); look again in a minute instead.
          await cx.sleep(PR_REFRESH_MS);
        }
        await load(false);
        cx.notify();
      }
    });
    cx.timer.every(PR_REFRESH_MS, cx => {
      if (Date.now() - data().lastFull >= REFRESH_MS - 5000) this.refreshAll(cx);
      else if (window()?.visible !== false && hasOpenPrs(data().tasks)) cx.spawn(async cx => { await load("prs"); cx.notify(); });
    });
    // Render may not run on a bare focus change, so a cheap check catches the window coming back.
    cx.timer.every(3000, cx => this.noticeFocus(cx));
  }

  // every: also machines that had no flow when last asked, or keep tasks of their own.
  exchangeAll(cx, every = false) {
    if (!this.homeSet) return;
    this.exchangedAt = Date.now();
    for (const m of reachable()) {
      if (every || !["no-flow", "home"].includes(machineState(m)?.state)) cx.spawn(async cx => { await exchange(m); cx.notify(); });
    }
  }

  // A machine that has just connected gets its exchange at once.
  noticeMachines(cx) {
    if (!this.homeSet) return;
    const ready = reachable();
    for (const m of ready) if (!this.ready?.has(m)) cx.spawn(async cx => { await exchange(m); cx.notify(); });
    this.ready = new Set(ready);
  }

  refreshAll(cx) {
    this.exchangeAll(cx, true);
    cx.spawn(async cx => { await load(true); cx.notify(); });
  }

  noticeFocus(cx) {
    const active = window()?.active ?? true;
    if (active && !this.wasActive && Date.now() - data().lastFull >= FOCUS_GAP_MS) this.refreshAll(cx);
    this.wasActive = active;
  }

  toggle() {
    if (panelShowsTasks()) {
      run("layout.hide", { id: "panel" });
      return;
    }
    run("layout.select", { stack: "panel-body", child: "tasks" });
    run("layout.show", { id: "panel" });
  }

  // A space closed in Herdr leaves its task. Only one known to be this computer's (machine null): a remote one, or
  // one attached before machines were recorded, may only be disconnected, so it shows as closed instead.
  detachClosed(tasks, cx) {
    const live = new Set(spaces().map(sp => sp.id));
    if (!live.size || machines().find(m => m.name === null)?.layout !== "ready") return;
    // Space id to when its last detach ended; a failed one is retried after a minute.
    this.detaching ??= new Map();
    this.detached ??= new Set();
    // Done detaches by "task:space", skipped while a failed reload still lists them.
    const listed = new Set(tasks.flatMap(x => (x.spaces ?? []).map(sp => `${x.id}:${sp.id}`)));
    for (const key of this.detached) if (!listed.has(key)) this.detached.delete(key);
    // An archived task is kept as it was, closed spaces included.
    for (const x of tasks.filter(x => !x.archived)) {
      for (const sp of x.spaces ?? []) {
        if (sp.machine !== null || live.has(sp.id) || this.detached.has(`${x.id}:${sp.id}`)
          || Date.now() - (this.detaching.get(sp.id) ?? 0) < 60000) continue;
        this.detaching.set(sp.id, Date.now());
        cx.spawn(async cx => {
          const r = await flow(["detach", "--task", String(x.id), "--by", "panel", sp.id]);
          // Already gone means an earlier detach worked and only the reload after it failed.
          const gone = r.code === 0 || /is not attached to task/.test(r.stderr ?? "");
          if (!gone) warn(`Couldn't detach closed space ${sp.name}: ${(r.stderr || "flow failed").trim().split("\n")[0]}`);
          if (gone) this.detached.add(`${x.id}:${sp.id}`);
          await load(false);
          if (!gone) this.detaching.set(sp.id, Date.now());
          cx.notify();
        });
      }
    }
  }

  // Folded detail sections by title, the same for every task and kept across restarts.
  foldedSections() {
    try { return new Set(JSON.parse(localStorage.getItem("folded")) ?? []); } catch { return new Set(); }
  }

  toggleSection(title) {
    const all = this.foldedSections();
    all.has(title) ? all.delete(title) : all.add(title);
    try { localStorage.setItem("folded", JSON.stringify([...all])); } catch {}
  }

  renderButton(t, cx) {
    const { tasks } = data();
    if (!checking()) {
      this.noticeMachines(cx);
      this.claimSpaces(cx);
      this.detachClosed(tasks, cx);
    }
    const count = needCount(tasks);
    const on = panelShowsTasks();
    if (!checking()) {
      if (on && !this.wasShown) this.refreshAll(cx);
      this.noticeFocus(cx);
    }
    this.wasShown = on;
    return h_flex().id("tasks-button-row").size_full().items_end().pl(2)
      .child(h_flex().h(35).flex_none().items_center().child(h_flex().id("panel-tasks").h(28).px(9).gap(6).flex_none().items_center().rounded(7)
        .accessibility_label("Tasks").tooltip(count ? `Tasks: ${plural(count, "task")} need you` : "Tasks")
        .text_size(12.5).when(on, el => el.bg(t.selected)).text_color(on ? t.foreground : t.muted)
        .hover(s => s.bg(t.hover)).on_mouse_down("left", (_e, cx) => cx.stop_propagation())
        .on_click(() => this.toggle())
        .child(svg(ICON).size(14))
        .child("Tasks")
        .when(count > 0, el => el.child(div().h(16).min_w(16).px(5).rounded_full().bg(t.blocked)
          .flex().items_center().justify_center().text_size(10.5).font_semibold().text_color(t.solid_foreground)
          .child(String(count))))));
  }

  async act(args, cx, { clear, timeout } = {}) {
    this.message = null;
    const r = await flow(args, timeout);
    if (r.code !== 0) {
      this.message = (r.stderr || r.stdout || `flow exited ${r.code}`).trim().replace(/^flow: /, "").split("\n")[0];
    } else if (clear) {
      clear.set_value("");
    }
    await load(false);
    cx.notify();
    return r;
  }

  createTask(cx) {
    const title = this.newInput.value().trim();
    if (!title) return;
    cx.spawn(async cx => {
      // On a computer that works for another, flow waits for the id; less long than Herdr lets a command run.
      const r = await this.act(["new", "--wait=20", "--", title], cx, { clear: this.newInput });
      // Asked for but not answered yet: entering it again would make a second one.
      if (/still queued/.test(r.stderr ?? "")) this.newInput.set_value("");
      if (r.code === 0) {
        this.show(Number(r.stdout.trim()));
        this.creating = false;
        cx.notify();
      }
    });
  }

  link(cx) {
    const ref = this.linkInput.value().trim();
    if (!ref || this.open == null) return;
    cx.spawn(cx => this.act(["link", "--task", String(this.open), "--by", "panel", "--", ref], cx, { clear: this.linkInput }));
  }

  startEdit(field, value) {
    this.editing = field;
    this.editInput.set_value(value ?? "");
    this.editInput.focus();
  }

  saveEdit(cx) {
    const field = this.editing;
    if (!field || this.open == null) return;
    const value = this.editInput.value().trim();
    this.editing = null;
    if (field === "title" && !value) return;
    // One argument, so a value starting with "-" isn't read as an option.
    cx.spawn(cx => this.act(["edit", String(this.open), `--${field}=${value}`], cx));
  }

  spaceRows(x, t, id) {
    const open = new Map(spaces().map(sp => [sp.id, sp]));
    const live = agents();
    const detach = sp => this.iconButton(`detach-${sp.id}`, svg("mods/workspace-chrome/x.svg").size(12), "Detach",
      cx => cx.spawn(async cx => { await this.act(["detach", "--task", id, "--by", "panel", sp.id], cx); }), t);
    return (x.spaces ?? []).flatMap(saved => {
      const sp = open.get(saved.id);
      const row = h_flex().id(`space-${saved.id}`).gap(6).items_center().px(6).py(4).rounded(7)
        .tooltip(sp ? `${sp.folder || "~"}\n${sourceText(saved.added)}` : `Closed. ${sourceText(saved.added)}`)
        .when(Boolean(sp), el => el.cursor_pointer().hover(s => s.bg(t.hover))
          .on_click(() => { if (!sp.active) run("space.select", { id: saved.id }); }))
        .child(mark(t, sp?.status))
        .child(div().min_w(0).truncate().font_medium().text_color(sp ? t.foreground : t.dim).child(sp?.name ?? saved.name))
        .child(div().flex_1().min_w(0).truncate().text_size(11.5).text_color(t.dim).child(sp?.branch ?? ""))
        .when(!sp, el => el.child(div().flex_none().px(6).rounded_full().border_1().border_color(t.muted)
          .text_color(t.muted).text_size(10.5).child("closed")))
        .child(detach(saved));
      const agentRows = sp ? live.filter(a => a.space === saved.id).map(a => h_flex().id(`agent-${a.address}`).gap(6)
        .items_center().pl(26).pr(6).py(2).rounded(7).cursor_pointer().hover(s => s.bg(t.hover))
        .tooltip(`${a.program.name} in tab ${a.tab_name}`)
        .on_click(() => run("agent.focus", { terminal: a.address }))
        .child(mark(t, a.status))
        .child(div().flex_1().min_w(0).truncate().text_size(11.5).text_color(a.status === "idle" ? t.muted : t.foreground)
          .child(a.pane_name || a.title || a.program.name))
        .child(div().flex_none().text_size(11).text_color(t.dim).child(/^\d+$/.test(a.tab_name) ? `tab ${a.tab_name}` : a.tab_name))) : [];
      return [row, ...agentRows];
    });
  }

  // Start Claude Code on a PR's review comments, in a folder of the task's spaces that has the PR's repository checked out.
  // One review agent per PR: while one runs, its tab is shown again instead. This computer's spaces first, then those on
  // machines that have flow, which come with the flow-review skill.
  async fixReview(x, review, cx) {
    if (fixing.has(review.pr)) return;
    fixing.add(review.pr);
    try {
      const ids = new Set((x.spaces ?? []).map(sp => sp.id));
      const attached = spaces().filter(sp => ids.has(sp.id));
      const name = `review ${review.repo}#${review.number}`;
      const tabNamed = attached.flatMap(sp => sp.tabs.filter(tab => tab.name === name).map(tab => ({ sp, tab })));
      // The tab's shell outlives the agent, so a tab counts while a program other than the shell runs in it (Claude
      // Code, even at a prompt), or for a minute after Fix opened it.
      const live = agents().filter(a => ids.has(a.space));
      // A mod pane (a browser tab, say) has no terminal and no program.
      const running = new Set(panes().filter(p => p.terminal && !p.program?.shell).map(p => p.tab));
      const starting = Date.now() - (fixStarted.get(review.pr) ?? 0) < 60000;
      const busy = tabNamed.find(({ tab }) => starting || tab.status != null || running.has(tab.id))
        ?? live.filter(a => a.tab_name === name).map(a => ({ sp: { id: a.space }, tab: { id: a.tab } }))[0];
      if (busy) {
        this.fixNote = null;
        run("space.select", { id: busy.sp.id });
        run("tab.select", { id: busy.tab.id });
        return;
      }
      // A fork PR's branch lives in the head repository, so a checkout of either one will do.
      const want = new Set([review.repo, review.head_repo].filter(Boolean).map(r => r.toLowerCase()));
      const usable = sp => !sp.machine || machineState(sp.machine)?.state === "ok";
      for (const sp of [...attached.filter(sp => !sp.machine), ...attached.filter(sp => sp.machine && usable(sp))]) {
        const tabs = new Set(sp.tabs.map(tab => tab.id));
        const own = panes().filter(p => tabs.has(p.tab) && p.cwd);
        const ordered = [...own.filter(p => p.focused), ...own.filter(p => !p.focused && p.branch), ...own.filter(p => !p.focused && !p.branch)];
        const folders = [...new Set([...ordered.map(p => p.cwd), sp.folder || null].filter(Boolean))];
        for (const folder of folders) {
          if (!(await repos(folder, sp.machine)).some(r => want.has(r))) continue;
          this.fixNote = null;
          // A tab left from an agent that has exited keeps its output, under a name that no longer matches.
          for (const { tab } of tabNamed) run("tab.rename", { id: tab.id, name: `${name} (ended)` });
          run("tab.new", { space: sp.id, folder, name, argv: ["claude"], task: `/flow-review ${review.pr}` });
          fixStarted.set(review.pr, Date.now());
          return;
        }
      }
      const without = [...new Set(attached.filter(sp => !usable(sp)).map(sp => sp.machine))];
      const note = without.length ? ` (not looked at: ${without.join(", ")}, where flow can't be reached)` : "";
      this.fixNote = { pr: review.pr, text: `No attached space has ${review.repo} checked out${note}` };
      cx.notify();
    } finally {
      fixing.delete(review.pr);
    }
  }

  newSpace(x) {
    const all = spaces();
    const ids = new Set((x.spaces ?? []).map(sp => sp.id));
    const first = all.find(sp => ids.has(sp.id));
    const folder = startFolder(first);
    const machine = first?.machine ?? null;
    const now = Date.now();
    const live = (shared("flow.spaceRequests") ?? []).filter(r => now - r.at < 15000);
    // The Tasks button attaches it, and flow-tabs keeps the Tasks panel open in it.
    setShared("flow.spaceRequests", [...live, { task: x.id, folder, machine, before: all.map(sp => sp.id), at: now }]);
    run("space.new", { ...(folder ? { folder } : {}), machine: machine ?? "" });
  }

  // space.new returns no id: each request, oldest first, takes the first new space opened in its folder and machine.
  claimSpaces(cx) {
    const requests = shared("flow.spaceRequests") ?? [];
    if (!requests.length) return;
    const now = Date.now();
    const all = spaces();
    const taken = new Set();
    const left = [];
    for (const r of requests) {
      if (now - r.at >= 15000) {
        if (!r.claimed) warn("A new space for a task didn't show up within 15 seconds, so it wasn't attached; attach it from the task");
        continue;
      }
      // A claimed request stays until it expires, so flow-tabs still knows its space when the window switches.
      if (r.claimed) { left.push(r); taken.add(r.claimed); continue; }
      const before = new Set(r.before);
      const made = all.find(sp => !before.has(sp.id) && !taken.has(sp.id)
        && (sp.machine ?? null) === (r.machine ?? null) && sameFolder(sp, r));
      if (!made) { left.push(r); continue; }
      taken.add(made.id);
      left.push({ ...r, claimed: made.id });
      cx.spawn(async cx => {
        const done = await flow(["attach", "--task", String(r.task), "--by", "panel", made.id]);
        if (done.code !== 0) warn(`Couldn't attach the new space: ${(done.stderr || "flow failed").trim().split("\n")[0]}`);
        await load(false);
        cx.notify();
      });
    }
    if (JSON.stringify(left) !== JSON.stringify(requests)) setShared("flow.spaceRequests", left);
  }

  picker(x, t, id) {
    const mine = new Set((x.spaces ?? []).map(sp => sp.id));
    const owner = new Map(data().tasks.filter(o => o.id !== x.id && !o.archived)
      .flatMap(o => (o.spaces ?? []).map(sp => [sp.id, o])));
    const choices = spaces().filter(sp => !mine.has(sp.id));
    const toggle = h_flex().id("attach-space").h(26).px(8).gap(6).items_center().rounded(7).cursor_pointer()
      .text_size(11.5).text_color(this.picking ? t.foreground : t.muted).when(this.picking, el => el.bg(t.selected))
      .hover(s => s.bg(t.hover).text_color(t.foreground))
      .on_click((_e, cx) => { this.picking = !this.picking; cx.notify(); })
      .child(svg("mods/workspace-chrome/plus.svg").size(12)).child("Attach space");
    const fresh = h_flex().id("new-space").h(26).px(8).gap(6).items_center().rounded(7).cursor_pointer()
      .text_size(11.5).text_color(t.muted).hover(s => s.bg(t.hover).text_color(t.foreground))
      .tooltip("Open a new space beside this task's first space and attach it")
      .on_click(() => this.newSpace(x))
      .child(svg("mods/workspace-chrome/folder-plus.svg").size(12)).child("New space");
    if (x.archived) return div();
    return v_flex().gap(2).child(h_flex().gap(2).child(toggle).child(fresh))
      .when(this.picking, el => el.child(v_flex().p(4).gap(1).rounded(8).border_1().border_color(t.input)
        .children(choices.map(sp => {
          const other = owner.get(sp.id);
          return h_flex().id(`pick-${sp.id}`).gap(6).items_center().px(6).py(4).rounded(6).cursor_pointer()
            .hover(s => s.bg(t.hover))
            .on_click((_e, cx) => cx.spawn(async cx => {
              this.picking = false;
              await this.act(["attach", "--task", id, "--by", "panel", sp.id], cx);
            }))
            .child(mark(t, sp.status))
            .child(div().min_w(0).truncate().child(sp.name))
            .child(div().flex_1().min_w(0).truncate().text_size(11).text_color(t.dim).child(sp.branch ?? ""))
            .when(Boolean(other), el => el.child(div().flex_none().text_size(11).text_color(t.muted)
              .child(`moves from #${other.id}`)));
        }))
        .when(!choices.length, el => el.child(div().p(4).text_size(11.5).text_color(t.dim)
          .child("Every open space is already attached.")))));
  }

  openLink(target, cx) {
    // A file on another machine can't be opened from here.
    const there = /^([^/]+):(\/(?!\/).*)$/.exec(target);
    if (there) {
      this.message = `${there[2]} is a file on ${there[1]}; open it there`;
      cx.notify();
      return;
    }
    exec("open", [target]).catch(() => {});
  }

  render(cx) {
    const t = theme();
    if (this.view === "button") return this.renderButton(t, cx);
    const { tasks } = data();
    // A sidebar group header asks for a task through shared("flow.open"); a request older than a few seconds is stale.
    const ask = shared("flow.open");
    if (ask && ask.at !== this.asked && Date.now() - ask.at < 5000) {
      this.asked = ask.at;
      this.show(ask.id);
      this.message = this.editing = null;
      this.picking = false;
    }
    const task = this.open != null ? tasks.find(x => x.id === this.open) : null;
    if (this.open != null && !task && tasks.length) this.show(null);
    return v_flex().id("flow-tasks").size_full().min_h(0).overflow_hidden().text_color(t.foreground).text_size(12.5)
      .child(task ? this.renderDetail(task, t) : this.renderList(tasks, t));
  }

  header(t, title, extra) {
    return h_flex().h(32).flex_none().px(14).gap(8).items_center().text_size(12.5)
      .child(title)
      .child(div().flex_1())
      .children(extra);
  }

  iconButton(id, icon, label, action, t, on = false) {
    return h_flex().id(id).size(24).flex_none().items_center().justify_center().rounded(6).cursor_pointer()
      .accessibility_label(label).tooltip(label).text_color(on ? t.foreground : t.muted)
      .when(on, el => el.bg(t.selected)).hover(s => s.bg(t.hover).text_color(t.foreground))
      .on_click((_e, cx) => { cx.stop_propagation(); action(cx); }).child(icon);
  }

  field(state, t) {
    const focused = this.focusedInput === state;
    return Input.new(state).h(30).px(9).rounded(7).border_1().border_color(focused ? t.accent : t.input)
      .bg(t.background).text_size(12.5).text_color(t.foreground);
  }

  renderList(tasks, t) {
    const { errors: flowErrors = [], prErrors = [], warnings = [], failed, busy } = data();
    const states = reachable().map(m => [m, machineState(m)]).filter(([, s]) => s);
    const errors = [...new Set([...flowErrors, ...prErrors, ...warnings, ...states.filter(([, s]) => s.state === "error").map(([, s]) => s.error)])];
    const notes = states.flatMap(([m, s]) => s.state === "home" ? [`${m} keeps its own tasks, so its agents can't change these.`]
      : s.own?.length ? [`${m} has ${plural(s.own.length, "task")} of its own (${s.own.map(n => `#${n}`).join(", ")}). To copy one here: flow import ${m} ${s.own[0]}`] : []);
    const shown = tasks.filter(x => this.showArchived || !x.archived);
    const refreshed = lastRefresh(tasks.filter(x => !x.archived));
    const problem = failed ?? (errors.length ? errors.join("\n") : null);
    const toggleArchived = cx => {
      this.showArchived = !this.showArchived;
      try { localStorage.setItem("archived", this.showArchived ? "1" : "0"); } catch {}
      cx.notify();
    };
    if (data().role === "remote")
      notes.unshift("This computer works on tasks kept on another one: this is a copy, and changes wait for it. To keep tasks here instead: flow role home, then restart Herdr");
    return v_flex().flex_1().min_h(0)
      .child(this.header(t, div().font_medium().child("Tasks"), [
        this.iconButton("tasks-archived", svg("mods/workspace-chrome/archive.svg").size(14),
          this.showArchived ? "Hide archived tasks" : "Show archived tasks", toggleArchived, t, this.showArchived),
        this.iconButton("tasks-refresh",
          busy ? svg("mods/workspace-chrome/spinner.svg").size(14).spin(900) : div().text_size(14).child("↻"),
          "Refresh from Jira and GitHub", cx => cx.spawn(async cx => { await load(true); cx.notify(); }), t),
        this.iconButton("tasks-new", svg("mods/workspace-chrome/plus.svg").size(14), "New task", cx => {
          this.creating = !this.creating;
          if (this.creating) this.newInput.focus();
          cx.notify();
        }, t, this.creating),
      ]))
      .child(h_flex().px(14).pb(6).gap(8).flex_none().text_size(11).text_color(t.dim)
        .child(div().flex_none().child(busy ? "refreshing…" : ago(refreshed)))
        .when(Boolean(problem), el => el.child(div().id("tasks-problem").flex_1().min_w(0).truncate().text_right()
          .text_color(t.blocked).tooltip(problem ?? "").child(problem ?? ""))))
      .when(this.creating, el => el.child(v_flex().px(10).pb(8).gap(4).flex_none()
        .child(this.field(this.newInput, t))
        .child(div().px(2).text_size(11).text_color(t.dim).child("Enter creates the task at Plan."))))
      .when(Boolean(this.message) && !this.open, el => el.child(div().px(14).pb(6).text_size(11.5).text_color(t.blocked).child(this.message)))
      .child(v_flex().id("tasks-list").flex_1().min_h(0).overflow_y_scrollbar().px(6).pb(10).gap(2)
        .children(shown.map(x => this.row(x, t)))
        .when(!shown.length, el => el.child(div().p(8).text_size(12).text_color(t.dim)
          .child(tasks.length ? "No open tasks. Archived ones are hidden." : "No tasks yet. + starts one.")))
        .children(notes.map(n => div().px(8).pt(8).text_size(11).text_color(t.dim).child(n))));
  }

  row(x, t) {
    const chip = !x.archived && stageColor(t, x.stage);
    const parts = [];
    if (x.tickets.length) parts.push(plural(x.tickets.length, "ticket"));
    if (x.prs.length) parts.push(plural(x.prs.length, "PR"));
    if (x.docs.length) parts.push(plural(x.docs.length, "doc"));
    if (x.spaces?.length) parts.push(plural(x.spaces.length, "space"));
    return v_flex().id(`task-${x.id}`).px(8).py(6).gap(2).rounded(7).cursor_pointer().hover(s => s.bg(t.hover))
      .when(x.archived, el => el.opacity(0.55))
      .on_click((_e, cx) => { this.show(x.id); this.message = null; this.editing = null; this.picking = false; cx.notify(); })
      .child(h_flex().gap(6).items_center()
        .child(swatch(t, x))
        .child(div().flex_none().text_color(t.dim).child(`#${x.id}`))
        .child(div().flex_1().min_w(0).truncate().font_medium().child(x.title))
        .when(x.needs.length > 0, el => el.child(h_flex().id(`task-needs-${x.id}`).h(18).px(5).gap(4).flex_none().items_center()
          .rounded(5).bg(t.blocked + "26").text_color(t.blocked).text_size(10.5).font_semibold()
          .accessibility_label(`Needs you: ${plural(x.needs.length, "item")}`).tooltip(x.needs.join("\n"))
          .child("!").when(x.needs.length > 1, m => m.child(String(x.needs.length)))))
        .child(div().flex_none().px(6).rounded(5).text_size(10.5)
          .when(Boolean(chip), el => el.bg(chip + "26").text_color(chip).font_semibold())
          .when(!chip, el => el.bg(t.raised).text_color(t.muted))
          .child(x.archived ? "archived" : x.stage)))
      .child(div().text_size(11.5).text_color(t.dim).truncate().child(parts.join(" · ") || "no links yet"))
      .when(x.needs.length > 0, el => el.child(div().text_size(11.5).text_color(t.blocked).truncate()
        .child(x.needs[0] + (x.needs.length > 1 ? ` · +${x.needs.length - 1} more` : ""))));
  }

  renderDetail(x, t) {
    const id = String(x.id);
    const back = h_flex().id("task-back").gap(6).items_center().cursor_pointer().text_color(t.muted)
      .hover(s => s.text_color(t.foreground))
      .on_click((_e, cx) => { this.show(null); this.editing = null; this.message = null; this.picking = false; cx.notify(); })
      .child("←").child(div().font_medium().text_color(t.foreground).child("Tasks"));
    const editable = (field, value, placeholder, style) => this.editing === field
      ? this.field(this.editInput, t)
      : style(div().id(`task-${field}`).cursor_pointer().rounded(5).hover(s => s.bg(t.hover))
        .tooltip("Click to edit").on_click((_e, cx) => { this.startEdit(field, value); cx.notify(); })
        .child(value || placeholder));
    const stage = (s, i) => {
      const at = STAGES.indexOf(x.stage);
      const on = s === x.stage;
      return div().id(`stage-${s}`).px(7).h(24).flex().items_center().rounded(6).cursor_pointer().text_size(11.5)
        .when(on, el => {
          const c = stageColor(t, s);
          return (c ? el.bg(c + "26").text_color(c) : el.bg(t.solid).text_color(t.solid_foreground)).font_semibold();
        })
        .when(!on, el => el.text_color(i < at ? t.foreground : t.muted).hover(s2 => s2.bg(t.hover)))
        .on_click((_e, cx) => { if (!on) cx.spawn(async cx => { await this.act(["edit", id, "--stage", s], cx); }); })
        .child(s[0].toUpperCase() + s.slice(1));
    };
    // count: items, when rows aren't one per item (a space's agents get rows of their own).
    const section = (title, rows, empty, { fold = false, after = null, count = rows.length } = {}) => {
      const shut = fold && this.foldedSections().has(title);
      const label = `${title.toUpperCase()}${shut && count ? ` (${count})` : ""}`;
      const head = fold
        ? h_flex().id(`fold-${title}`).pt(10).pb(2).gap(4).items_center().cursor_pointer().text_size(11).font_semibold()
          .text_color(t.muted).hover(s => s.text_color(t.foreground)).tooltip(shut ? "Unfold" : "Fold")
          .on_click((_e, cx) => { this.toggleSection(title); cx.notify(); })
          .child(svg(`mods/workspace-chrome/chevron-${shut ? "right" : "down"}.svg`).size(12).flex_none().text_color(t.dim))
          .child(label)
        : div().pt(10).pb(2).text_size(11).font_semibold().text_color(t.muted).child(label);
      return v_flex().gap(2).child(head)
        .when(!shut, el => el.children(rows)
          .when(!rows.length, el => el.child(div().text_size(11.5).text_color(t.dim).child(empty)))
          .when(Boolean(after), el => el.child(after)));
    };
    const unlink = (key, ref) => this.iconButton(`unlink-${key}`, svg("mods/workspace-chrome/x.svg").size(12), "Unlink",
      cx => cx.spawn(async cx => { await this.act(["unlink", "--task", id, "--", ref], cx); }), t);
    const item = (key, target, source, lines) => h_flex().id(`item-${key}`).gap(6).items_start().px(6).py(4).rounded(7)
      .cursor_pointer().hover(s => s.bg(t.hover)).tooltip(`${target}\n${sourceText(source)}`)
      .on_click((_e, cx) => this.openLink(target, cx))
      .child(v_flex().flex_1().min_w(0).gap(1).children(lines))
      .child(unlink(key, key));
    const mono = settings().font_family;
    const pill = (text, color) => div().flex_none().px(6).rounded_full().border_1().border_color(color).text_color(color)
      .text_size(10.5).child(text);
    // A ticket dropped (not planned, duplicate, won't do) reads like a closed PR, not like finished work.
    const category = (c, dropped) => dropped ? t.muted : c === "done" ? doneColor(t) : c === "indeterminate" ? t.working : t.muted;
    const stale = i => i.error ? [div().text_size(11).text_color(t.blocked).truncate().child(`stale: ${i.error}`)] : [];

    const tickets = x.tickets.map(k => {
      const live = k.live;
      return item(k.key, live?.url || k.url || k.key, k.added, [
        h_flex().gap(6).items_center()
          .child(div().min_w(0).truncate().font_family(mono).text_color(t.accent).child(k.key))
          .when(Boolean(live?.status), el => el.child(pill(live.status, category(live.category, live.dropped))))
          .child(div().flex_1().min_w(0).truncate().text_color(t.dim).text_right().child(live?.assignee || "")),
        div().truncate().child(live?.summary || "not refreshed yet"),
        ...stale(k),
      ]);
    });
    const prs = x.prs.map(p => {
      const live = p.live;
      const state = live ? (live.draft && live.state === "OPEN" ? "draft" : live.state.toLowerCase()) : null;
      const color = state === "merged" ? t.done : state === "closed" ? t.muted : state === "draft" ? t.dim : t.working;
      const review = live?.state === "OPEN"
        ? `${(live.review || "no review decision").replace(/_/g, " ").toLowerCase()} · CI ${live.ci}` : "";
      return item(prLabel(p), p.url, p.added, [
        h_flex().gap(6).items_center()
          .child(div().flex_1().min_w(0).truncate().font_family(mono).text_color(t.accent).child(prLabel(p)))
          .when(p.unanswered > 0, el => el.child(pill(`${p.unanswered} unanswered`, t.blocked)))
          .when(Boolean(state), el => el.child(pill(state, color))),
        div().truncate().child(live ? `${live.title}` : "not refreshed yet"),
        ...(live ? [div().text_size(11).text_color(t.dim).truncate().child([`by ${live.author}`, review].filter(Boolean).join(" · "))] : []),
        ...stale(p),
      ]);
    });
    const short = ref => ref.startsWith(home() + "/") ? "~" + ref.slice(home().length) : ref;
    const docs = x.docs.map(d => item(docName(d), docName(d), d.added, [div().truncate().text_color(t.accent).child(short(docName(d)))]));

    const spaceRows = this.spaceRows(x, t, id);

    return v_flex().flex_1().min_h(0)
      .child(this.header(t, back, [div().text_size(11).text_color(t.dim).child(`#${x.id} · ${ago(x.refreshed)}`)]))
      .child(v_flex().id("task-detail").flex_1().min_h(0).overflow_y_scrollbar().px(12).pb(14).gap(6)
        .child(h_flex().gap(8).items_center()
          .child(swatch(t, x, 14).id("task-color").cursor_pointer().tooltip("Task color: click for the next one")
            .on_click((_e, cx) => {
              const next = COLORS[(COLORS.indexOf(x.color) + 1) % COLORS.length];
              cx.spawn(async cx => { await this.act(["edit", id, "--color", next], cx); });
            }))
          .child(div().flex_1().min_w(0).child(editable("title", x.title, "Untitled", el => el.px(2).text_size(15).font_semibold()))))
        .child(editable("notes", x.notes, "Add notes", el => el.px(2).text_size(12).text_color(x.notes ? t.muted : t.dim)))
        .child(h_flex().gap(6).items_center().text_size(11.5)
          .child(div().px(2).flex_none().text_color(t.dim).child("Sidebar name"))
          .child(div().flex_1().min_w(0).child(editable("short", x.short, "", el => el.px(4).text_color(t.muted)))))
        .child(h_flex().flex_wrap().gap(2).pt(4).children(STAGES.map(stage)))
        .when(x.needs.length > 0, el => el.child(v_flex().mt(6).p(8).gap(3).rounded(8).border_1().border_color(t.blocked)
          .children(x.needs.map((n, i) => {
            const review = (x.reviews ?? []).find(r => r.need === n);
            const note = review && this.fixNote?.pr === review.pr ? this.fixNote.text : null;
            const shared = (x.checkouts ?? []).find(c => c.need === n);
            return v_flex().gap(2).child(h_flex().gap(6).items_start()
              .child(div().flex_none().font_semibold().text_color(t.blocked).child("!"))
              .child(div().flex_1().min_w(0).child(n))
              .when(Boolean(review) && !x.archived, el => el.child(h_flex().id(`fix-review-${i}`).flex_none().h(20).px(7).rounded(6)
                .items_center().border_1().border_color(t.blocked).text_size(11).text_color(t.blocked).cursor_pointer()
                .hover(s => s.bg(t.hover)).tooltip("Start Claude Code on these comments in this task's space; it asks before pushing or replying")
                .on_click((_e, cx) => { cx.stop_propagation(); cx.spawn(async cx => this.fixReview(x, review, cx)); }).child("Fix"))))
              .when(Boolean(shared) && !x.archived, el => el.child(h_flex().id(`new-checkout-${i}`).flex_none().h(20).px(7).rounded(6)
                .items_center().border_1().border_color(t.blocked).text_size(11).text_color(t.blocked).cursor_pointer()
                .hover(s => s.bg(t.hover)).tooltip("Make a checkout of this repository for this task beside the shared one, and open a space there")
                .on_click((_e, cx) => {
                  cx.stop_propagation();
                  if (this.checkingOut) return;
                  this.checkingOut = true;
                  cx.spawn(async cx => {
                    try { await this.act(["checkout", "--task", String(x.id), "--by", "panel", shared.folder], cx, { timeout: 180000 }); }
                    finally { this.checkingOut = false; }
                  });
                }).child("New checkout")))
              .when(Boolean(note), el => el.child(div().pl(14).text_size(11).text_color(t.dim).child(note)));
          }))))
        .child(section("Spaces", spaceRows, "None yet. Attach the spaces this task is built in.",
          { fold: true, after: this.picker(x, t, id), count: (x.spaces ?? []).length }))
        .child(section("Tickets", tickets, "None yet.", { fold: true }))
        .child(section("Pull requests", prs, "None yet.", { fold: true }))
        .child(section("Docs", docs, "None yet.", { fold: true }))
        .child(v_flex().pt(10).gap(4)
          .child(this.field(this.linkInput, t))
          .child(div().px(2).text_size(11).text_color(t.dim).child("Enter links it to this task.")))
        .when(Boolean(this.message), el => el.child(div().px(2).text_size(11.5).text_color(t.blocked).child(this.message)))
        .child(h_flex().pt(14).gap(8)
          .child(h_flex().id("task-archive").h(28).px(10).items_center().rounded(7).border_1().border_color(t.input)
            .cursor_pointer().text_color(t.muted).hover(s => s.bg(t.hover).text_color(t.foreground))
            .on_click((_e, cx) => cx.spawn(async cx => {
              await this.act([x.archived ? "unarchive" : "archive", id], cx);
              if (!x.archived) { this.show(null); cx.notify(); }
            }))
            .child(x.archived ? "Unarchive" : "Archive"))));
  }
}
