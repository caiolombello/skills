#!/usr/bin/env bash
# Remove ONLY symlinks that point into this skills repo and are NOT in the
# keep manifests. Preserves real directories and external skills.
# Keep manifests: every install-manifests/*.txt except *.example.txt (public
# profiles, on-demand, codex-keep and *.local.txt). --codex-keep-only keeps
# just codex-keep.txt + codex-keep.local.txt (the previous behavior).
#
# Usage:
#   ./install-manifests/prune-stale-installs.sh              # dry-run all known paths
#   ./install-manifests/prune-stale-installs.sh --apply      # apply
#   ./install-manifests/prune-stale-installs.sh --apply ~/.claude/skills
#   ./install-manifests/prune-stale-installs.sh --home /absolute/selected-home
#   ./install-manifests/prune-stale-installs.sh --codex-keep-only
#
set -euo pipefail

# Physical path: link targets are compared with readlink -f output.
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
MANIFEST_DIR="$REPO_ROOT/install-manifests"
CODEX_KEEP_ONLY=0
APPLY=0
TARGETS=()
SKILLS_INSTALL_HOME="${HOME:?HOME must be set}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1 ;;
    --codex-keep-only) CODEX_KEEP_ONLY=1 ;;
    --home)
      [[ $# -ge 2 ]] || { echo "--home requires an absolute directory" >&2; exit 2; }
      SKILLS_INSTALL_HOME="$2"
      [[ "$SKILLS_INSTALL_HOME" == /* && -d "$SKILLS_INSTALL_HOME" ]] || {
        echo "--home requires an existing absolute directory" >&2; exit 2;
      }
      shift
      ;;
    -h|--help)
      sed -n '2,14p' "$0"
      exit 0
      ;;
    --*) echo "Unknown option: $1" >&2; exit 2 ;;
    *) TARGETS+=("$1") ;;
  esac
  shift
done

if [[ ${#TARGETS[@]} -eq 0 ]]; then
  TARGETS=(
    "$SKILLS_INSTALL_HOME/.agents/skills"
    "$SKILLS_INSTALL_HOME/.claude/skills"
    "$SKILLS_INSTALL_HOME/.config/opencode/skills"
    "$SKILLS_INSTALL_HOME/.config/opencode/skill"
    "$SKILLS_INSTALL_HOME/.gemini/skills"
    "$SKILLS_INSTALL_HOME/.gemini/config/skills"
    "$SKILLS_INSTALL_HOME/.gemini/antigravity-cli/skills"
    "$SKILLS_INSTALL_HOME/.kiro/skills"
    "$SKILLS_INSTALL_HOME/.cursor/skills"
  )
fi

keep_files() {
  local f
  if [[ $CODEX_KEEP_ONLY -eq 1 ]]; then
    printf '%s\n' "$MANIFEST_DIR/codex-keep.txt" "$MANIFEST_DIR/codex-keep.local.txt"
    return
  fi
  shopt -s nullglob
  for f in "$MANIFEST_DIR"/*.txt; do
    [[ "$f" == *.example.txt ]] && continue
    printf '%s\n' "$f"
  done
}

# Same rules as setup/install.py: drop inline comments, surrounding whitespace and CR.
load_keep() {
  local f line
  KEEP_SET=()
  KEEP_FILES=()
  while IFS= read -r f; do
    [[ -f "$f" ]] || continue
    KEEP_FILES+=("$(basename "$f")")
    while IFS= read -r line || [[ -n "$line" ]]; do
      line="${line%$'\r'}"
      line="${line%%#*}"
      line="${line#"${line%%[![:space:]]*}"}"
      line="${line%"${line##*[![:space:]]}"}"
      [[ -z "$line" ]] && continue
      KEEP_SET+=("$line")
    done < "$f"
  done < <(keep_files)
}

is_keep() {
  local name="$1" k
  for k in "${KEEP_SET[@]}"; do
    [[ "$k" == "$name" ]] && return 0
  done
  return 1
}

# True if resolved path is under this repo's skill tree
is_repo_skill_target() {
  local resolved="$1"
  [[ "$resolved" == "$REPO_ROOT"/* ]] || return 1
  # skill root is REPO_ROOT/<skill-name>
  local rel="${resolved#"$REPO_ROOT"/}"
  local top="${rel%%/*}"
  [[ -n "$top" ]] || return 1
  [[ -f "$REPO_ROOT/$top/SKILL.md" ]] && return 0
  # A dangling link to a skill folder that this repo no longer has.
  [[ "$rel" == "$top" && ! -e "$resolved" ]]
}

prune_dir() {
  local dir="$1"
  if [[ ! -d "$dir" ]]; then
    echo "SKIP missing $dir"
    return 0
  fi
  echo "=== $dir ==="
  local name target resolved removed=0 kept=0 external=0 realdir=0
  shopt -s nullglob
  for entry in "$dir"/*; do
    name="$(basename "$entry")"
    if [[ ! -L "$entry" ]]; then
      if [[ -d "$entry" ]]; then
        echo "KEEP real-dir $name"
        realdir=$((realdir + 1))
      else
        echo "KEEP non-link $name"
        external=$((external + 1))
      fi
      continue
    fi
    target="$(readlink "$entry")"
    resolved="$(readlink -f "$entry" 2>/dev/null || true)"
    if [[ -z "$resolved" ]] || ! is_repo_skill_target "$resolved"; then
      echo "KEEP external-link $name -> $target"
      external=$((external + 1))
      continue
    fi
    if is_keep "$name"; then
      # ensure points at repo skill dir (not nested)
      local want="$REPO_ROOT/$name"
      if [[ "$resolved" != "$(readlink -f "$want")" ]]; then
        echo "RELINK keep $name -> $want"
        if [[ $APPLY -eq 1 ]]; then
          ln -sfn "$want" "$entry"
        fi
      else
        echo "KEEP keep-set $name"
      fi
      kept=$((kept + 1))
      continue
    fi
    echo "PRUNE $name -> $resolved"
    # Removed at the end: links in one client folder may go through another one.
    STALE+=("$entry")
    removed=$((removed + 1))
  done
  echo "summary kept=$kept pruned=$removed external=$external realdir=$realdir apply=$APPLY"
}

load_keep
echo "repo=$REPO_ROOT"
echo "manifests=${KEEP_FILES[*]}"
echo "keep=${KEEP_SET[*]}"
echo "mode=$([[ $APPLY -eq 1 ]] && echo APPLY || echo DRY-RUN)"

STALE=()
for t in "${TARGETS[@]}"; do
  prune_dir "$t"
done
if [[ $APPLY -eq 1 && ${#STALE[@]} -gt 0 ]]; then
  for entry in "${STALE[@]}"; do
    # An alias such as ~/.claude/skills -> ~/.agents/skills lists the same link twice.
    [[ ! -L "$entry" ]] || rm -f "$entry"
  done
fi
