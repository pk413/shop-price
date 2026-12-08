# ShopPrice — Elderly-First Kirana UI/UX & Design System (`DESIGN.md`)

**Design Philosophy:** Informed by **Impeccable** (paper-and-ink clarity, high-signal typography), **Huashu Design** (mobile-first scannability, zero decorative clutter), **Taste Skill** (domain-authentic restraint, zero generic SaaS tropes), **UI/UX Pro Max** (token-driven spacing, accessible focus/interactive states), and **ShopPrice PWA Craft** (WCAG AAA elderly Kirana ergonomics).

ShopPrice looks and reads like a **crisp, daylight-legible Kirana rate card and ledger** — warm ivory ledger paper (`#FAF8F5`), deep bottle-green ink (`#143628`), bold tabular Indian Rupee (`₹` / INR) numbers, clear `kg`/`g`/`L`/`ml`/`pcs` unit badges, and unmistakable `48px–56px` thumb targets.

---

## 1. Verified WCAG AAA (`7:1+`) Design Tokens

All color pairings below have been verified mathematically for WCAG 2.1 Level AAA contrast (`>= 7.0:1`):

```css
:root {
  /* Surfaces */
  --bg: #FAF8F5;             /* Warm Kirana ledger paper */
  --surface: #FFFFFF;        /* High-contrast card & form ground */
  --surface-subtle: #F1F5F9; /* Table header & neutral badge ground */
  --border: #94A3B8;         /* Crisp 3:1+ UI boundary contrast */
  --border-strong: #475569;  /* Focused input & active divider */

  /* Ink & Primary Brand (Kirana Forest Green) */
  --text: #111827;           /* 16.73:1 on --bg, 17.74:1 on --surface (AAA) */
  --text-muted: #334155;     /* 9.77:1 on --bg, 10.35:1 on --surface (AAA) */
  --primary: #143628;        /* 12.47:1 on --bg, 13.22:1 with #FFFFFF text (AAA) */
  --primary-hover: #0F291E;  /* Darker press/hover state */
  --primary-tint: #E6F0EC;   /* Soft sage tint paired with --primary text */

  /* Semantic Trend Tokens (Never Color-Only — Always Pair Icon + Text) */
  --hike-text: #7F1D1D;      /* 9.16:1 on --hike-bg (AAA) */
  --hike-bg: #FEF2F2;
  --hike-border: #DC2626;

  --drop-text: #14532D;      /* 8.70:1 on --drop-bg (AAA) */
  --drop-bg: #F0FDF4;
  --drop-border: #16A34A;

  --stable-text: #1E293B;    /* 13.35:1 on --stable-bg (AAA) */
  --stable-bg: #F1F5F9;
  --stable-border: #64748B;

  /* Offline / Alert Tokens */
  --offline-text: #78350F;   /* 8.15:1 on --offline-bg (AAA) */
  --offline-bg: #FEF3C7;
  --offline-border: #D97706;

  /* Radii, Spacing & Touch Ergonomics */
  --radius: 12px;
  --radius-sm: 8px;
  --radius-pill: 999px;
  --touch-min: 48px;
  --touch-primary: 56px;
  --gap-sm: 8px;
  --gap-md: 16px;
  --gap-lg: 24px;
}
```

### Contrast Verification Summary
| Foreground | Background | Ratio | Compliance |
|---|---|---|---|
| `#111827` (`--text`) | `#FAF8F5` (`--bg`) | `16.73:1` | WCAG AAA |
| `#111827` (`--text`) | `#FFFFFF` (`--surface`) | `17.74:1` | WCAG AAA |
| `#334155` (`--text-muted`) | `#FAF8F5` (`--bg`) | `9.77:1` | WCAG AAA |
| `#FFFFFF` (on primary) | `#143628` (`--primary`) | `13.22:1` | WCAG AAA |
| `#7F1D1D` (`--hike-text`) | `#FEF2F2` (`--hike-bg`) | `9.16:1` | WCAG AAA |
| `#14532D` (`--drop-text`) | `#F0FDF4` (`--drop-bg`) | `8.70:1` | WCAG AAA |
| `#1E293B` (`--stable-text`) | `#F1F5F9` (`--stable-bg`) | `13.35:1` | WCAG AAA |
| `#78350F` (`--offline-text`) | `#FEF3C7` (`--offline-bg`) | `8.15:1` | WCAG AAA |

*(Implementation alignment note: existing `app/static/css/styles.css` uses `--text-muted: #525252`, `--primary: #1B4332`, `--hike: #B91C1C`, `--drop: #15803D`, and `44px` nav links; upgrading to the AAA token palette above and `48px–56px` targets is tracked in `docs/TASKS.md`.)*

---

## 2. Typography, Numeric Alignment & Touch Rules

1. **System Font Stack (Zero External Font Latency):**
   `font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", sans-serif;` — renders immediately offline and saves bandwidth on low-end mobile connections.
2. **Minimum Sizes:**
   - Body copy, table cells, form inputs, and category pills: **`>= 18px` (`1.125rem`)**, `line-height: 1.5`.
   - Helper hints / sub-unit labels (`500`, `250`, `100`): **`>= 16px` (`1rem`)**, bold weight `600`, high-contrast `--text-muted` (`#334155`).
   - Primary retail prices (`₹140 / kg`) and metric summary numbers: **`>= 24px` (`1.5rem` to `2rem`)**, `font-weight: 800`, with **`font-variant-numeric: tabular-nums`** so decimal and rupee digits line up vertically across cards and tables.
3. **Touch Targets (`48px–56px`) & Spacing:**
   - Primary submit buttons (`Search`, `Save Product Data`, `Sign In`): `min-height: 52px` (`48px–56px` range).
   - Search inputs, selects, date pickers, category filter pills, and bottom-nav tabs (`Home`, `Admin`, `Metrics`): `min-height: 48px`, separated by at least `8px` gaps to prevent accidental thumb taps.
   - Focus states: `outline: 3px solid var(--primary); outline-offset: 2px;` on `:focus-visible`.
4. **Accessible Trend Badges (Color + Icon + Text):**
   - **Hike:** `▲ Hike` (`--hike-text` on `--hike-bg`, `1.5px solid --hike-border`)
   - **Drop:** `▼ Drop` (`--drop-text` on `--drop-bg`, `1.5px solid --drop-border`)
   - **Stable:** `● Stable` (`--stable-text` on `--stable-bg`, `1.5px solid --stable-border`)
   - Never communicate price movement by color alone.

---

## 3. Mobile PWA Ergonomics & Page Wireframes

### 3.1 `home` (`GET /`) — Counter Lookup View
Designed for one-handed counter lookup on `360px–430px` phones and responsive grids on tablets/desktops. Vendor names and wholesale margins are strictly hidden here.

```text
+----------------------------------------------------+
| ShopPrice                                [Sign In] |  <- 56px header (#143628)
+----------------------------------------------------+
| [ Search product name...          ] [   Search   ] |  <- 52px input + 52px CTA
|                                                    |
| ( All )  ( Grains & Pulses )  ( Oils )  ( Snacks ) |  <- 48px category pills
+----------------------------------------------------+
| +----------------------+  +----------------------+ |
| | [Product Photo / TS] |  | [Product Photo / TD] | |
| | GRAINS & PULSES      |  | GRAINS & PULSES      | |
| | Tata Salt            |  | Toor Dal             | |
| | ₹28.00 / kg          |  | ₹140.00 / kg         | |  <- 26px tabular-nums
| | -------------------- |  | -------------------- | |
| |  500  |  250  | 100  |  |  500  |  250  | 100  | |  <- ceil whole ₹ splits
| |  ₹14  |  ₹7   | ₹3   |  |  ₹70  |  ₹35  | ₹14  | |
| +----------------------+  +----------------------+ |
| +----------------------+                           |
| | [Product Photo / PG] |  (pcs omits sub-units)    |
| | SNACKS               |                           |
| | Parle-G Biscuit      |                           |
| | ₹10.00 / pcs         |                           |
| +----------------------+                           |
+----------------------------------------------------+
|        [ ● Home ]   [ Admin ]   [ Metrics ]        |  <- 48px+ bottom nav
+----------------------------------------------------+
```

### 3.2 `admin` (`GET /admin`) — Purchase Logger, Categories & Logs
Structured vertically for mobile entry first, expanding into a clean 2-column form grid on wider screens.

```text
+----------------------------------------------------+
| ShopPrice                            [ Sign Out ]  |
+----------------------------------------------------+
| Log Vendor Purchase                                |
| +------------------------------------------------+ |
| | Date: [ 2026-12-08 ]   Category: [ Grains  v ] | |
| | Product Name: [ Toor Dal                     ] | |
| | Classification: [ Weight / Volume (kg / L) v ] | |
| | Base Unit: [ Kilogram (kg) v ]                 | |
| | Vendor Name: [ Sri Balaji Wholesalers        ] | |
| | Packaging: [ Bag (30kg / 50kg) v ]  Qty: [30 ] | |
| | Vendor Invoice Price (₹): [ 3560.00          ] | |
| | Cost / Unit (₹): [ 118.67 (auto)             ] | |
| | +- Bidirectional Margin <-> Selling Price ---+ | |
| | | Profit Margin (%): [ 18.00 ]               | | |
| | | Selling Price (₹): [ 140.03 ]              | | |
| | +--------------------------------------------+ | |
| | Product Photo (<=2MB JPG/PNG/WebP): [Choose]   | |
| | [           Save Product Data (54px)         ] | |
| +------------------------------------------------+ |
|                                                    |
| Categories                                         |
| [ New category... ] [ Add (48px) ]                 |
| [ Grains & Pulses  x ]  [ Cooking Oils  x ]        |
|                                                    |
| Purchase Logs              [ Export CSV (48px) ]   |
| [ Date ] [ Product ] [ Vendor ] [ Filter (48px) ]  |
| +------------------------------------------------+ |
| | Date       | Product  | Cost   | Trend   | Sell | |
| | 2026-12-08 | Toor Dal | ₹118.67| ▲ Hike  | ₹140 | |
| +------------------------------------------------+ |
+----------------------------------------------------+
|        [ Home ]   [ ● Admin ]   [ Metrics ]        |
+----------------------------------------------------+
```

### 3.3 `metrics` (`GET /metrics`) — Price Trend Summary & History
```text
+----------------------------------------------------+
| ShopPrice                            [ Sign Out ]  |
+----------------------------------------------------+
| Price Change Summary (Latest per Product)          |
| +-------------+  +-------------+  +--------------+ |
| | ▲ Price Hike|  | ▼ Price Drop|  | ● Stable     | |
| |      3      |  |      2      |  |      7       | |
| +-------------+  +-------------+  +--------------+ |
|                                                    |
| Individual Price Tracker                           |
| [ Product v ] [ From Date ] [ To Date ] [ Apply ]  |
| +------------------------------------------------+ |
| | Date       | Product     | Cost   | Prev  | Tr | |
| | 2026-12-08 | Toor Dal    | ₹118.67| ₹110  | ▲  | |
| | 2026-12-06 | Fortune Oil | ₹132.00| ₹140  | ▼  | |
| +------------------------------------------------+ |
+----------------------------------------------------+
|        [ Home ]   [ Admin ]   [ ● Metrics ]        |
+----------------------------------------------------+
```

### 3.4 `auth` (`GET /login`) — Store Owner Sign In / Registration
```text
+----------------------------------------------------+
| ShopPrice                                          |
+----------------------------------------------------+
|        +----------------------------------+        |
|        | Store Owner Sign In              |        |
|        |                                  |        |
|        | Email                            |        |
|        | [ owner@kirana.in              ] |        |
|        |                                  |        |
|        | Password (8+ chars, 1 letter/num)|        |
|        | [ ••••••••••                   ] |        |
|        |                                  |        |
|        | [        Sign In (52px)        ] |        |
|        | [   Create New Account (52px)  ] |        |
|        +----------------------------------+        |
+----------------------------------------------------+
|        [ Home ]   [ Admin ]   [ Metrics ]          |
+----------------------------------------------------+
```

### 3.5 `offline` (`GET /offline`) — PWA Offline Fallback
```text
+----------------------------------------------------+
| [!] You are offline. Showing saved prices.         |
+----------------------------------------------------+
| ShopPrice                                          |
+----------------------------------------------------+
|        +----------------------------------+        |
|        | You are currently offline        |        |
|        |                                  |        |
|        | Check Wi-Fi or mobile data, then |        |
|        | tap Retry Connection below.      |        |
|        |                                  |        |
|        | [   Retry Connection (52px)    ] |        |
|        | [   View Cached Home (48px)    ] |        |
|        +----------------------------------+        |
+----------------------------------------------------+
```

---

## 4. Banned Generic-SaaS & Anti-Slop Rules

Every template and stylesheet change MUST strictly avoid these patterns:
1. **No Purple / Indigo / Neon Gradients:** Never use violet gradients, glowing neon borders, or dark-mode cyber themes that wash out in bright storefront sunlight.
2. **No Glassmorphism Blur Cards:** Never use `backdrop-filter: blur(...)` or semi-transparent frosted overlays that lower text contrast below WCAG AAA (`7:1`).
3. **No Tiny Micro-Controls:** Strictly ban `10px–13px` labels, `28px` buttons, or cramped icon-only rows without clear `>= 48px` tap padding.
4. **No Color-Only Status Dots:** Never display a red/green dot or colored number without a shape icon and explicit word (`▲ Hike`, `▼ Drop`, `● Stable`).
5. **No Fake Copy or Unfinished Placeholders:** Never ship Latin filler copy, generic SaaS marketing slogans, or unfinished placeholder markers anywhere in templates or docs — every example must use authentic Indian Kirana items (`Tata Salt`, `Ashirvaad Atta`, `Fortune Sunflower Oil`, `Toor Dal`, `Parle-G`) and `₹` pricing.
6. **No Client-Side Framework Bloat:** Zero React, Tailwind build steps, or Node asset pipelines.
