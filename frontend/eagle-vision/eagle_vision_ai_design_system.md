---
name: "Eagle Vision AI"
description: "Historical intelligence meets modern enterprise financial fraud investigation — deep obsidian and charcoal surfaces, aged parchment typography, and antique bronze structural accents."
---

## Overview

Eagle Vision AI is an enterprise financial fraud investigation platform built around a disciplined historical intelligence aesthetic. Deep obsidian and charcoal surfaces establish calm, low-glare operational focus for long investigation sessions, while aged parchment, ivory, and antique bronze evoke archival cartography and engraved instruments without sacrificing data legibility.

## Colors

The palette is anchored in deep obsidian (`#08090B`) and charcoal (`#101113`) surfaces, paired with ivory (`#E8E0CF`) and aged parchment (`#D6C7A5`) typography for high contrast without harsh pure-white halation. Antique bronze (`#A88B5A`) serves as the primary structural and interactive accent, complemented by muted teal (`#527D7A`) for analytical highlights, alert red (`#B94B45`) for high-risk fraud states, and success green (`#6E987B`) for verified or cleared states.

```yaml
colors:
  obsidian-black: "#08090B"
  deep-charcoal: "#101113"
  aged-parchment: "#D6C7A5"
  antique-bronze: "#A88B5A"
  muted-teal: "#527D7A"
  ivory: "#E8E0CF"
  alert-red: "#B94B45"
  success-green: "#6E987B"

  surface: "#08090B"
  on-surface: "#E8E0CF"
  on-surface-variant: "#B8AD96"
  surface-container-low: "#101113"
  surface-container: "#16181C"
  surface-container-high: "#1E2127"
  surface-container-highest: "#262A31"

  primary: "#A88B5A"
  on-primary: "#08090B"
  primary-container: "#2D2518"
  on-primary-container: "#E8E0CF"

  secondary: "#527D7A"
  on-secondary: "#020203"
  secondary-container: "#162625"
  on-secondary-container: "#BEEBE7"

  outline: "#3A352C"
  outline-variant: "#25231F"

  error: "#B94B45"
  on-error: "#F1F2F2"
  error-container: "#2E1514"
  on-error-container: "#F2B8B5"

  success: "#6E987B"
  on-success: "#08090B"
  success-container: "#16241B"
  on-success-container: "#B9DEC4"

  warning: "#C6A773"
  on-warning: "#08090B"
  warning-container: "#2B2416"
  on-warning-container: "#F0DEC0"
```

## Typography

Headings use **Cinzel** (with `letter-spacing: 0.15em` uppercase styling for `.ac-logo` brand lockups) to establish an engraved, historical Assassin's Creed-inspired presence. All operational data, tables, form controls, and navigation labels use **Poppins** for crisp geometric legibility at small sizes. Transaction IDs, account hashes, INR currency figures, and timestamps use **Source Code Pro** with tabular numerals.

```yaml
typography:
  display-lg:
    fontFamily: "Cinzel"
    fontSize: 48px
    fontWeight: 700
    lineHeight: 54px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Cinzel"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 38px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Cinzel"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 40px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Cinzel"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: 0px
  headline-sm:
    fontFamily: "Cinzel"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: 0px
  title-md:
    fontFamily: "Poppins"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  title-sm:
    fontFamily: "Poppins"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.1px
  body-md:
    fontFamily: "Poppins"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0.1px
  body-sm:
    fontFamily: "Poppins"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0.15px
  label-lg:
    fontFamily: "Poppins"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0.4px
  label-sm:
    fontFamily: "Poppins"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.6px
  mono-md:
    fontFamily: "Source Code Pro"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.2px
```

## Layout & Spacing

The application uses a persistent collapsible left navigation rail (`260px` expanded, `76px` collapsed) paired with a sticky top command bar (`64px` height) and a fluid 12-column content grid inside the main workspace. Mobile and tablet viewports collapse the sidebar into a slide-over drawer and stack multi-column grids to single or two-column layouts. All spacing follows a strict `4px` base step.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 24px
```

## Elevation & Depth

Depth is conveyed through tonal surface layering (`surface` → `surface-container-low` → `surface-container` → `surface-container-high`) separated by hairline `1px` engraved bronze/charcoal borders (`outline` and `outline-variant`) rather than heavy drop shadows or glowing blobs. Subtle inner corner ticks or thin bronze horizontal dividers mark key analytical panels.

## Shapes

Sharp, architectural corners reflect engraved brass plates and intelligence dossiers. Controls and cards use tight radii (`4px` to `8px`), avoiding pill-heavy consumer styling except for compact status indicators.

```yaml
rounded:
  none: 0px
  sm: 2px
  DEFAULT: 4px
  md: 6px
  lg: 8px
  full: 9999px
```

## Motion & Micro-interaction

Motion is deliberate, crisp, and understated, honoring `prefers-reduced-motion` across all screens. Interactive hover and active states respond in `120ms`, panel drawers and modals enter in `240ms` with smooth deceleration, and the opening particle-assembly / Animus-inspired loading sequence uses controlled `transform` and `opacity` choreography with an always-available Skip Intro control.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 240ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 160ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

Copy is concise, authoritative, and operational—written like a senior financial intelligence briefing. Use sentence case for descriptions and table cells, title case for navigation items and section headings, and uppercase tracked labels (`11px`) for metadata eyebrows and decision badges (`APPROVED`, `UNDER REVIEW`, `BLOCKED`). Currency amounts are formatted in INR (`₹`) with tabular numerals. All prototype datasets are clearly labeled as `SIMULATED INTELLIGENCE DATA (PROTOTYPE)` so they are never mistaken for live production feeds.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Table** → `@components/table.html` — `table-standard`, `table-interactive`, `table-selectable`

## Do's and Don'ts

- **Do** use the supplied `uploads/eagle-vision-ai-logo-60decd.png` verbatim without redrawing, recoloring, or distorting it.
- **Do** maintain strict shell parity (sidebar + top command bar) across all internal dashboard screens.
- **Don't** use excessive gold gradients, neon glow blobs, cartoon graphics, or fantasy RPG UI tropes.
- **Don't** invent fake live backend connections; clearly mark prototype simulation data.
