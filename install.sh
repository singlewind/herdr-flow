#!/bin/sh
# Puts the Flow layout into Herdr, the flow command on PATH and the flow,
# flow-review and auto-dev skills into Claude Code. Links by default. Says when the optional
# twg or gh is missing or not signed in.
# Run it again after every edit or pull: Herdr does not notice changes behind a
# link until the link is renewed.
#   ./install.sh            link
#   ./install.sh --copy     copy instead
#   ./install.sh --agent    link only the command and skills, for a machine whose
#                           tasks are on another computer; needs no Herdr app
#   ./install.sh --remove   take the links and copies out again
# Never replaces a file or folder that isn't a link to this repo or a copy it made.
set -eu
repo=$(cd "$(dirname "$0")" && pwd -P)
app=${HERDR_APP_HOME:-$HOME/.config/herdr-app}
bin=${FLOW_BIN_DIR:-$HOME/.local/bin}
skills=${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}
# Each item is source:destination.
herdr="mods/flow-side:$app/mods/flow-side mods/flow-tabs:$app/mods/flow-tabs mods/flow-tasks:$app/mods/flow-tasks
layouts/flow.json:$app/layouts/flow.json"
agent="bin/flow:$bin/flow skills/flow:$skills/flow
skills/flow-review:$skills/flow-review skills/auto-dev:$skills/auto-dev"
mode=${1:---link}
case $mode in
  --link|--copy|--remove) items="$herdr $agent";;
  --agent) items=$agent;;
  *) sed -n '2,12p' "$0"; exit 2;;
esac
# Where --copy lists what it copied, so a rerun or --remove knows which copies are its own.
copies=${FLOW_HOME:-$HOME/.config/herdr-flow}/installed-copies
case $mode in --link|--copy)
  [ -d "$app/mods" ] || {
    echo "No Herdr app folder at $app. Start Herdr once first, or run ./install.sh --agent for only the command and skills." >&2
    exit 1
  };;
--remove)
  # Mods copied into another app folder would be left behind, and forgotten.
  if [ ! -d "$app/mods" ] && [ -f "$copies" ]; then
    other=$(sed -n 's|^[0-9]* [0-9]* \(.*\)/mods/flow-tasks$|\1|p' "$copies")
    if [ -n "$other" ] && [ -e "$other/mods/flow-tasks" ]; then
      echo "Flow's mods are in $other, not $app. Run it with HERDR_APP_HOME set to that folder; nothing was changed." >&2
      exit 1
    fi
  fi;;
esac

# A copy's checksum (names, contents, link targets; not Herdr's own files or hidden ones), so changes make it not ours.
sig() {
  if [ -d "$1" ]; then
    (cd "$1" && find . -path '*/.*' -prune -o \( -type f -o -type l \) ! -name '*.d.ts' ! -name jsconfig.json \
      ! -name '*.error' ! -name '*.pyc' -print | LC_ALL=C sort | while IFS= read -r f; do
        printf '%s\n' "$f"
        if [ -L "$f" ]; then printf 'link %s\n' "$(readlink "$f")"; else cat "$f"; fi
      done) | cksum
  else
    cksum < "$1"
  fi
}
staging=$(dirname "$copies")/.install-staging
# $copies.new lists this run's copies so far, so a run cut short still knows them.
copied() { [ -e "$1" ] && cat "$copies" "$copies.new" 2>/dev/null | grep -qxF "$(sig "$1") $1"; }
ours() { { [ -L "$1" ] && [ "$(readlink "$1")" = "$2" ]; } || { [ ! -L "$1" ] && copied "$1"; }; }
# Runs a command quietly, and fails it if it takes longer than $1 seconds (macOS has no timeout).
# In a subshell with stderr discarded, so the shell's notices about the jobs it kills stay quiet.
within() (
  limit=$1; shift
  "$@" </dev/null >/dev/null & pid=$!
  # Its sleep outlives it, so it must not hold the output open: a pipe reading this script would wait for it.
  (sleep "$limit"; kill "$pid") >/dev/null & guard=$!
  if wait "$pid"; then rc=0; else rc=$?; fi
  kill "$guard" || true
  exit "$rc"
) 2>/dev/null

if [ "$mode" != --remove ]; then
  for i in $items; do
    src=$repo/${i%%:*} dst=${i#*:}
    if { [ -e "$dst" ] || [ -L "$dst" ]; } && ! ours "$dst" "$src"; then
      echo "$dst already exists. Move it away first; nothing was changed." >&2; exit 1
    fi
  done
  mkdir -p "$bin" "$skills"
fi
left=""
rm -rf "$staging"
n=0
for i in $items; do
  n=$((n + 1))
  src=$repo/${i%%:*} dst=${i#*:} new=$staging/$n
  [ "$mode" = --remove ] || mkdir -p "$(dirname "$dst")"
  # Made outside the folders Herdr and Claude Code read, and listed before it takes its place.
  if [ "$mode" = --copy ]; then
    mkdir -p "$staging"
    cp -R "$src" "$new"
    echo "$(sig "$new") $dst" >> "$copies.new"
  fi
  # An old copy leaves in one rename and is deleted at the end, so a run cut short never leaves half of one.
  if ours "$dst" "$src"; then
    if [ -L "$dst" ]; then rm "$dst"; else mkdir -p "$staging"; mv "$dst" "$staging/old-$n"; fi
  elif [ -e "$dst" ] || [ -L "$dst" ]; then left="$left $dst"
  fi
  case $mode in
    --link|--agent) ln -s "$src" "$dst";;
    --copy) mv "$new" "$dst";;
  esac
done
rm -rf "$staging"
if [ "$mode" = --copy ]; then
  mv "$copies.new" "$copies"
elif [ "$mode" != --agent ]; then # The layout and mods may still be copies.
  rm -f "$copies" "$copies.new"
fi
if [ "$mode" = --remove ]; then
  echo "Removed. Tasks in ~/.config/herdr-flow are kept."
  [ -d "$app/mods" ] || echo "There is no Herdr app folder at $app, so no layout or mods were looked for."
  for d in $left; do echo "Left $d: it isn't a link to this repo or a copy this script made."; done
else
  case ":$PATH:" in *":$bin:"*) ;; *) echo "Note: $bin is not on PATH; add it so flow runs." ;; esac
  # Optional tools: say what each is for when missing, and how to sign in when that can't be confirmed.
  for tool in twg gh; do
    case $tool in
      twg) use="Jira tickets" check="twg whoami" login="twg login";;
      gh) use="PRs, GitHub issues, review threads, auto-detect and Fix" check="gh auth status --hostname github.com --active" login="gh auth login";;
    esac
    if ! command -v "$tool" >/dev/null; then
      echo "Note: $tool is not on PATH. Flow uses it for $use, which show no live status until it is installed."
    elif ! within 10 $check; then
      echo "Note: could not confirm a $tool sign-in (offline or signed out). Sign in with: $login"
    fi
  done
  if [ "$mode" = --agent ]; then
    echo "Installed the flow command and skills."
    # flow role says home when none is saved, and the file can hold an id alone.
    role=
    ! grep -q '"role"' "${FLOW_HOME:-$HOME/.config/herdr-flow}/role.json" 2>/dev/null || role=$("$repo/bin/flow" role 2>/dev/null) || role=
    case $role in
      remote*) ;;
      home*) echo "This machine is set to keep tasks of its own. For it to work on another computer's, run: flow role remote";;
      *) echo "Next, open the Tasks panel in Herdr on your computer, connected to this machine. Use flow here only once"
         echo "'flow role' prints remote: a task made before that stays on this machine.";;
    esac
  else
    echo "Installed. Show it with: herdr-app do layout.switch --name flow"
  fi
fi
