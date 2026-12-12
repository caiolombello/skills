# Frontend performance: Core Web Vitals

Load this when the slow thing is page load, interaction, layout shift, or bundle size in a browser.

| Metric | Good | Needs improvement | Poor |
|--------|------|-------------------|------|
| **LCP** (Largest Contentful Paint) | ≤ 2.5s | ≤ 4.0s | > 4.0s |
| **INP** (Interaction to Next Paint) | ≤ 200ms | ≤ 500ms | > 500ms |
| **CLS** (Cumulative Layout Shift) | ≤ 0.1 | ≤ 0.25 | > 0.25 |
| **TTFB** (Time to First Byte) | ≤ 800ms | ≤ 1800ms | > 1800ms |

Measure at the 75th percentile of real users, not the mean.

## Tools

- **Chrome DevTools Performance panel** — flame graph of main thread, network waterfall.
- **Lighthouse** — synthetic score, audits, opportunities.
- **PageSpeed Insights** — Lighthouse + CrUX real-user data for the URL.
- **WebPageTest** — connection / device simulation, repeat visits.
- **[`web-vitals`](https://github.com/GoogleChrome/web-vitals) library** — RUM from the browser.
- **Bundle analyzer** — `vite-plugin-visualizer`, `webpack-bundle-analyzer`.

## Common wins

- **Code-split routes.** Ship what the user needs on this page, not the entire SPA.
- **Defer non-critical JS.** `<script defer>`, lazy-load below the fold.
- **Preload the LCP image.** `<link rel="preload" as="image" href="...">`.
- **Avoid layout thrash.** Batch DOM reads and writes. Use `IntersectionObserver` not scroll handlers.
- **Self-host critical fonts.** Third-party font CDNs are unpredictable.
- **Memoize expensive React renders** — but only ones measured to be expensive. Unnecessary `useMemo` is overhead.
- **Virtualize long lists.** React Window, TanStack Virtual.
- **Image format + `srcset`.** AVIF / WebP with fallback, explicit `width` / `height` to prevent CLS.

## What NOT to do

- Adding `React.memo` / `useMemo` / `useCallback` everywhere "just in case". It is overhead, not optimization.
- Rewriting from React → Preact → Solid before measuring the actual bottleneck.
- Obsessing about the Lighthouse score when RUM shows no real user impact.
