# MoJing UI Design System — Phase 1

This phase introduces a stable foundation without requiring a full-page rewrite.

## Foundations

- Typography: `11 / 12 / 14 / 16 / 20 / 28px`. Product copy defaults to 14px; 11–12px is reserved for metadata and hints.
- Spacing: `4 / 8 / 12 / 16 / 24 / 32px`.
- Radius: `6 / 8 / 12px` plus pill radius for badges and switches.
- Control heights: `28 / 32 / 36 / 40px`.
- State colors: brand, info, success, warning, and danger each have one semantic source in `tokens.css`.
- Motion: fast and medium durations share one easing curve and respect `prefers-reduced-motion`.

## Import order

`main.tsx` loads the files in this order:

1. `tokens.css`
2. `foundations.css`
3. legacy `styles.css`
4. `components.css`

The final component layer deliberately wins over legacy selectors while unmigrated screens continue to use the existing CSS.

## Components

- `Button` and `IconButton`: primary, secondary, ghost, and danger actions with normalized sizes and focus states.
- `Modal`: portal rendering, focus entry and restoration, focus trapping, Escape handling, backdrop behavior, scroll locking, and inert background content.
- `TabList` and `Tab`: semantic tab roles and selected states.
- `FormField`: shared label, hint, required, and error structure.

Phase-one adopters are Settings, Full Text Editor, and Confirm Dialog.

## Migration rules

1. Prefer a semantic token over a raw color, radius, shadow, or spacing value.
2. Do not add new text below 11px. Use 12px for supporting copy and 14px for primary copy.
3. Use one of the four control heights instead of component-specific heights.
4. Use `IconButton` for icon-only actions and always provide an accessible name.
5. Use `Modal` for blocking dialogs; do not add another local Escape or focus-trap implementation.
6. Migrate screen-by-screen. Remove a legacy selector only after every consumer has moved.

## Rollback

From the repository root, run:

```powershell
powershell -ExecutionPolicy Bypass -File .rollback/design-system-phase1-20260813/restore.ps1
```

The snapshot restores all phase-one modified files and removes the newly introduced design-system files.
