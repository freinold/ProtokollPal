# 6. Use standard Vuetify design

Date: 2026-12-24

## Status

Accepted

## Context

The user explicitly requested no special design system and directed the frontend to follow Vuetify standards.

## Decision

Use standard Vuetify components, layout patterns, utility classes, and the default theme. Do not add custom theme variables, font packs, custom global CSS, gradients, or a parallel component library. The application shell uses the default `createVuetify()` configuration.

Logo and brand work must remain minimal and must not introduce a separate design system. Any future deviation requires a demonstrated functional or accessibility need and a new ADR.

## Consequences

- The UI stays consistent with Vuetify documentation and upgrades.
- Contributors spend less effort maintaining custom styling.
- Accessibility and responsive behavior come from standard Vuetify patterns first.
- Brand assets do not dictate a bespoke frontend architecture.
