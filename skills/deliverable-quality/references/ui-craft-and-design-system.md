# UI craft, design systems, and visual QA

Standards for shipping legible, fast web interfaces and verifying them visually.

## 1. Design-system contract (`DESIGN.md`)

Keep palette tokens, typography scale, spacing, radii, and component color pairs in `DESIGN.md` at the project root:
- Wire foreground and background pairs under `components:` for automated WCAG AA contrast checks.
- Lint after design edits: `npx -y @google/design.md lint DESIGN.md`
- Diff on release milestones to catch token regressions: `npx -y @google/design.md diff <before> DESIGN.md`

## 2. Fast modern web and static gates

- **Modern web scanner:** Run `npx -y modern-web-guidance@latest legacy-scan` to find legacy DOM, CSS, and event patterns (manual `<dialog>` backdrop listeners, `innerHTML = ''` instead of `replaceChildren()`, IME-unsafe `Enter` keydown handlers, legacy color-scheme toggles).
- **Fast JS/TS linting:** Add `oxlint` (millisecond static checks) alongside typechecking in the dry-run verify script.

## 3. Anti-slop visual craft

Eliminate default AI template clutter:
- **Opening screen:** Workspaces, dashboards, docs, and content sites open straight into real content (no filler `100vh` marketing hero), with clear header separation once scrolled.
- **Typography and scale:** At most 2 font families (use `font-variant-numeric: tabular-nums` instead of a 3rd monospace font unless showing code). At most 3 body size steps (4 max for dense tables). Keep body prose `<= 65ch`, sentence-case UI labels and table headers, zero text below `13px` above the fold, and whole headlines without `<br><em>` italic splits.
- **No decorative clutter:**
  - Start sections with `<h1>`/`<h2>` (no `ALL CAPS` eyebrow kickers above headings).
  - Reserve pill or bordered chips for interactive controls or genuine semantic status indicators (never decorative category tags).
  - No `01`/`02` heading prefixes or fake `"LIVE"`/`"SCROLL"` cues.
  - No button walls (use segmented toggles, tabs, switches, or `<select>` for filter/mode choices; at most 1 primary CTA per section).
  - No nested card-in-card cages (use whitespace, `1px` dividers, or a subtle surface tint).

## 4. Motion, touch, and accessibility

- **Motion:** Brisk ease-out (`140ms-240ms`, `cubic-bezier(0.22, 1, 0.36, 1)`). Never `ease-in`, never `transition: all`, and never animate layout properties (`width`, `height`, `top`, `left`, `padding`). Keep `backdrop-filter: blur() <= 10px`. Prefer `IntersectionObserver` over scroll-loop `getBoundingClientRect()`. Respect `prefers-reduced-motion: reduce`.
- **Touch and pointer:** Add `touch-action: manipulation` on buttons and aim for `>= 44px` mobile tap targets. Use `touch-action: pan-y` plus `ctrlKey`/`metaKey` wheel guards on interactive charts or maps so page scrolling is never trapped. Place mobile controls below visuals and set explicit CSS `aspect-ratio` to keep `CLS < 0.05`.
- **Accessibility:** Pair status colors with text, icons, or SVG patterns so colorblind users never lose meaning. Verify keyboard navigation, visible focus states, and modal focus traps.

## 5. Visual QA before shipping

Run browser checks (Playwright) and inspect actual screenshots:
- Desktop (`1440x900`) opening and scrolled, in both light and dark themes.
- Mobile (`390x844` / `360x740`) opening and scrolled, checking horizontal overflow, sticky-header collisions, and tap-target overlap.
- Spot-check colorblind emulation (Protanopia / Deuteranopia), paint flashing, and the accessibility tree on key screens.
- **Worst-case data stress check** (beyond happy-path fixtures):
  - Long hyphenated/non-Latin strings and long URLs wrap or truncate cleanly without horizontal overflow at `360px`.
  - Empty / zero-result filter and search states render a clear message and reset path with no `NaN` counters or broken layout.
  - Missing optional fields omit empty chrome cleanly (zero `undefined`, `null`, or orphan separators).
  - High-volume lists (`500+` rows or crowded charts) stay responsive with no clipped controls or sticky-header overlap.
  - Narrow touch viewports keep interactive controls at `>= 44px` tap area in both light and dark themes.
