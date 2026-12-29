// Task data from bin/flow, shared by every copy of this mod.
import { exec, home, setShared, shared } from "herdr";

export const KEY = "flow.tasks";
export const STAGES = ["plan", "build", "deploy", "done"];

/** Where flow keeps tasks, as its last status said ($FLOW_HOME included). */
export function tasksDir() {
  return data().tasksDir ?? `${home()}/.config/herdr-flow/tasks`;
}

export function data() {
  return shared(KEY) ?? { tasks: [], errors: [], prErrors: [], failed: null, busy: false, lastFull: 0 };
}

function publish(patch) {
  setShared(KEY, { ...data(), ...patch });
}

/** Show a panel failure beside flow's own errors; it stays until the next full refresh. */
export function warn(message) {
  publish({ warnings: [...new Set([...(data().warnings ?? []), message])] });
}

/** Run `flow` with args; resolves to {code, stdout, stderr}, with code 127 when flow cannot start. */
export async function flow(args, timeout = 30000) {
  try {
    return await exec("flow", args, { timeout });
  } catch (e) {
    const why = String(e?.message ?? e);
    const hint = /time/i.test(why) ? "" : " Run ./install.sh in herdr-flow.";
    return { code: 127, stdout: "", stderr: `flow could not run (${why}).${hint}` };
  }
}

// The run of each kind in progress, so callers share it instead of starting another.
const running = {};
// A plain load asked for while one runs, which may have read the files before the latest change.
let again = null;

/** Reload every task; refresh true fetches tickets and PRs first, "prs" only PRs not yet merged or closed. */
export function load(refresh = false) {
  const kind = refresh === "prs" ? "prs" : refresh ? "full" : "plain";
  // A full refresh fetches open PRs too.
  if (kind === "prs" && running.full) return running.full;
  if (kind === "plain" && running.plain) return again ??= running.plain.then(() => { again = null; return load(false); });
  running[kind] ??= run(kind).finally(() => { delete running[kind]; });
  return running[kind];
}

async function run(kind) {
  const flag = { prs: "--refresh-prs", full: "--refresh", plain: null }[kind];
  if (kind === "full") publish({ busy: true, lastFull: Date.now() });
  const r = await flow(["status", "--json", "--all", ...(flag ? [flag] : [])], flag ? 180000 : 30000);
  let parsed = null;
  try {
    parsed = JSON.parse(r.stdout);
  } catch {}
  const done = kind === "full" ? { busy: false } : {};
  if (!parsed) {
    publish({ ...done, failed: (r.stderr || "flow gave no output").trim().split("\n")[0] });
    return;
  }
  // Runs of different kinds overlap; one that read the files before the shown data keeps only its errors.
  const older = parsed.read_at < (data().readAt ?? 0);
  const patch = { ...done, failed: null, tasksDir: parsed.tasks_dir,
    ...(older ? {} : { tasks: parsed.tasks, readAt: parsed.read_at }) };
  // Each refresh kind replaces only its own errors: a PR refresh can't hide or keep a full one's.
  if (kind === "full") Object.assign(patch, { errors: parsed.errors, prErrors: [], warnings: [] });
  if (kind === "prs") patch.prErrors = parsed.errors;
  publish(patch);
}

export function hasOpenPrs(tasks) {
  return tasks.some(t => !t.archived && t.prs.some(p => !p.live || p.live.state === "OPEN"));
}

export function needCount(tasks) {
  return tasks.filter(t => !t.archived && t.needs.length).length;
}

export function findNode(node, id) {
  if (!node) return null;
  if (node.id === id) return node;
  for (const child of node.children ?? []) {
    const hit = findNode(child, id);
    if (hit) return hit;
  }
  return null;
}
