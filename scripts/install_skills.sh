#!/usr/bin/env bash
set -uo pipefail

# ShopPrice free-tier GitHub skills, plugins & tools installer
# Clones upstream repos shallowly into /tmp/shopprice-skills-fetch,
# copies mapped paths into .agents/{skills,plugins,tools}, strips .git,
# prunes Node/React files, and cleans up /tmp/shopprice-skills-fetch.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
AGENTS_DIR="$REPO_ROOT/.agents"
SKILLS_DIR="$AGENTS_DIR/skills"
PLUGINS_DIR="$AGENTS_DIR/plugins"
TOOLS_DIR="$AGENTS_DIR/tools"
TMP_FETCH_DIR="/tmp/shopprice-skills-fetch"

export GIT_TERMINAL_PROMPT=0

INSTALLED_ITEMS=()
MISSING_OR_FAILED=()
PRUNED_ITEMS=()

cleanup() {
  if [[ -d "$TMP_FETCH_DIR" ]]; then
    rm -rf "$TMP_FETCH_DIR"
    echo "[CLEANUP] Removed $TMP_FETCH_DIR"
  fi
}
trap cleanup EXIT

mkdir -p "$SKILLS_DIR" "$PLUGINS_DIR" "$TOOLS_DIR"
rm -rf "$TMP_FETCH_DIR"
mkdir -p "$TMP_FETCH_DIR"

clone_repo() {
  local name="$1"
  local url="$2"
  local dest="$TMP_FETCH_DIR/$name"
  echo "[CLONE] $url -> $dest"
  if git clone --depth 1 --quiet "$url" "$dest" 2>/dev/null; then
    return 0
  else
    echo "[WARN] Failed to clone $url (unreachable, private, or removed)"
    MISSING_OR_FAILED+=("clone failed: $url")
    return 1
  fi
}

copy_dir_clean() {
  local src="$1"
  local dst="$2"
  local label="$3"
  if [[ ! -d "$src" ]]; then
    echo "[WARN] Missing expected path: $src ($label)"
    MISSING_OR_FAILED+=("missing path: $label ($src)")
    return 1
  fi
  rm -rf "$dst"
  mkdir -p "$(dirname "$dst")"
  cp -R "$src" "$dst"
  INSTALLED_ITEMS+=("$label -> ${dst#$REPO_ROOT/}")
  echo "[OK] Installed $label -> ${dst#$REPO_ROOT/}"
  return 0
}

echo "=== ShopPrice Skill & Tool Installer ==="
echo "Target workspace: $REPO_ROOT"
echo "Note: Skipping Mobbin per project specification."

# 1. supabase/agent-skills -> skills/supabase-postgres-best-practices
if clone_repo "supabase-agent-skills" "https://github.com/supabase/agent-skills.git"; then
  copy_dir_clean \
    "$TMP_FETCH_DIR/supabase-agent-skills/skills/supabase-postgres-best-practices" \
    "$SKILLS_DIR/supabase-postgres-best-practices" \
    "supabase/agent-skills:skills/supabase-postgres-best-practices"
fi

# 2. coderabbitai/skills -> skills into .agents/skills/
if clone_repo "coderabbit-skills" "https://github.com/coderabbitai/skills.git"; then
  cr_root="$TMP_FETCH_DIR/coderabbit-skills"
  copied_any=0
  if [[ -d "$cr_root/skills" ]]; then
    for d in "$cr_root/skills"/*; do
      if [[ -d "$d" ]]; then
        b="$(basename "$d")"
        copy_dir_clean "$d" "$SKILLS_DIR/$b" "coderabbitai/skills:skills/$b" && copied_any=1
      fi
    done
  else
    for d in "$cr_root"/*; do
      if [[ -d "$d" && "$(basename "$d")" != .* ]]; then
        if [[ -f "$d/SKILL.md" ]]; then
          b="$(basename "$d")"
          copy_dir_clean "$d" "$SKILLS_DIR/$b" "coderabbitai/skills:$b" && copied_any=1
        fi
      fi
    done
  fi
  if [[ "$copied_any" -eq 0 ]]; then
    echo "[WARN] No skill directories found in coderabbitai/skills.git"
    MISSING_OR_FAILED+=("changed layout: coderabbitai/skills.git (no skills/* or */SKILL.md)")
  fi
fi

# 3. upstash/context7 -> skills/context7-cli
if clone_repo "context7" "https://github.com/upstash/context7.git"; then
  copy_dir_clean \
    "$TMP_FETCH_DIR/context7/skills/context7-cli" \
    "$SKILLS_DIR/context7-cli" \
    "upstash/context7:skills/context7-cli"
fi

# 4. PageAI-Pro/ralph-loop -> .agents/tools/ralph-loop
if clone_repo "ralph-loop" "https://github.com/PageAI-Pro/ralph-loop.git"; then
  copy_dir_clean \
    "$TMP_FETCH_DIR/ralph-loop" \
    "$TOOLS_DIR/ralph-loop" \
    "PageAI-Pro/ralph-loop"
fi

# 5. gemini-cli-extensions/conductor -> .agents/plugins/conductor
if clone_repo "conductor" "https://github.com/gemini-cli-extensions/conductor.git"; then
  copy_dir_clean \
    "$TMP_FETCH_DIR/conductor" \
    "$PLUGINS_DIR/conductor" \
    "gemini-cli-extensions/conductor"
fi

# 6. nextlevelbuilder/ui-ux-pro-max-skill -> .agents/skills/ui-ux-pro-max
if clone_repo "ui-ux-pro-max" "https://github.com/nextlevelbuilder/ui-ux-pro-max-skill.git"; then
  copy_dir_clean \
    "$TMP_FETCH_DIR/ui-ux-pro-max" \
    "$SKILLS_DIR/ui-ux-pro-max" \
    "nextlevelbuilder/ui-ux-pro-max-skill"
fi

# 7. pbakaus/impeccable -> .agents/skills/impeccable
if clone_repo "impeccable" "https://github.com/pbakaus/impeccable.git"; then
  copy_dir_clean \
    "$TMP_FETCH_DIR/impeccable" \
    "$SKILLS_DIR/impeccable" \
    "pbakaus/impeccable"
fi

# 8. alchaincyf/huashu-design -> .agents/skills/huashu-design
if clone_repo "huashu-design" "https://github.com/alchaincyf/huashu-design.git"; then
  copy_dir_clean \
    "$TMP_FETCH_DIR/huashu-design" \
    "$SKILLS_DIR/huashu-design" \
    "alchaincyf/huashu-design"
fi

# 9. Leonxlnx/taste-skill -> skills/taste-skill and skills/stitch-skill
if clone_repo "taste-skill-repo" "https://github.com/Leonxlnx/taste-skill.git"; then
  copy_dir_clean \
    "$TMP_FETCH_DIR/taste-skill-repo/skills/taste-skill" \
    "$SKILLS_DIR/taste-skill" \
    "Leonxlnx/taste-skill:skills/taste-skill"
  copy_dir_clean \
    "$TMP_FETCH_DIR/taste-skill-repo/skills/stitch-skill" \
    "$SKILLS_DIR/stitch-skill" \
    "Leonxlnx/taste-skill:skills/stitch-skill"
fi

# 10a. testdino-hq/playwright-skill -> .agents/skills/playwright-testdino
if clone_repo "playwright-testdino" "https://github.com/testdino-hq/playwright-skill.git"; then
  copy_dir_clean \
    "$TMP_FETCH_DIR/playwright-testdino" \
    "$SKILLS_DIR/playwright-testdino" \
    "testdino-hq/playwright-skill"
fi

# 10b. lambdatest/agent-skills -> playwright-skill into .agents/skills/playwright-python
if clone_repo "lambdatest-agent-skills" "https://github.com/lambdatest/agent-skills.git"; then
  lt_root="$TMP_FETCH_DIR/lambdatest-agent-skills"
  if [[ -d "$lt_root/playwright-skill" ]]; then
    copy_dir_clean \
      "$lt_root/playwright-skill" \
      "$SKILLS_DIR/playwright-python" \
      "lambdatest/agent-skills:playwright-skill"
  elif [[ -d "$lt_root/skills/playwright-skill" ]]; then
    echo "[INFO] lambdatest/agent-skills uses skills/playwright-skill instead of root playwright-skill"
    MISSING_OR_FAILED+=("changed path (resolved via skills/playwright-skill): lambdatest/agent-skills:playwright-skill")
    copy_dir_clean \
      "$lt_root/skills/playwright-skill" \
      "$SKILLS_DIR/playwright-python" \
      "lambdatest/agent-skills:skills/playwright-skill"
  else
    echo "[WARN] Missing playwright-skill in lambdatest/agent-skills"
    MISSING_OR_FAILED+=("missing path: lambdatest/agent-skills:playwright-skill")
  fi
fi

# 11. sickn33/agentic-awesome-skills -> selectively copy ONLY 5 skills under skills/
if clone_repo "agentic-awesome-skills" "https://github.com/sickn33/agentic-awesome-skills.git"; then
  for skill_name in python-patterns fastapi-pro brainstorming writing-plans doc-coauthoring; do
    copy_dir_clean \
      "$TMP_FETCH_DIR/agentic-awesome-skills/skills/$skill_name" \
      "$SKILLS_DIR/$skill_name" \
      "sickn33/agentic-awesome-skills:skills/$skill_name"
  done
fi

# Strip all .git folders/files inside .agents/
echo "=== Stripping .git artifacts inside .agents/ ==="
while IFS= read -r -d '' git_entry; do
  rm -rf "$git_entry"
  echo "[STRIPPED .git] ${git_entry#$REPO_ROOT/}"
done < <(find "$AGENTS_DIR" -name ".git" -print0 2>/dev/null)

# Prune Node.js / React artifacts inside .agents/{skills,plugins,tools}
echo "=== Pruning Node.js / React artifacts inside .agents/ ==="
for target_dir in "$SKILLS_DIR" "$PLUGINS_DIR" "$TOOLS_DIR"; do
  [[ -d "$target_dir" ]] || continue
  while IFS= read -r -d '' nm_dir; do
    rm -rf "$nm_dir"
    rel="${nm_dir#$REPO_ROOT/}"
    PRUNED_ITEMS+=("$rel")
    echo "[PRUNED] $rel"
  done < <(find "$target_dir" -type d -name "node_modules" -print0 2>/dev/null)

  while IFS= read -r -d '' bad_file; do
    rm -f "$bad_file"
    rel="${bad_file#$REPO_ROOT/}"
    PRUNED_ITEMS+=("$rel")
    echo "[PRUNED] $rel"
  done < <(find "$target_dir" -type f \( -name "package.json" -o -name "package-lock.json" -o -name "*.jsx" -o -name "*.tsx" \) -print0 2>/dev/null)
done

echo ""
echo "=== Installation Summary ==="
echo "Installed (${#INSTALLED_ITEMS[@]}):"
for item in "${INSTALLED_ITEMS[@]}"; do
  echo "  + $item"
done
echo "Pruned Node/React paths (${#PRUNED_ITEMS[@]}):"
for p in "${PRUNED_ITEMS[@]}"; do
  echo "  - $p"
done
echo "Unreachable / Changed / Missing (${#MISSING_OR_FAILED[@]}):"
for m in "${MISSING_OR_FAILED[@]}"; do
  echo "  ! $m"
done
