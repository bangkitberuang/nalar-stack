---
version: 1.1
name: NALAR-Development-Hub
references:
  - VoltAgent/awesome-design-md: linear.app
  - VoltAgent/awesome-design-md: voltagent
  - VoltAgent/awesome-design-md: supabase
  - VoltAgent/awesome-design-md: vercel
description: >
  Engineering Operations & Release Console for NALAR Ecosystem (/development).
  Synthesizes Linear obsidian hairline precision (#090c0b / #101412),
  VoltAgent & Supabase emerald brand accent (#2fd6a1 dark / #047857 light),
  Vercel crisp paper light polarity (#f5f7f6 / #ffffff),
  and a solid six-hue lifecycle spectrum with semantic activity tags and zero decorative gradients.
---

# Design System: NALAR Development Hub

## 1. Visual Philosophy & Atmosphere
- **Direction:** Architectural Engineering Operations & Observability Console (`Cockpit Dense: 8/10`, `Variance: 6/10`, `Motion: 4/10`).
- **Dark Polarity (Default OS Dark):** Deep obsidian canvas (`#090c0b`), layered charcoal-slate surfaces (`#101412`, `#151b18`), solid stage-tinted column rails, and `1px` structural hairlines (`#232d28`) instead of neon drop-shadow glows.
- **Light Polarity (Default OS Light):** Cool architectural paper canvas (`#f5f7f6`), crisp `#ffffff` cards popping cleanly off stage-tinted column rails, and `1px` structural borders (`#dce2df`).
- **Two Orthogonal Color Channels (Zero Decorative Rainbow):**
  1. **Lifecycle Stage Spectrum (Column Rails, Headers, Pipeline Bar & Stage Badges):** Violet `Brainstorm`, Rose-Magenta `Desain UI`, Blue `Development`, Amber `Testing`, Emerald `Production`, Crimson `Issue`. Uses solid surface tokens (`--st-*-rail`, `--st-*-soft`, `--st-*-line`, `--st-*`) with zero `linear-gradient` or `radial-gradient` washes.
  2. **Activity & Health Semantics (Inside Cards, Matrix & Timeline):** Crisp `#ffffff` / `#101412` cards keep neutral surfaces so internal badges carry independent meaning: `200 OK` / `Fitur` in Emerald, `Perbaikan` / `Keamanan` / `DNS` in Amber, `HTTP 5xx` / `SSL` / `Bug` in Crimson, `Agent Run` / domain link in Cyan, `Ide` in Violet, and `Refactor` / `Commit` in Blue. Left accent stripe (`3px solid var(--red)`) is reserved strictly for `.app-card.has-error`.

## 2. Color Tokens (`light-dark()`)
| Role | Token | Light Mode | Dark Mode | Usage |
| :--- | :--- | :--- | :--- | :--- |
| Canvas | `--bg` | `#f5f7f6` | `#090c0b` | Primary page canvas |
| Surface 1 | `--surface-1` | `#ffffff` | `#101412` | Kanban cards, telemetry cells, table/feed panels, dialogs |
| Surface 2 | `--surface-2` | `#f1f4f2` | `#151b18` | Segmented nav track, metadata boxes, hover rows |
| Ops Header | `--ops-bg` | `#f1f6f4` | `#0d1411` | Operations strip header & dialog/table headers |
| Border | `--line` | `#dce2df` | `#232d28` | `1px` structural borders |
| Primary Ink | `--ink` | `#101413` | `#f2f5f3` | Headings, app names, primary tabular metrics |
| Secondary Ink | `--ink-2` | `#3f4844` | `#a7b4ad` | Descriptions, body copy, navigation links |
| Muted Ink | `--ink-3` | `#525d58` | `#8c9992` | Timestamps & metadata (`>= 5.26:1` WCAG AA across all tinted surfaces) |
| Primary Accent | `--accent` | `#047857` | `#2fd6a1` | Primary CTA (`5.48:1` light / `9.83:1` dark), active view tab, brand scope |
| Stage: Brainstorm | `--st-brainstorm` | `#5b21b6` | `#c4b5fd` | Violet column rail (`#f6f3ff` / `#13111c`), header (`#ece5fe` / `#1d1730`), pill |
| Stage: Desain UI | `--st-ui` | `#9d174d` | `#f9a8d4` | Rose column rail (`#fdf2f7` / `#1b1117`), header (`#fce4ef` / `#2a1521`), pill |
| Stage: Development | `--st-dev` | `#1e40af` | `#93c5fd` | Blue column rail (`#f0f6ff` / `#0f1622`), header (`#e2ecff` / `#152238`), pill |
| Stage: Testing | `--st-test` | `#92400e` | `#fcd34d` | Amber column rail (`#fef9ec` / `#1a160d`), header (`#fdefd0` / `#29200e`), pill |
| Stage: Production | `--st-prod` | `#065f46` | `#6ee7b7` | Emerald column rail (`#eefaf3` / `#0d1914`), header (`#dbf5e8` / `#11281e`), pill |
| Stage: Issue | `--st-issue` | `#9f1239` | `#fda4af` | Crimson column rail (`#fef2f3` / `#1c1113`), header (`#fde2e5` / `#2c1519`), pill |
| Healthy (`200`) | `--ok` | `#166534` | `#4ade80` | Live HTTP 200 & `Fitur` / `Rilis` tags |
| Warning (`DNS`/Fix) | `--amber` | `#92400e` | `#fbbf24` | DNS notice & `Perbaikan` / `Keamanan` tags |
| Error (`502/SSL`) | `--red` | `#991b1b` | `#fca5a5` | Live incident ribbon, failing endpoints, `.has-error` card border |
| Info (`T3`/Domain) | `--cyan` | `#075985` | `#7dd3fc` | `Agent Run` tag & live domain link chips |

## 3. Typography
- **Primary UI Sans:** `'IBM Plex Sans', ui-sans-serif, system-ui, -apple-system, sans-serif` — weights restricted to `400`, `500`, `600`.
- **Technical Mono:** `'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace` — used strictly for slugs, repository paths, HTTP status codes, timestamps, commit counts, and run telemetry (`font-variant-numeric: tabular-nums`).
- **Banned Typography:** No `Inter`, no weights above `600`, no decorative all-caps eyebrow labels, no emoji icons.

## 4. Spacing, Shape & Component Rules
- **Spacing Scale (`U18`):** Strictly `0, 2px, 4px, 6px, 8px, 10px, 12px, 14px, 16px, 20px, 24px, 32px, 40px, 48px, 64px`.
- **Border Radii:** `6px` small chips/kbd, `8px` buttons/inputs/pills, `10px` cards/surfaces/columns, `12px` modal dialogs, `9999px` status dots & ecosystem capsule badge.
- **Panoramic 6-Column Grid:**
  - Desktop `>= 1280px`: `grid-template-columns: repeat(6, minmax(0, 1fr))` — all 6 workflow columns visible side-by-side without horizontal clipping.
  - Tablet `821px–1279px`: Horizontal scrolling column rail (`minmax(248px, 1fr)`).
  - Mobile `<= 820px`: Single-column vertical stack with `48px` sticky frosted bottom navigation bar.
- **Figure-Ground Card Discipline:** One container per card (`--surface-1`) resting on tinted `--stage-rail` column rails (`border-top: 3px solid var(--stage)`). No nested card-in-card boxes, no background blur blobs, and no universal left card stripes.

## 5. Mandatory Interaction States & Accessibility
1. **Loading:** Stage-colored skeletal columns rendered while `api/board` loads (respects `prefers-reduced-motion: reduce`).
2. **Empty:** Explanatory filter empty state with one-click reset button restoring query, filter, and stage.
3. **Error:** Inline banner naming the error cause with one-click retry (`Coba Lagi`); modal errors state what failed and next recovery action.
4. **Success / Normal:** Immediate telemetry update in hairline strip, incident triage ribbon, and board columns.
- **Modals:** Native `<dialog closedby="any">` + `overscroll-behavior: contain` on `dialog:modal`, `dialog::backdrop`, and `.dlg-body`, with `html:has(dialog:modal) { overflow: hidden; scrollbar-gutter: stable; }`.
- **Theme Switcher:** `:root` declares `color-scheme: light dark;` base, driven by `<meta name="color-scheme">` and `localStorage` FOUC script.
- **Ecosystem Footer (`SOP-03`):** 3-part bottom bar with NALAR mark + version, ecosystem links, and `[BANGKIT] Beruang Ecosystem` emerald capsule badge.
