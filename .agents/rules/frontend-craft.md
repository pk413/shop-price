---
trigger: glob
globs: "*.html, *.css, app/static/js/*.js, app/static/manifest.json, app/static/sw.js"
---

# Frontend & Elderly Kirana PWA Craft

- **Python-Served Frontend Only**: Jinja2 templates + HTMX + Vanilla CSS + minimal Vanilla JS. Never introduce React, JSX/TSX, Node.js, or frontend bundlers.
- **WCAG AAA Contrast (`7:1+`)**: Pair dark slate/ink text with warm paper surfaces and deep kirana forest primary colors; never use low-contrast gray for prices or controls.
- **Typography & Touch Targets**:
  - Body text **>= 18px**; monetary prices (`₹`) **>= 24px** with `font-variant-numeric: tabular-nums`.
  - Minimum **48px–56px** touch targets on all buttons, category pills, inputs, and bottom navigation links.
- **Accessible Trends**: Always pair color + icon + text (`▲ Hike`, `▼ Drop`, `● Stable`) — never color-only.
- **Banned AI Slop**: Zero purple/indigo/neon SaaS gradients, zero glassmorphism blur cards, zero `Lorem ipsum` or tiny `12px` micro-controls.
- **Installable PWA**: Maintain valid `manifest.json` (`display: standalone`, maskable `192x192` and `512x512` icons) and `sw.js` (cache-first `/static/*`, network-first pages with `/offline` fallback).
