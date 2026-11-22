---
name: Culinary Operations
colors:
  surface: '#f8f9ff'
  surface-dim: '#cbdbf5'
  surface-bright: '#f8f9ff'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#eff4ff'
  surface-container: '#e5eeff'
  surface-container-high: '#dce9ff'
  surface-container-highest: '#d3e4fe'
  on-surface: '#0b1c30'
  on-surface-variant: '#3c4a42'
  inverse-surface: '#213145'
  inverse-on-surface: '#eaf1ff'
  outline: '#6c7a71'
  outline-variant: '#bbcabf'
  surface-tint: '#006c49'
  primary: '#006c49'
  on-primary: '#ffffff'
  primary-container: '#10b981'
  on-primary-container: '#00422b'
  inverse-primary: '#4edea3'
  secondary: '#855300'
  on-secondary: '#ffffff'
  secondary-container: '#fea619'
  on-secondary-container: '#684000'
  tertiary: '#a73a00'
  on-tertiary: '#ffffff'
  tertiary-container: '#ff7d47'
  on-tertiary-container: '#682100'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#6ffbbe'
  primary-fixed-dim: '#4edea3'
  on-primary-fixed: '#002113'
  on-primary-fixed-variant: '#005236'
  secondary-fixed: '#ffddb8'
  secondary-fixed-dim: '#ffb95f'
  on-secondary-fixed: '#2a1700'
  on-secondary-fixed-variant: '#653e00'
  tertiary-fixed: '#ffdbce'
  tertiary-fixed-dim: '#ffb599'
  on-tertiary-fixed: '#370e00'
  on-tertiary-fixed-variant: '#7f2b00'
  background: '#f8f9ff'
  on-background: '#0b1c30'
  surface-variant: '#d3e4fe'
typography:
  headline-xl:
    fontFamily: Inter
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 40px
    letterSpacing: -0.02em
  headline-xl-mobile:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '700'
    lineHeight: 32px
    letterSpacing: -0.015em
  headline-lg:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
    letterSpacing: -0.015em
  headline-md:
    fontFamily: Inter
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
    letterSpacing: -0.01em
  headline-sm:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '600'
    lineHeight: 24px
    letterSpacing: 0em
  body-lg:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
    letterSpacing: 0em
  body-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: 0em
  body-sm:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
    letterSpacing: 0.01em
  label-lg:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '600'
    lineHeight: 20px
    letterSpacing: 0.01em
  label-md:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.02em
  label-sm:
    fontFamily: Inter
    fontSize: 11px
    fontWeight: '700'
    lineHeight: 14px
    letterSpacing: 0.04em
  currency-display:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '700'
    lineHeight: 24px
    letterSpacing: -0.01em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  gutter: 1rem
  gutter-dense: 0.5rem
  margin: 1.5rem
  margin-mobile: 0.75rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 0.75rem
  space-lg: 1rem
  space-xl: 1.5rem
---

## Brand & Style

The design system establishes a high-precision, utilitarian operational foundation engineered for fast-paced food service, multi-tenant hospitality management, and commercial kitchen workflows. Combining high ergonomic efficiency with clear tactile feedback, the visual architecture prioritizes extreme legibility, rapid data scanning, and error prevention under both high-ambient lighting and low-light kitchen display system (KDS) environments.

The design movement mixes **Corporate / Modern** structure with **Functional Utilitarianism**. Surfaces use dense, disciplined information hierarchies, controlled high-contrast borders, and low-cognitive-load layouts. Interactions are optimized for hybrid input: fluid mouse/keyboard shortcuts on desktop consoles and positive touch targets across ruggedized tablet point-of-sale (POS) and bump bars. The visual presence evokes immediate trust, operational speed, and industrial durability.

## Colors

The palette is engineered for rapid status identification across operational lanes:

- **Primary (`#10B981` Emerald):** Represents completion, readiness, paid balances, and operational success. Used for critical forward-moving actions, settlement badges, and positive metrics.
- **Secondary (`#F59E0B` Amber):** Conveys active preparation, pending kitchen states, and attention-requiring table statuses.
- **Tertiary (`#EA580C` Deep Orange):** Marks fire-priority items, hot pass alerts, and expiring prep buffers.
- **Neutral (`#64748B` Slate):** Delivers structural grounding, border definition, muted metadata, and high-legibility typographic hierarchies without harsh black-and-white fatigue.
- **Semantic Accents:** 
  - Urgent/Delayed: `#EF4444` (Crimson)
  - New/Ordered: `#0284C7` (Sky Blue)
  - Surface Backgrounds: Crisp clean whites (`#FFFFFF`) with balanced slate tints (`#F8FAFC`, `#F1F5F9`) for secondary cards and containers.
  - Text Hierarchy: Primary labels use `#0F172A`, secondary details use `#475569`, and tertiary indicators use `#94A3B8`.

Financial amounts are explicitly formatted with Bolivianos currency prefixes (`Bs` or `BOB`) using tabular figures to maintain vertical baseline alignment.

## Typography

Inter serves as the primary typographic backbone across all screen sizes. Its neutral letterforms, tall x-height, and extensive open-source numerical features make it optimal for mission-critical order tickets, high-density inventory tables, and fast-paced billing flows.

- **Tabular Figures (`tnum`):** Enforced across all numeric values, prices, order timers, table counts, and SKU references to ensure zero horizontal shift as digits update in real time.
- **Monospaced Micro-Labels:** Kitchen ticket IDs and modifier lines employ uppercase styling with relaxed tracking (`0.04em`) to ensure instant legibility from an arm's-length distance.
- **Visual Contrast:** High weights (`600`, `700`) are reserved for dish identifiers, total sums, and urgent operational statuses, maintaining clear differentiation against dense itemized lists.

## Layout & Spacing

The layout model is governed by an 8-point baseline rhythm with a strict 4-point micro-scale for high-density components (POS terminal item selectors, KDS ticket lanes, tabular bills).

- **POS & KDS Grid:** Uses a flexible multi-lane column system (2 to 6 auto-fitting lanes depending on tablet vs. large display screen dimensions), with a `gutter-dense` (8px) gap to maximize available screen real estate.
- **Back-Office Console:** Standard 12-column layout with fluid 16px gutters and 24px margins, reflowing cleanly to a single-column stacked layout beneath the 768px breakpoint.
- **Ergonomic Touch Targets:** On touch tablet viewports, interactive elements maintain a minimum bounding box of 44x44px, despite interior content using compact high-density spacing.

## Elevation & Depth

Visual hierarchy relies on crisp, low-contrast structural outlines paired with subtle ambient diffusion:

- **Surface Tiers:** Baseline canvas is `#F8FAFC`. Base cards, KDS tickets, and panel sidebars sit on clean `#FFFFFF` containers defined by a 1px solid border (`#E2E8F0`).
- **Elevated Modals & Drawers:** High-priority actions (payment sheets, table merge dialogs) use a delicate, tinted ambient drop shadow (`0 10px 25px -5px rgba(15, 23, 42, 0.08), 0 8px 10px -6px rgba(15, 23, 42, 0.04)`) overlaying a slate backdrop scrim (`#0F172A` at 40% opacity).
- **Active State Depth:** Active drag states on order cards or table nodes utilize an active elevation lift (`0 4px 12px rgba(15, 23, 42, 0.12)`) alongside an emerald edge highlight.

## Shapes

The design system enforces a precise, disciplined corner curve:

- **Base Elements (`0.5rem` / 8px):** Buttons, standard text fields, list selectors, table cards, and modal frames use an 8px radius, matching industrial hardware bezels.
- **Large Surfaces (`1rem` / 16px):** Drawer sheets, checkout containers, and full-screen KDS columns utilize `rounded-lg` (16px) to cleanly separate major zones.
- **Status Badges & Pills:** Order chips, kitchen stage tags, and numerical counters retain a fully rounded pill radius for quick visual recognition against rectangular tickets.

## Components

### Buttons & Interactive Controls
- **Primary Operational Button:** Emerald fill (`#10B981`) with `#FFFFFF` text, 8px border radius, 40px height for desktop tables, and 48px height for touch POS triggers.
- **Secondary / Action Button:** White background, 1px solid slate border (`#CBD5E1`), `#0F172A` text, with subtle hover fill (`#F1F5F9`).
- **Destructive / Void Button:** Soft crimson background (`#FEF2F2`) with crisp `#DC2626` text, escalating to solid red on confirmed state.

### POS & KDS Order Cards
- **Structure:** 1px solid outline reflecting order state (Sky Blue for new, Amber for prep, Crimson for overdue > 15m, Emerald for plated).
- **Header:** Contains table number (or delivery badge), persistent real-time elapsed timer, and order serial ID.
- **Body:** Compact item rows featuring quantity indicators in bold high-contrast boxes, modifier notes highlighted with amber text, and strike-through interaction for line-item completion.

### Badges & Operational Chips
- **Format:** Micro-padding (`0.25rem 0.5rem`), bold uppercase text (`label-sm`), 1px semi-transparent perimeter border.
- **State Semantics:**
  - *New:* `#E0F2FE` background, `#0369A1` text.
  - *In Kitchen:* `#FEF3C7` background, `#B45309` text.
  - *Ready:* `#D1FAE5` background, `#047857` text.
  - *Delayed:* `#FEE2E2` background, `#B91C1C` text.

### Data Tables
- **Metrics & Ledger Alignment:** Left-aligned text for item descriptions; right-aligned numerical quantities and currency amounts in Bolivianos (`Bs 120,50`).
- **Density:** Compact row heights (36px for high-density POS views; 44px for back-office reporting) separated by hair-thin borders (`#F1F5F9`). Hover states highlight full rows in `#F8FAFC`.

### Form Inputs & Adjusters
- **Text Inputs:** Crisp `#FFFFFF` background, 1px `#CBD5E1` border, expanding to a 2px `#10B981` focus ring with zero blur offset.
- **Touch Steppers:** Quantity selectors on POS screens provide oversized plus/minus controls (36x36px touch surface) flanking high-contrast tabular values.