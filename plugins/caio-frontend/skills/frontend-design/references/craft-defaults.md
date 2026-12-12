# Craft defaults table

Load this when choosing type, spacing, control sizes, color, shape, motion, layout, icons, or copy conventions for a new UI. Deviate when the brief or the existing system says so, and note why. Full rules and snippets: [craft-baseline.md](craft-baseline.md); imagery: [imagery.md](imagery.md).

| Area | Default |
|---|---|
| Type families | ≤ 2 plus optional mono. Product UI: the system's UI sans is fine. Brand surfaces: a pairing with character, loaded properly (only used weights, `font-display: swap`). |
| Type scale | Product UI 12/14/16/20/24/30px; marketing 14/16/18/24/30/36/48px plus a fluid display size (40–72px) for heroes only; ~6 sizes per view. Body 16px (dense data UI 14px); 12px only for captions and metadata. |
| Weight and case | 400 body, 500 labels, 600 headings; 700+ for display only. Sentence case in UI. |
| Line height | Body 1.5–1.65; UI labels 1.25–1.4; headings 1.1–1.25, tighter as size grows. |
| Letter spacing | 0 by default; display ≥ 40px may use −0.01 to −0.02em; all-caps labels +0.04 to +0.08em. |
| Measure and numbers | Running text 45–75ch (`max-width: 65ch`). `tabular-nums` and right alignment for numeric columns, prices, and metrics. |
| Spacing | 4px base: 4, 8, 12, 16, 24, 32, 48, 64, 96. Space between groups ≥ 2× space within a group. |
| Controls | Height 36–40px (dense 32, touch 44–48); horizontal padding 12–16px; icons 16–20px with a 6–8px gap. |
| Color | Tinted neutral ramp + one accent + success/warning/danger/info. The accent covers roughly ≤ 10% of the surface and is never the only signal of state. |
| Shape and depth | One radius scale (e.g. 4/6/8 or 8/12/16); nested radius = outer − padding. Hairline borders first; ≤ 3 elevation levels; dark mode elevates with lighter surfaces. |
| Motion | Feedback 100–150ms, small enter 150–250ms, large 250–350ms, exits faster; ease-out to enter; animate transform and opacity; provide a reduced-motion path. |
| Layout | Mobile-first; marketing and content pages max ≈ 1200–1280px; app shells use the full width with max widths on forms and reading content; reading column ≈ 65ch; content pressure sets breakpoints. |
| Icons and imagery | One icon set (the project's, else Lucide) at one stroke width; icon-only buttons get `aria-label` and a tooltip. Match imagery to assets that actually exist; use [imagery.md](imagery.md) for selection, provenance, credits, and missing-asset alternatives. |
| Copy | Product UI uses utility language (headings name the area); buttons are verb + object; errors say what happened and how to fix it. |
