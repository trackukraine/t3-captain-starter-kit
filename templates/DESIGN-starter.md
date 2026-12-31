---
version: alpha
name: Starter Workspace Design System
description: High-contrast starter design system contract with light and dark tokens, WCAG AA verified component pairs, and anti-slop UI guardrails.
---

# Starter workspace design system

## Overview

A legible starter design contract for web apps, documentation sites, and internal tools. Copy this file to `DESIGN.md` at your repository root, customize the tokens for your product, and validate edits with `npx -y @google/design.md lint DESIGN.md`.

## Colors

Warm neutral grounds in light mode, deep slate surfaces in dark mode, high-contrast primary accents for both themes, and semantic status pairs checked for WCAG AA contrast.

```yaml
colors:
  primary: "#1d4ed8"
  on-primary: "#ffffff"
  primary-dark: "#60a5fa"
  on-primary-dark: "#0b0f17"
  secondary: "#0f172a"
  on-secondary: "#f8fafc"
  error: "#b91c1c"
  on-error: "#ffffff"
  error-dark: "#f87171"
  on-error-dark: "#0b0f17"
  light:
    background: "#fafaf9"
    surface: "#ffffff"
    surface-2: "#f4f4f2"
    on-surface: "#111827"
    on-surface-soft: "#374151"
    muted: "#52525b"
    accent-bg: "#eff6ff"
    ok-fg: "#166534"
    ok-bg: "#f0fdf4"
    warn-fg: "#854d0e"
    warn-bg: "#fefce8"
    err-fg: "#991b1b"
    err-bg: "#fef2f2"
  dark:
    background: "#0b0f17"
    surface: "#121824"
    surface-2: "#1b2333"
    on-surface: "#f8fafc"
    on-surface-soft: "#cbd5e1"
    muted: "#94a3b8"
    accent-bg: "#172554"
    ok-fg: "#4ade80"
    ok-bg: "#052e16"
    warn-fg: "#facc15"
    warn-bg: "#422006"
    err-fg: "#fca5a5"
    err-bg: "#450a0a"
```

## Typography

Use at most two font families with a system fallback stack (`tabular-nums` for numeric columns instead of adding a third monospace font unless displaying code). Keep body prose `<= 65ch`, sentence-case UI labels, and no text below `13px` above the fold.

```yaml
typography:
  display-hero:
    fontFamily: "Inter, system-ui, -apple-system, sans-serif"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: "Inter, system-ui, -apple-system, sans-serif"
    fontSize: 24px
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: -0.015em
  headline-md:
    fontFamily: "Inter, system-ui, -apple-system, sans-serif"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 1.28
  body-lg:
    fontFamily: "Inter, system-ui, -apple-system, sans-serif"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.6
  body-md:
    fontFamily: "Inter, system-ui, -apple-system, sans-serif"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.55
  label-md:
    fontFamily: "Inter, system-ui, -apple-system, sans-serif"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 1.35
  label-sm:
    fontFamily: "Inter, system-ui, -apple-system, sans-serif"
    fontSize: 13px
    fontWeight: 600
    lineHeight: 1.3
    fontFeature: '"tnum"'
```

## Layout

Align desktop pages inside a `1200px` maximum container with `24px-32px` side gutters. Mobile viewports (`<= 760px`) use `16px` horizontal padding, `>= 44px` tap targets on buttons (`13px` vertical padding + `18.9px` line height = `44.9px`), and zero horizontal overflow (`scrollWidth <= innerWidth`).

```yaml
spacing:
  xs: 4px
  sm: 8px
  button-y: 13px
  md: 16px
  lg: 24px
  xl: 32px
  2xl: 48px
  container-max: 1200px
```

## Shapes

Use concentric border radii (`outerRadius = innerRadius + padding` for tight nesting) and subtle `1px` borders instead of nested card-in-card outlines.

```yaml
rounded:
  none: 0px
  sm: 6px
  md: 8px
  lg: 12px
  xl: 16px
  full: 999px
```

## Components

Every component foreground/background text pair clears WCAG AA (`>= 4.5:1`), filled primary and danger buttons clear `>= 3:1` against their canvas in both light and dark modes, and secondary surface buttons pair with a `>= 3:1` visible border on their canvas. Buttons declare `touch-action: manipulation`.

```yaml
components:
  button-primary-light:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.label-md}"
    rounded: "{rounded.md}"
    padding: "{spacing.button-y}"
  button-primary-dark:
    backgroundColor: "{colors.primary-dark}"
    textColor: "{colors.on-primary-dark}"
    typography: "{typography.label-md}"
    rounded: "{rounded.md}"
    padding: "{spacing.button-y}"
  button-secondary-light:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.on-surface}"
    typography: "{typography.label-md}"
    rounded: "{rounded.md}"
    padding: "{spacing.button-y}"
  button-secondary-dark:
    backgroundColor: "{colors.dark.surface-2}"
    textColor: "{colors.dark.on-surface}"
    typography: "{typography.label-md}"
    rounded: "{rounded.md}"
    padding: "{spacing.button-y}"
  button-danger-light:
    backgroundColor: "{colors.error}"
    textColor: "{colors.on-error}"
    typography: "{typography.label-md}"
    rounded: "{rounded.md}"
    padding: "{spacing.button-y}"
  button-danger-dark:
    backgroundColor: "{colors.error-dark}"
    textColor: "{colors.on-error-dark}"
    typography: "{typography.label-md}"
    rounded: "{rounded.md}"
    padding: "{spacing.button-y}"
  page-canvas-light:
    backgroundColor: "{colors.light.background}"
    textColor: "{colors.light.on-surface}"
    typography: "{typography.body-lg}"
  page-canvas-dark:
    backgroundColor: "{colors.dark.background}"
    textColor: "{colors.dark.on-surface}"
    typography: "{typography.body-lg}"
  card-light:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.on-surface-soft}"
    typography: "{typography.body-md}"
    rounded: "{rounded.lg}"
    padding: "{spacing.md}"
  card-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.on-surface-soft}"
    typography: "{typography.body-md}"
    rounded: "{rounded.lg}"
    padding: "{spacing.md}"
  badge-ok-light:
    backgroundColor: "{colors.light.ok-bg}"
    textColor: "{colors.light.ok-fg}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.sm}"
    padding: "{spacing.xs}"
  badge-warn-light:
    backgroundColor: "{colors.light.warn-bg}"
    textColor: "{colors.light.warn-fg}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.sm}"
    padding: "{spacing.xs}"
  badge-err-light:
    backgroundColor: "{colors.light.err-bg}"
    textColor: "{colors.light.err-fg}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.sm}"
    padding: "{spacing.xs}"
  badge-ok-dark:
    backgroundColor: "{colors.dark.ok-bg}"
    textColor: "{colors.dark.ok-fg}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.sm}"
    padding: "{spacing.xs}"
  badge-warn-dark:
    backgroundColor: "{colors.dark.warn-bg}"
    textColor: "{colors.dark.warn-fg}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.sm}"
    padding: "{spacing.xs}"
  badge-err-dark:
    backgroundColor: "{colors.dark.err-bg}"
    textColor: "{colors.dark.err-fg}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.sm}"
    padding: "{spacing.xs}"
  surface-subtle-light:
    backgroundColor: "{colors.light.surface-2}"
    textColor: "{colors.light.muted}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.md}"
    padding: "{spacing.sm}"
  surface-subtle-dark:
    backgroundColor: "{colors.dark.surface-2}"
    textColor: "{colors.dark.muted}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.md}"
    padding: "{spacing.sm}"
  accent-pill-light:
    backgroundColor: "{colors.light.accent-bg}"
    textColor: "{colors.primary}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.full}"
    padding: "{spacing.xs}"
  accent-pill-dark:
    backgroundColor: "{colors.dark.accent-bg}"
    textColor: "{colors.primary-dark}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.full}"
    padding: "{spacing.xs}"
```

## Do's and Don'ts

**Do:**
- Open workspaces and docs directly into real content with clear scrolled header separation.
- Use compositor-only transitions (`transform`, `opacity`, `140ms-240ms`, `cubic-bezier(0.22, 1, 0.36, 1)`) and honor `@media (prefers-reduced-motion: reduce)`.
- Pair status colors with text, icons, or patterns so colorblind users never lose meaning.
- Add `touch-action: manipulation` on buttons and `touch-action: pan-y` on interactive charts.

**Don't:**
- Do not add `ALL CAPS` eyebrow kickers above headings, decorative non-interactive chips, `01`/`02` heading prefixes, or nested card-in-card cages.
- Do not use `transition: all`, layout-reflowing animations (`width`, `height`, `top`, `left`, `padding`), or `backdrop-filter: blur() > 10px`.
- Do not drop body/UI label text below `13px` above the fold.
