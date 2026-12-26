---
name: "Vice Banks — Neon Synthwave Banking"
description: "Dark-first retrowave fintech design system pairing electric magenta, neon cyan, and sunset gold against deep midnight indigo surfaces."
---

## Overview

Vice Banks blends 1980s Miami synthwave atmosphere with modern, high-trust digital banking. Deep midnight-indigo canvases create a calm stage for luminous magenta and cyan accents, while crisp geometric typography and tabular numerals keep balances, transfers, and security cues effortless to scan.

- **Style:** Retro-futuristic dark glassmorphism with subtle neon rim lighting and 3D perspective depth.
- **Audience:** Digital-first savers, creators, and modern banking customers who want speed, clarity, and unmistakable personality.

## Colors

The palette anchors on deep midnight indigo (`#151028`) for dark-mode surfaces, paired with electric magenta (`primary`) for high-priority actions, neon cyan (`secondary`) for secondary actions and live telemetry, and sunset gold (`tertiary`) for highlights and trust badges.

```yaml
colors:
  neon-pink: "#FF2E93"
  neon-cyan: "#00E5FF"
  sunset-gold: "#FFB703"
  success: "#00E676"
  light:
    primary: "#B40063"
    on-primary: "#FFFFFF"
    primary-container: "#E1037D"
    on-primary-container: "#FFFBFF"
    secondary: "#006875"
    on-secondary: "#FFFFFF"
    secondary-container: "#00E3FD"
    on-secondary-container: "#00616D"
    tertiary: "#7A5500"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#996C00"
    on-tertiary-container: "#FFFBFF"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    background: "#FDF7FF"
    on-background: "#1D1830"
    surface: "#FDF7FF"
    surface-container-low: "#F7F1FF"
    surface-container: "#F2EBFF"
    surface-container-high: "#ECE4FF"
    surface-container-highest: "#E7DEFF"
    on-surface: "#1D1830"
    on-surface-variant: "#5A3F48"
    outline: "#8E6F78"
    outline-variant: "#E2BDC7"
  dark:
    primary: "#FFB0C9"
    on-primary: "#640034"
    primary-container: "#FF4799"
    on-primary-container: "#4C0026"
    secondary: "#BDF4FF"
    on-secondary: "#00363D"
    secondary-container: "#00E3FD"
    on-secondary-container: "#00616D"
    tertiary: "#FFBA27"
    on-tertiary: "#422C00"
    tertiary-container: "#BD8700"
    on-tertiary-container: "#302000"
    error: "#FFB4AB"
    on-error: "#690005"
    background: "#151028"
    on-background: "#E7DEFF"
    surface: "#151028"
    surface-container-lowest: "#0F0A22"
    surface-container-low: "#1D1830"
    surface-container: "#211C35"
    surface-container-high: "#2C2640"
    surface-container-highest: "#36314B"
    on-surface: "#E7DEFF"
    on-surface-variant: "#E2BDC7"
    outline: "#A98891"
    outline-variant: "#5A3F48"
```

## Typography

**Alatsi** brings bold geometric presence to display and section headlines. **Instrument Sans** powers navigation, body copy, and interactive labels with clean legibility. **Red Hat Mono** handles financial figures, timestamps, and audio/telemetry readouts with `tabular-nums`.

```yaml
typography:
  display-lg:
    fontFamily: "Alatsi"
    fontSize: 64px
    fontWeight: 400
    lineHeight: 70px
    letterSpacing: -1px
  display-lg-mobile:
    fontFamily: "Alatsi"
    fontSize: 32px
    fontWeight: 400
    lineHeight: 38px
    letterSpacing: -0.5px
  display-md:
    fontFamily: "Alatsi"
    fontSize: 48px
    fontWeight: 400
    lineHeight: 54px
    letterSpacing: -0.5px
  display-md-mobile:
    fontFamily: "Alatsi"
    fontSize: 28px
    fontWeight: 400
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Alatsi"
    fontSize: 36px
    fontWeight: 400
    lineHeight: 42px
    letterSpacing: -0.25px
  headline-lg-mobile:
    fontFamily: "Alatsi"
    fontSize: 24px
    fontWeight: 400
    lineHeight: 30px
    letterSpacing: 0px
  headline-md:
    fontFamily: "Alatsi"
    fontSize: 28px
    fontWeight: 400
    lineHeight: 34px
    letterSpacing: 0px
  title-lg:
    fontFamily: "Instrument Sans"
    fontSize: 22px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: 0px
  title-md:
    fontFamily: "Instrument Sans"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Instrument Sans"
    fontSize: 18px
    fontWeight: 400
    lineHeight: 28px
    letterSpacing: 0px
  body-md:
    fontFamily: "Instrument Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Instrument Sans"
    fontSize: 15px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.25px
  label-md:
    fontFamily: "Instrument Sans"
    fontSize: 13px
    fontWeight: 600
    lineHeight: 18px
    letterSpacing: 0.5px
  label-sm:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.5px
  mono-md:
    fontFamily: "Red Hat Mono"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop landing sections use a **12-column max-width grid** (`max-w-7xl` / `1280px`) with generous breathing room and a strict 4px/8px spacing rhythm. Mobile collapses grids to single-column stacks with `24px` page margins.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 64px
  page-margin: 24px
```

## Elevation & Depth

Depth is conveyed through **tonal surface tiers** (`surface-container-lowest` through `surface-container-highest`), translucent frosted panels (`backdrop-blur-md`), and soft 1px luminous rim borders (`outline-variant`) rather than heavy drop shadows. Interactive 3D cards tilt smoothly in perspective on pointer hover.

## Shapes

Cards and feature panels use generous rounded corners (`16px`–`24px`), while primary action buttons and status pills use full-pill radii (`9999px`) for a sleek, aerodynamic Vice City silhouette.

```yaml
rounded:
  sm: 6px
  DEFAULT: 12px
  md: 16px
  lg: 24px
  xl: 32px
  full: 9999px
```

## Motion & Micro-interaction

Motion is kinetic and atmospheric: 3D perspective tilts, floating parallax layers, and glowing horizon grids run smoothly via GPU-composited `transform` and `opacity` transitions, while honouring `prefers-reduced-motion`.

```yaml
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 450ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0.8, 0.2, 1)
  card-tilt:
    duration: 250ms
    delay: 0ms
    timingFunction: cubic-bezier(0.22, 1, 0.36, 1)
```

## Voice & Content Strategy

- **Tone:** Confident, electric, and reassuring — high-energy Miami aesthetic paired with clear, trustworthy financial language.
- **Capitalisation:** Title Case for primary headlines and navigation links; Sentence case for descriptions and sub-labels.
- **Buttons:** Action-oriented verb phrases (`Open Your Account`, `Explore Smart Cards`, `Play Loop`).

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
