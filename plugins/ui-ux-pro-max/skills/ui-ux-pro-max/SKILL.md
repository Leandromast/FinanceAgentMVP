---
name: ui-ux-pro-max
description: Codex-adapted web UI/UX design workflow skill for landing pages, dashboards, forms, design systems, responsive layouts, accessibility, and implementation-oriented frontend guidance.
---

# UI/UX Pro Max

Use this skill when the task is primarily about how an interface should look, feel, read, respond, or be structured in code.

## Use this skill for

- Landing pages and marketing pages
- Product dashboards and admin panels
- Forms, tables, charts, and navigation systems
- Design systems, tokens, spacing, and typography decisions
- Responsive layout planning across mobile, tablet, and desktop
- Accessibility, interaction quality, and frontend implementation review
- Component-level frontend guidance in React, Next.js, Vue, Svelte, Tailwind, shadcn/ui, and HTML/CSS

## Skip this skill for

- Backend-only changes
- Database or infrastructure work
- Pure business-logic refactors with no UX impact

## Working mode

1. Start from product intent.
   Identify page type, audience, content density, primary CTA, and the UI risk.
2. Lock the design direction before coding.
   Choose style, layout rhythm, typography hierarchy, color system, and interaction states.
3. Prioritize the basics first.
   Accessibility, responsive behavior, hierarchy, and performance come before visual flourishes.
4. Keep implementation practical.
   Prefer design guidance that can map cleanly to reusable components, tokens, and predictable CSS.

## Core review order

1. Accessibility
   Contrast, keyboard access, visible focus, labels, reduced motion, semantic structure.
2. Touch and interaction
   Tap target size, spacing between actions, feedback on press, sensible loading/error states.
3. Layout and responsiveness
   Mobile-first structure, no horizontal scroll, stable spacing scale, readable line lengths.
4. Typography and color
   Clear hierarchy, semantic tokens, consistent font pairing, contrast-safe theme choices.
5. Motion and feedback
   Meaningful transitions only, transform/opacity over layout-shifting animation.
6. Component and page cohesion
   One visual language, one elevation system, one navigation model.

## Codex usage guidance

- For fast design reasoning, use the quick rules in this file directly.
- For deeper lookups, run the bundled search utility from this skill folder:

```powershell
@'
python scripts/search.py "<query>" --design-system
python scripts/search.py "<query>" --domain style
python scripts/search.py "<query>" --domain ux
python scripts/search.py "<query>" --stack react
'@
```

- The search utility and datasets were adapted from the upstream `nextlevelbuilder/ui-ux-pro-max-skill` repository and copied locally into this plugin wrapper.
- Keep recommendations implementation-oriented. Prefer concrete component structure, layout decisions, token guidance, and accessibility checks over abstract aesthetic commentary.

## Practical defaults

- Landing page:
  Clear hero, one primary CTA, social proof, readable sections, no decorative overload.
- Dashboard:
  Strong information hierarchy, stable table/card structure, tabular numbers for metrics, restrained chart colors.
- Forms:
  Visible labels, helper text where needed, inline errors near fields, focus management after validation.
- Design system:
  Semantic color tokens, spacing scale, type scale, surface/elevation scale, consistent icon family.
- Responsive layouts:
  Mobile-first, explicit breakpoints, content priority on narrow screens, avoid nested scroll regions.
- Accessibility:
  Never remove focus rings, never rely on color alone, keep target sizes comfortable, respect reduced motion.

## Frontend implementation bias

- Prefer reusable sections and components over page-specific one-offs.
- Use tokens or CSS variables for colors, spacing, radii, and shadows.
- Treat states as part of the component contract: default, hover, focus, active, disabled, loading, error.
- Keep visual ambition compatible with performance and maintainability.

## Upstream adaptation notes

- Preserved:
  The upstream skill's emphasis on accessibility, interaction quality, style selection, responsiveness, typography, motion, forms, and stack-aware frontend guidance.
- Included locally:
  `scripts/search.py`, `scripts/core.py`, `scripts/design_system.py`, and the upstream `data/` directory so the skill remains usable without the full upstream repo.
- Omitted:
  Upstream Claude-specific packaging, preview apps, screenshots, docs, npm CLI wrapper, and other nonessential distribution files.
