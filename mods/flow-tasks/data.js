// Task data from bin/flow, shared by every copy of this mod.
import { exec, home, machines, setShared, shared } from "herdr";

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

// A machine's herdr-core may have been started with a short PATH, without ~/.local/bin, where install.sh puts flow, or
// the folders gh and jj are usually in.
const ON_MACHINE = 'PATH="$PATH:$HOME/.local/bin:$HOME/.cargo/bin:/usr/local/bin:/opt/homebrew/bin:/home/linuxbrew/.linuxbrew/bin"; '
  + 'command -v "$1" >/dev/null || exit 127; exec "$@"';

/** exec() on a machine (null: here), finding programs in the usual folders there too; a missing one is exit 127. */
export function execOn(on, cmd, args, options = {}) {
  return on ? exec("sh", ["-c", ON_MACHINE, "sh", cmd, ...args], { ...options, on }) : exec(cmd, args, options);
}

/** Connected machines that can be asked now. */
export function reachable() {
  return machines().filter(m => m.name !== null && m.layout === "ready").map(m => m.name);
}

/** Whether tasks are kept on this computer ("home") or it works for another ("remote"); undefined until known. */
export async function learnRole() {
  // A window with Flow's layout makes its computer home, unless it was told otherwise or another one came first.
  const role = (await flow(["role", "home", "--if-unset"])).stdout.trim();
  if (role && role !== data().role) publish({ role });
}

/** What the last exchange with a machine said: { state: "ok" | "no-flow" | "home" | "error", error, own }. */
export function machineState(machine) {
  return data().machines?.[machine];
}

const exchanging = {};

/** Apply the changes agents on a machine have queued, and send it a copy of the tasks. */
export function exchange(machine) {
  return exchanging[machine] ??= (async () => {
    // Applying many changes can take a while; one cut short is finished by the next.
    const r = await flow(["exchange", machine, "--json"], 180000);
    let said = null;
    try { said = JSON.parse(r.stdout); } catch {}
    said ??= { state: "error", error: (r.stderr || "flow gave no output").trim().split("\n")[0] };
    if (said.state === "busy") return;
    const { state, error = null, own = [] } = said;
    const known = Object.fromEntries(Object.entries(data().machines ?? {}).filter(([m]) => machines().some(k => k.name === m)));
    const next = { ...known, [machine]: { state, error, own } };
    // Most exchanges change nothing, and every publish redraws the window.
    if (JSON.stringify(next) !== JSON.stringify(data().machines ?? {})) publish({ machines: next });
    if (said.applied) await load(false);
  })().finally(() => { delete exchanging[machine]; });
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
