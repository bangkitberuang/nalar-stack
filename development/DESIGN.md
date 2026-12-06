---
version: 1.0
name: NALAR-Development-Hub
references:
  - VoltAgent/awesome-design-md: linear.app
  - VoltAgent/awesome-design-md: voltagent
  - VoltAgent/awesome-design-md: supabase
  - VoltAgent/awesome-design-md: vercel
description: >
  Engineering Operations & Release Console for NALAR Ecosystem (/development).
  Synthesizes Linear obsidian hairline precision (#090b0a / #101412),
  VoltAgent & Supabase single electric-emerald accent (#2fd6a1 dark / #059669 light),
  and Vercel architectural white paper light polarity (#fafafa / #ffffff).
---

# Design System: NALAR Development Hub

## 1. Visual Philosophy & Atmosphere
- **Direction:** Architectural Engineering Operations & Observability Console (`Cockpit Dense: 8/10`, `Variance: 6/10`, `Motion: 5/10`).
- **Dark Polarity (Default OS Dark):** Deep obsidian canvas (`#090b0a`), layered charcoal-slate panels (`#101412`, `#151a17`), subtle `1px` structural hairlines (`#232c27`), and top-edge inner sheen instead of heavy drop shadows.
- **Light Polarity (Default OS Light):** Clean paper canvas (`#fafafa`), crisp `#ffffff` surfaces, `1px` architectural borders (`#e2e5e3`), and restrained elevation (`0 1px 2px rgba(0, 0, 0, 0.05)`).
- **Single Chromatic Accent:** Electric Emerald (`#2fd6a1` dark / `#059669` light) reserved strictly for primary CTAs, active workflow selection, and live progression cues — zero decorative gradients, neon blurs, or multi-hue rainbow pills.

## 2. Color Tokens (`light-dark()`)
| Role | Token | Light Mode | Dark Mode | Usage |
| :--- | :--- | :--- | :--- | :--- |
| Canvas | `--bg` | `#fafafa` | `#090b0a` | Primary page canvas |
| Surface 1 | `--surface-1` | `#ffffff` | `#101412` | Sticky header, telemetry strip, Kanban cards, dialogs |
| Surface 2 | `--surface-2` | `#f4f5f4` | `#151a17` | Column rails, command search input, metadata cells |
| Surface 3 | `--surface-3` | `#ebebea` | `#1c231f` | Interactive hover & pressed states |
| Border | `--line` | `#e2e5e3` | `#232c27` | 1px structural borders |
| Border Soft | `--line-soft` | `#ededec` | `#19201c` | Internal row dividers & cell hairlines |
| Primary Ink | `--ink` | `#111413` | `#f2f5f3` | Headings, app names, tabular metrics |
| Secondary Ink | `--ink-2` | `#4a524e` | `#9ca9a2` | Descriptions, body copy, navigation links |
| Muted Ink | `--ink-3` | `#6e7772` | `#6d7b74` | Subtle timestamps, inactive column metadata |
| Primary Accent | `--accent` | `#059669` | `#2fd6a1` | Primary action, active nav/stage, progress |
| Healthy (`200`) | `--ok` | `#15803d` | `#3ecf8e` | Production healthy indicator |
| Warning (`DNS`/Test) | `--amber` | `#a16207` | `#fbbf24` | Testing stage, DNS unconfigured notice |
| Error (`502/SSL`) | `--red` | `#b42318` | `#f87171` | Live incident triage, failing endpoints, error stripe |
| Info (`T3`/Agent) | `--cyan` | `#0369a1` | `#38bdf8` | T3 agent activity & brainstorm indicator |

## 3. Typography
- **Primary UI Sans:** `'IBM Plex Sans', ui-sans-serif, system-ui, -apple-system, sans-serif` — neutral, engineered legibility; weights restricted to `400`, `500`, `600`.
- **Technical Mono:** `'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace` — used strictly for slugs, repository paths, HTTP status codes, timestamps, commit counts, and run telemetry (`font-variant-numeric: tabular-nums`).
- **Banned Typography:** No `Inter`, no weights above `600`, no `<b>` bold tags in dynamic JS strings, no decorative all-caps eyebrow labels.

## 4. Spacing, Shape & Component Rules
- **Spacing Scale (`U18`):** Strictly `0, 2px, 4px, 6px, 8px, 10px, 12px, 14px, 16px, 20px, 24px, 32px, 40px, 48px, 64px`.
- **Border Radii:** `6px` small chips/kbd, `8px` buttons/inputs/pills, `10px` cards/surfaces/columns, `12px` modal dialogs, `9999px` status dots & ecosystem capsule badge.
- **Panoramic 6-Column Grid:**
  - Desktop `>= 1280px`: `grid-template-columns: repeat(6, minmax(0, 1fr))` — all 6 workflow columns (`Brainstorm`, `Desain UI`, `Development`, `Testing`, `Production`, `Issue / Error`) visible side-by-side without horizontal clipping.
  - Tablet `768px–1279px`: Horizontal scrolling column rail (`minmax(232px, 1fr)`).
  - Mobile `< 768px`: Single-column vertical stack with `48px` sticky bottom action bar.
- **Flat Card Discipline:** Maximum one container per card — no nested box inside `.app-card`; latest commit/agent updates sit below a `1px` `border-top` hairline divider; errors use a `2px solid var(--red)` left accent border.

## 5. Mandatory Interaction States & Accessibility
1. **Loading:** Shimmering skeletal columns rendered while `api/board` loads (respects `prefers-reduced-motion: reduce`).
2. **Empty:** Explanatory filter empty state with one-click reset button restoring query, filter, and stage.
3. **Error:** Inline banner naming the error cause with one-click retry (`Coba Lagi`); modal errors state what failed and next recovery action.
4. **Success / Normal:** Immediate telemetry update in hairline strip, incident triage ribbon, and board columns.
- **Modals:** Native `<dialog closedby="any">` + `overscroll-behavior: contain` on `dialog:modal`, `dialog::backdrop`, and `.dlg-body`, with `html:has(dialog:modal) { overflow: hidden; scrollbar-gutter: stable; }`.
- **Theme Switcher:** `:root` declares `color-scheme: light dark;` base, driven by `<meta name="color-scheme">` and `localStorage` FOUC script.
- **Ecosystem Footer (`SOP-03`):** 3-part bottom bar with NALAR mark + version, ecosystem links, and `[BANGKIT] Beruang Ecosystem` pill badge.
