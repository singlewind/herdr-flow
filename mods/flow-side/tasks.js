// flow: groups the sidebar's spaces and agents by Flow task. Reads only shared("flow.tasks"), which flow-tasks publishes.
import { svg, div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { agents, exec, panes, run, setShared, shared, spaces } from "herdr";

const read = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
};
const write = (key, value) => {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch {}
};

/** Space id to its open task ({ id, short }); archived tasks form no group. */
export function tasksBySpace() {
  const out = new Map();
  for (const t of shared("flow.tasks")?.tasks ?? []) {
    if (t.archived) continue;
    for (const sp of t.spaces ?? []) out.set(sp.id, { id: t.id, short: t.short || t.title, color: t.color });
  }
  return out;
}

/** "Group by task" for one panel ("spaces" or "agents"); on by default. */
export const grouping = part => read(`tasks.group.${part}`, true);
export const setGrouping = (part, on) => write(`tasks.group.${part}`, on);

const folds = () => new Set(read("tasks.folded", []));
export const folded = (part, id) => folds().has(`${part}:${id}`);
function toggleFold(part, id) {
  const all = folds();
  const key = `${part}:${id}`;
  all.has(key) ? all.delete(key) : all.add(key);
  write("tasks.folded", [...all]);
}

/** Show the Tasks panel with the task open. */
export function openTask(id) {
  setShared("flow.open", { id, at: Date.now() });
  run("layout.select", { stack: "panel-body", child: "tasks" });
  run("layout.show", { id: "panel" });
}

/**
 * Place items under their task's group, each group where its first member is.
 * Returns [{ item } | { task, items }] in order.
 */
export function byTask(items, spaceOf) {
  const tasks = tasksBySpace();
  const out = [];
  const groups = new Map();
  for (const item of items) {
    const task = tasks.get(spaceOf(item));
    if (!task) { out.push({ item }); continue; }
    if (!groups.has(task.id)) {
      const group = { task, items: [] };
      groups.set(task.id, group);
      out.push(group);
    }
    groups.get(task.id).items.push(item);
  }
  return out;
}

// Where the space's work happens: a pane's live folder, preferring a git checkout; else the space's own folder.
function startFolder(sp) {
  const tabs = new Set((sp?.tabs ?? []).map(tab => tab.id));
  const own = panes().filter(p => tabs.has(p.tab) && p.cwd);
  const pick = own.find(p => p.focused && p.branch) ?? own.find(p => p.branch) ?? own[0];
  return pick?.cwd || sp?.folder || null;
}

/**
 * Open a new space beside the task's first open space. The request goes in shared("flow.spaceRequests"):
 * the Tasks button attaches the new space matching its folder and machine, and flow-tabs keeps the panel open in it.
 */
export function newSpaceFor(taskId, machine = null) {
  const all = spaces();
  const ids = new Set((shared("flow.tasks")?.tasks ?? []).find(t => t.id === taskId)?.spaces?.map(sp => sp.id) ?? []);
  const first = all.find(sp => ids.has(sp.id) && (sp.machine ?? null) === machine);
  const folder = startFolder(first);
  const now = Date.now();
  const live = (shared("flow.spaceRequests") ?? []).filter(r => now - r.at < 15000);
  setShared("flow.spaceRequests", [...live, { task: taskId, folder, machine, before: all.map(sp => sp.id), at: now }]);
  run("space.new", { ...(folder ? { folder } : {}), machine: machine ?? "" });
}

/** A group header styled like a space row: a lettered color mark and the name; count and › when folded; state at the end.
 *  The row folds the group, the name opens the task, + (Spaces only) opens a new space on it. */
export function header(t, part, task, count, mark, machine = null) {
  const key = `${part}-${task.id}${machine ? `-${machine}` : ""}`;
  const open = !folded(part, task.id);
  const letter = ([...(task.short || "?")][0] ?? "?").toUpperCase();
  return h_flex().id(`task-group-${key}`).h(30).px(8).gap(9).flex_none().items_center()
    .rounded(7).text_size(13).cursor_pointer().hover(s => s.bg(t.hover))
    .on_click((_e, cx) => { toggleFold(part, task.id); cx.notify(); })
    .child(h_flex().size(18).flex_none().rounded(5).bg(t[task.color] ?? t.ansi6).items_center().justify_center()
      .text_size(10.5).font_bold().text_color("#ffffff").child(letter))
    .child(div().id(`task-group-name-${key}`).min_w(0).truncate().text_color(t.foreground)
      .tooltip(`Task #${task.id}: open in Tasks`).on_click((_e, cx) => { cx.stop_propagation(); openTask(task.id); })
      .child(task.short))
    .child(div().flex_1())
    .when(part === "spaces", el => el.child(div().id(`task-group-new-${key}`).flex_none().px(4).rounded(4)
      .text_color(t.dim).tooltip(`New space on ${task.short}`).hover(s => s.bg(t.hover).text_color(t.foreground))
      .on_click((_e, cx) => { cx.stop_propagation(); newSpaceFor(task.id, machine); }).child("+")))
    .when(!open, el => el.child(div().flex_none().text_color(t.dim).child(String(count))))
    .child(svg(`mods/workspace-chrome/chevron-${open ? "down" : "right"}.svg`).size(12).flex_none().text_color(t.dim))
    .child(h_flex().w(14).flex_none().justify_center().when(Boolean(mark), el => el.child(mark)));
}

/** A state mark like the Agents list's: ! needs you, spinner working, dot done, ring idle. */
export function stateMark(t, status) {
  const slot = h_flex().w(14).flex_none().items_center().justify_center();
  if (status === "blocked") return h_flex().h(18).px(4).flex_none().items_center().rounded(5)
    .bg(t.blocked + "26").text_color(t.blocked).text_size(10.5).font_semibold().child("!");
  if (status === "working") return slot.child(svg("mods/workspace-chrome/spinner.svg").size(12).text_color(t.working).spin(900));
  if (status === "done") return slot.child(div().size(7).rounded_full().bg(t.done));
  return slot.child(div().size(7).rounded_full().border(1.5).border_color(t.idle ?? t.dim));
}

/** An open group's rows, each behind its piece of a bar in the task's color, so the list still scrolls to one row. */
export function members(t, task, rows) {
  return rows.map(row => v_flex().flex_none().ml(16).pl(4).border_l(2).border_color(t[task.color] ?? t.ansi6).child(row));
}

/** The panel header's fold-all button: folds every task group in the list, or unfolds them once all are folded. */
export function foldAll(t, part, button) {
  // Only tasks with a group in this list: an open space (Spaces) or an unpinned agent (Agents) on one of theirs.
  const byspace = tasksBySpace();
  const where = part === "spaces" ? spaces().map(sp => sp.id) : agents().filter(a => !a.pinned).map(a => a.space);
  const ids = [...new Set(where.map(id => byspace.get(id)?.id).filter(id => id !== undefined))];
  if (!grouping(part) || !ids.length) return null;
  const anyOpen = ids.some(id => !folded(part, id));
  return button(t, `flow-fold-${part}`, anyOpen ? "chevron-right" : "chevron-down",
    anyOpen ? "Fold all tasks" : "Unfold all tasks", (_e, cx) => {
      const all = folds();
      for (const id of ids) anyOpen ? all.add(`${part}:${id}`) : all.delete(`${part}:${id}`);
      write("tasks.folded", [...all]);
      cx.notify();
    });
}

/** The panel header's "Group by task" toggle. */
export function groupToggle(t, part, button) {
  const on = grouping(part);
  return button(t, `flow-group-${part}`, "circle-check", on ? "Group by task: on" : "Group by task: off", (_e, cx) => {
    setGrouping(part, !on);
    cx.notify();
  }).when(on, el => el.text_color(t.foreground).bg(t.selected));
}

/**
 * What a jj checkout is on, for its detached git HEAD: a bookmark on @ or @-, else the change id
 * of @ (of @- while @ is still empty). Null when the folder isn't a jj repo.
 * --ignore-working-copy: the sidebar must never snapshot files or take jj's lock.
 */
export async function jjLabel(cwd, on) {
  try {
    const r = await exec("jj", ["log", "--no-graph", "--ignore-working-copy", "--color", "never", "-r", "@ | @-", "-T",
      'change_id.short(8) ++ "\\t" ++ empty ++ "\\t" ++ local_bookmarks.map(|b| b.name()).join(",") ++ "\\n"'], { cwd, on });
    if (r.code !== 0) return null;
    const [cur, parent] = r.stdout.trim().split("\n").filter(Boolean).map(line => {
      const [id, empty, marks] = line.split("\t");
      return { id, empty: empty === "true", marks: marks ? marks.split(",") : [] };
    });
    if (!cur) return null;
    const marks = cur.marks.length ? cur.marks : parent?.marks ?? [];
    if (marks.length) return marks.join(", ");
    return (cur.empty && parent ? parent : cur).id;
  } catch {
    return null;
  }
}
