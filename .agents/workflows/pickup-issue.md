---
description: Pick up a Ready issue from pk413/shop-price (Project #2), implement with Kirana tests, run local RPi 4 / CodeRabbit / Impeccable gates, and open a PR for Review
---

# Workflow: Pick Up Ready Issue (`pk413/shop-price`, Project `#2`)

Use this workflow when implementing a single scoped task from GitHub Project `#2` on the Raspberry Pi 4 CLI.

## Non-Negotiable Guardrails
- **Python-Only Stack:** Python 3.11+, FastAPI, Uvicorn, Jinja2, HTMX, Vanilla CSS, minimal Vanilla JS. **Strictly NO React, NO Node.js, NO `package.json`, NO npm/npx/vite.**
- **Security & Secrets:** Never read, print, log, or commit `.env`. Keep `SUPABASE_SERVICE_ROLE_KEY` strictly backend-only. Enforce Supabase RLS `(select auth.uid()) = user_id` on every table and `product-images` storage path.
- **Pricing & Data Rules:** Monetary prices use exact `NUMERIC` types (never `FLOAT` for prices; `margin_percent` may be float). Sub-unit splits (`500`, `250`, `100` for `kg`, `g`, `L`, `ml`) round **up** via `math.ceil`; `pcs` items omit sub-units.
- **Elderly Kirana UI:** WCAG AAA contrast (`7:1+`), `18px+` body, `24px+` `tabular-nums` prices, `48px–56px` touch targets, and color+icon+text trend badges (`▲ Hike`, `▼ Drop`, `● Stable`).
- **Git Safety:** NEVER push directly to `main` and NEVER auto-merge PRs.

---

## Step 1: Preflight & Clean Baseline
1. Confirm GitHub CLI auth includes `repo` and `project` scopes:
   ```bash
   gh auth status
   ```
2. Verify clean `main` branch and fast-forward locally:
   ```bash
   git status --short
   git checkout main
   git pull --ff-only origin main
   ```

## Step 2: Select a `Ready` Issue & Move Card to `In Progress`
1. List items in GitHub Project `#2` (`--owner pk413`) and pick the highest-priority `Ready` issue:
   ```bash
   gh project item-list 2 --owner pk413 --format json
   ```
2. Inspect the chosen issue details and linked task/FR specification:
   ```bash
   gh issue view <NUM> -R pk413/shop-price
   ```
3. Query Project `#2` metadata and `Status` field options dynamically, then move the card to `In Progress`:
   ```bash
   gh project view 2 --owner pk413 --format json
   gh project field-list 2 --owner pk413 --format json
   gh project item-edit \
     --id "<PROJECT_ITEM_ID>" \
     --project-id "<PROJECT_ID>" \
     --field-id "<STATUS_FIELD_ID>" \
     --single-select-option-id "<IN_PROGRESS_OPTION_ID>"
   ```

## Step 3: Create Issue Branch
Create a descriptive branch from `main` (never work directly on `main`):
```bash
git checkout -b issue/<NUM>-<slug>
```

## Step 4: Implement Clean Senior Python / HTMX / Vanilla CSS
1. Read relevant contracts before editing:
   - `AGENTS.md`, `architecture.md`, `schema.sql`, and matching `docs/*.md` files.
   - `.agents/rules/*.md` and custom `.agents/skills/shopprice-*/SKILL.md`.
2. Implement changes cleanly behind existing interfaces:
   - Backend: FastAPI routers, Pydantic v2 validation, CSRF tokens + `X-CSRF-Token`, `HX-Request` partial swaps (`Vary: HX-Request`), `math.ceil` sub-unit rounding, `NUMERIC`-safe serialization.
   - Frontend: Semantic Jinja2 templates + HTMX fragments + Vanilla CSS design tokens (no purple/neon SaaS gradients, no tiny 12px controls).

## Step 5: Add Realistic Kirana Store Fixtures & Automated Tests
1. Add or reuse realistic Indian Kirana Store mock fixtures under `tests/fixtures/` (INR `₹` prices, `kg`/`g`/`L`/`ml`/`pcs`, bulk formats `bag`/`box`/`sheets`/`pieces`, vendor purchase history).
2. Add unit and API/security/HTMX tests under `tests/` covering happy paths, boundary pricing vectors, CSRF/auth checks, and `HX-Request` fragments.
3. Add or extend Playwright mobile (`390x844`) and PWA offline/installability E2E tests under `tests/e2e/`.

## Step 6: Validate Locally on Raspberry Pi 4 CLI
Run every gate locally before staging or pushing:
1. **Forbidden-file & `.env` hygiene check:**
   ```bash
   find . \( -path './.git' -o -path './.venv' -o -path './venv' \) -prune -o \( -name 'package.json' -o -name 'package-lock.json' -o -name 'node_modules' -o -name '*.jsx' -o -name '*.tsx' -o -name '.env' \) -print
   ```
   Confirm output is only `.env` (untracked/ignored via `.gitignore`) and zero React/Node files exist.
2. **Lint:**
   ```bash
   ruff check .
   ```
3. **Unit & API tests:**
   ```bash
   PYTHONPATH=. .venv/bin/pytest tests/ -v --ignore=tests/e2e
   ```
4. **Playwright Mobile & PWA E2E tests:**
   ```bash
   PYTHONPATH=. .venv/bin/pytest tests/e2e/ -v
   ```
5. **Elderly Kirana UI/UX Audit (`impeccable`):**
   - Run the `impeccable` skill audit on any modified templates/CSS (verifying 7:1+ contrast, `18px+`/`24px+` `tabular-nums`, `48px–56px` touch targets, and zero AI slop).
6. **CodeRabbit CLI Review:**
   ```bash
   PATH="$HOME/.local/bin:$PATH" coderabbit review --plain --base main
   ```
   Fix all critical, security, and logic findings and re-run tests after any edits.

## Step 7: Commit, Push Issue Branch, Open PR & Move Card to `Review`
1. Verify current branch is `issue/<NUM>-<slug>` (NEVER `main`) and inspect `git status`:
   ```bash
   git branch --show-current
   git status --short
   ```
2. Stage intended source/test/fixture files (verify `.env` is NOT staged) and commit:
   ```bash
   git add <intended-files>
   git commit -m "feat(#<NUM>): <concise summary>"
   ```
3. Push **only** the issue branch:
   ```bash
   git push -u origin issue/<NUM>-<slug>
   ```
4. Open the Pull Request targeting `main` with `Closes #<NUM>` and a concise test + `impeccable` + CodeRabbit summary:
   ```bash
   gh pr create -R pk413/shop-price \
     --base main \
     --head issue/<NUM>-<slug> \
     --title "<concise PR title>" \
     --body "## Summary
   - <what changed>

   Closes #<NUM>

   ## Verification (Raspberry Pi 4 CLI)
   - \`ruff check .\`: PASS
   - \`pytest tests/ -v --ignore=tests/e2e\`: PASS
   - \`pytest tests/e2e/ -v\`: PASS
   - \`impeccable\` UI audit: PASS
   - \`coderabbit review --plain --base main\`: PASS"
   ```
5. Move the Project `#2` card status to `Review`:
   ```bash
   gh project item-edit \
     --id "<PROJECT_ITEM_ID>" \
     --project-id "<PROJECT_ID>" \
     --field-id "<STATUS_FIELD_ID>" \
     --single-select-option-id "<REVIEW_OPTION_ID>"
   ```
6. **Stop here.** Report the PR URL and verification results. **NEVER auto-merge the PR.**
