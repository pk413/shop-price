---
name: shopprice-pwa-craft
description: >-
  Elderly Kirana store UI/UX craft (WCAG AAA 7:1+, 48px-56px touch targets, tabular-nums),
  mobile PWA manifest/service worker/offline checklist, and multi-skill design critique.
---

# ShopPrice PWA & Elderly Kirana UI Craft

Use this skill for all templates, CSS, vanilla JS, PWA assets (`manifest.json`, `sw.js`, icons), and UI/UX documentation.

## 1. Mandatory Design Critique Workflow
Before finalizing any UI design, wireframe, CSS token change, or template update, run a structured critique across all four installed design skills:
1. **`impeccable`** — Intentional visual craft, hierarchy, spacing, and anti-slop discipline.
2. **`huashu-design`** — Layout clarity, mobile-first ergonomics, and scannable information density.
3. **`taste-skill`** — Restraint, authentic domain character, and zero generic SaaS clichés.
4. **`ui-ux-pro-max`** — Typography, accessible contrast tokens, and interactive state polish.

## 2. Elderly Kirana Store Ergonomics (`R1.5`)
- **WCAG AAA Contrast (`7:1+`)**: Deep forest primary (`#143628` / `#1B4332`) and dark slate ink (`#0F172A` / `#111827`) on warm paper surfaces (`#FAF8F5` / `#FFFFFF`). Never use low-contrast muted gray for critical numbers or labels.
- **Readable Typography**:
  - Body text **>= 18px** (`1.125rem+`).
  - Monetary prices **>= 24px** (`1.5rem+`) with `font-variant-numeric: tabular-nums` so `₹` columns align cleanly at the shop counter.
- **Large Touch Targets**: Every button, category pill, form input, and bottom-nav link must be **48px–56px** tall with generous spacing (`8px+` gaps) to prevent mis-taps by elderly fingers.
- **Accessible Trend Indicators**: Never rely on color alone — always combine **color + icon + text** (e.g., `▲ Hike`, `▼ Drop`, `● Stable`).
- **Banned AI Slop**: Strictly NO purple/indigo/neon SaaS gradients, NO glassmorphism blur cards, NO `Lorem ipsum` or placeholder fluff, NO tiny `12px` micro-controls, and NO React/Node tooling.

## 3. Installable Mobile PWA Checklist (`FR-01`)
- **`manifest.json`**: `display: "standalone"`, `start_url: "/"`, `theme_color` & `background_color` matching warm kirana tokens, plus **192x192** and **512x512** maskable PNG icons (`purpose: "any maskable"`).
- **`sw.js`**: Versioned cache name, **cache-first** strategy for `/static/*` assets, **network-first** strategy for HTML pages with clean `/offline` fallback, and immediate cleanup of stale caches on `activate`.
- **Android & iOS Installability**: Include `<link rel="manifest">`, `<meta name="theme-color">`, `apple-touch-icon`, and `apple-mobile-web-app-capable` in `base.html`.
- **Offline UX**: `/offline` must remain readable at 18px+ with WCAG AAA contrast and clear retry action.
