# Lightweight visual techniques for static radiosonde sites

Scope: techniques feasible for Noctilucent’s static HTML/CSS/vanilla JS stack on GitHub Pages (Leaflet + MapLibre already present; Canvas 2D charts already present; no new React/Three.js/heavy animation libraries unless clearly optional). Notes for report synthesis.

## Which techniques work well on static GitHub Pages sites for atmosphere and data storytelling (SVG sprites, CSS parallax/noise, canvas particles/stars, Lottie alternatives, MapLibre custom layers)?

### Takeaway
For a static GitHub Pages radiosonde site, the highest-fit atmosphere and storytelling techniques are CSS/SVG grain and soft motion, small Canvas 2D particle/star fields, inline SVG icon/sprite animation, and Leaflet `DivIcon` overlays—not Lottie/Rive runtimes or MapLibre custom WebGL layers unless a specific map effect justifies the complexity.

### Cited Findings
- CSS `@keyframes` / transitions on SVG and DOM elements add **zero runtime download**, are GPU-friendly for `transform`/`opacity`, and can be gated with `prefers-reduced-motion` via a media query alone. — [Charmotion: Lottie vs SVG and CSS Animation](https://charmotion.app/guides/lottie-vs-svg-css-animation); [svg.dog: How to Animate SVG](https://svg.dog/learn/how-to-animate-svg/)
- The Web Animations API (`element.animate`) provides pause/playback control with **no library**, suitable when motion must start/stop from JS. — [Charmotion](https://charmotion.app/guides/lottie-vs-svg-css-animation); [MDN prefers-reduced-motion / related WAAPI guidance via web.dev](https://web.dev/articles/prefers-reduced-motion)
- SMIL (`<animate>`, `<animateMotion>`) keeps animation inside a self-contained SVG (works even as `<img>`), but is harder to pause via CSS media queries; Charmotion recommends showing a static SVG instead when reduced motion is requested. — [Charmotion](https://charmotion.app/guides/lottie-vs-svg-css-animation); [svg.dog](https://svg.dog/learn/how-to-animate-svg/)
- `lottie-web` measured ~46–76 KB gzipped; `dotlottie-web` ~433 KB WASM (brotli); Rive web packages listed at ~222–648 KB brotli—substantially heavier than CSS/SVG for decorative UI motion. — [Charmotion measurements (2026-10-12)](https://charmotion.app/guides/lottie-vs-svg-css-animation)
- SVG `feTurbulence` grain over gradients is a common atmosphere technique; **live full-screen `feTurbulence` is expensive** (per-pixel, re-renders on paint). Recommended pattern: bake a small tile with `stitchTiles="stitch"` and use as a tiled `background-image` / data-URI at low opacity (~0.08–0.3). — [Gustavo Fior craft notes on Noise](https://craft.gustavofior.com/noise); [Gradiently SVG feTurbulence guide](https://gradiently.design/guide/svg-noise-filter); [CSS-Tricks Grainy Gradients](https://css-tricks.com/grainy-gradients/); [freeCodeCamp grainy CSS backgrounds](https://www.freecodecamp.org/news/grainy-css-backgrounds-using-svg-filters/)
- Cross-platform animation benchmarks (10–10,000 objects): DOM/SVG approaches stay usable around ~100 objects and degrade by ~500; Canvas remains usable higher; WebGL is most stable at 5,000–10,000. — [MDPI J. Imaging 2026 benchmark](https://www.mdpi.com/2313-433X/12/1/45)
- Practical particle guidance: ~100–200 simultaneous animated SVG DOM particles is where Canvas advantages become noticeable; Canvas handles hundreds–thousands of non-interactive particles better. — [Particles, 5 ways (James Proctor)](https://ghost.jamesaproctor.com/particles-5-ways/); [SVG vs Canvas confetti comparison](https://imagetosvg.com/compare/svg-vs-canvas-confetti)
- Imperative Canvas vs SVG telemetry measurements (single-machine Chromium): at N=200 particles, canvas main-thread work ~1.07 ms vs SVG-imperative ~5.18 ms; SVG+React higher still. Canvas shifts the bottleneck off the main thread. — [DEV Community: SVG vs Canvas telemetry](https://dev.to/jaya_chapparam/svg-renders-telemetry-at-60fps-we-use-canvas-anyway-and-here-is-the-measured-reason-15gc)
- MapLibre documents custom style layers (`type: 'custom'`) that draw WebGL content each frame via `onAdd`/`render`, using projection matrices and alpha blending. — [MapLibre: Add a custom style layer](https://maplibre.org/maplibre-gl-js/docs/examples/add-a-custom-style-layer/); [MapLibre: custom layer on a globe](https://maplibre.org/maplibre-gl-js/docs/examples/add-a-simple-custom-layer-on-a-globe/)
- MapLibre globe atmosphere (Rayleigh/Mie scattering) exists as built-in globe rendering work, not as a drop-in “fog over Norderney” layer for mercator station maps. — [MapLibre issue #3888 Globe atmosphere](https://github.com/maplibre/maplibre-gl-js/issues/3888)
- Leaflet `L.divIcon` with **inner HTML** for CSS pulse rings is a documented pattern; animating `transform` on the icon root breaks Leaflet’s own `translate3d` positioning—animate a child node instead. — [Stack Overflow: Pulsating Leaflet marker](https://stackoverflow.com/questions/31961549/pulsating-leaflet-marker-using-css3-animations); [Map Desk: Leaflet pulse markers](https://ademyuksel.com/en/resources/leaflet-custom-pulse-marker/)
- CSS parallax via `background-attachment: fixed` is simple but has **mobile browser support problems**; authors often disable fixed attachment on smaller viewports. — [LogRocket: CSS parallax](https://blog.logrocket.com/create-parallax-scrolling-css/)
- Parallax scrolling is explicitly called out as a vestibular trigger because background and foreground move at different rates. — [web.dev: prefers-reduced-motion](https://web.dev/articles/prefers-reduced-motion)
- Static / no-client-JS chart storytelling patterns exist: pre-rendered SVG HTML (`shown`), semantic HTML+CSS charts (ChartS.css, bare.style, Keith Cirkel’s HTML/CSS charts). — [shown](https://stephenhutchings.github.io/shown/); [ChartS.css](https://rbitr.github.io/ChartS.css/); [bare.style charts](https://bare.style/docs/chart-time); [Keith Cirkel HTML graphs](https://www.keithcirkel.co.uk/html-graphs/)

### Inferences
- **Best fit for Noctilucent atmosphere:** tiled SVG noise + CSS gradient sky, slow CSS opacity/transform drift on existing hero art, optional small Canvas 2D star field (<200 dots) behind the hero—not a second WebGL stack.
- **Lottie/dotLottie/Rive:** optional only if a designer-authored balloon/NLC illustration cannot be hand-coded; otherwise unjustified for GitHub Pages weight and a11y wiring.
- **MapLibre custom WebGL layers:** high capability but poor default fit when the map is already `maplibre-gl-leaflet` for a single station marker; prefer Leaflet `DivIcon`/SVG overlay or MapLibre style paint properties over custom GLSL unless wind/trajectory ribbons need GPU fill.
- **SVG sprites (`<symbol>` / `<use>`):** good for repeated radiosonde, wind-barb, and UI icons with CSS theme colors; keep animated instances few (tens, not hundreds).
- **Data storytelling on charts:** Noctilucent already paints Canvas heatmaps; enhancements should lean on canvas overlays (cursor, annotations), CSS card chrome, and optional pre-exported SVG callouts—not replacing Canvas with DOM chart libraries.

### Gaps
- No peer-reviewed study found that specifically benchmarks “radiosonde dashboard” visual stacks; performance thresholds above are general particle/DOM benchmarks, not sounding-plot workloads.
- No official MapLibre “atmospheric fog over Leaflet mercator station map” example; fog/atmosphere demos are globe/custom-layer oriented or third-party packages.
- Exact GitHub Pages bandwidth/cache behavior for CDN MapLibre vs self-hosted assets was not measured for this notes file.

## How do comparable static science/data sites add visuals without React/Three.js/WebGL bloat?

### Takeaway
Comparable static science and data-storytelling sites favor hand-authored CSS gradients, inline SVG, and small vanilla JS—sometimes MapLibre for maps—while keeping charts as static SVG/HTML or light canvas, avoiding React/Three.js unless the product is a full 3D sky sim.

### Cited Findings
- `aurora-dashboard` documents sky visuals built from **CSS gradients and SVG shapes only**—no third-party artwork, no image files to license; GitHub Pages–friendly. — [robeertm/aurora-dashboard](https://github.com/robeertm/aurora-dashboard)
- `mimocosmos` ships **vanilla JS, single HTML, zero frontend dependencies** on GitHub Pages; uses hand-coded SVG continent paths for a map projection and CSS/conic-gradient gauges for space-weather indices. — [gyoomei/mimocosmos](https://github.com/gyoomei/mimocosmos)
- `lluckymou.github.io` is vanilla HTML/CSS/JS with a living sky (sun/moon/stars/weather) as one simulation; no build step—“just open `index.html`”. — [lluckymou/lluckymou.github.io](https://github.com/lluckymou/lluckymou.github.io)
- `shown` generates responsive static HTML/SVG charts without client-side JavaScript for SSG/SSR embeds—aimed at the gap between unresponsive images and heavy viz tools. — [shown docs](https://stephenhutchings.github.io/shown/)
- ChartS.css builds accessible charts from semantic HTML lists with **only a small CSS file**, collapsing to readable lists without CSS. — [ChartS.css](https://rbitr.github.io/ChartS.css/)
- bare.style and Keith Cirkel document copyable **plain CSS + inline SVG / table-based** chart patterns with no charting library. — [bare.style](https://bare.style/docs/chart-time); [keithcirkel.co.uk/html-graphs](https://www.keithcirkel.co.uk/html-graphs/)
- Enarratio server-renders charts to HTML/SVG with descriptions and data tables; optional progressive enhancement for hover/keyboard—no client charting library required for the base figure. — [DrDustinEdwards/enarratio](https://github.com/DrDustinEdwards/enarratio)
- Gradus weather (`zeklop/weather`) is static-deployable to GitHub Pages with MapLibre + SVG Meteocons; however it uses **SvelteKit + Vite** (a build toolchain), so it is a “static output” example, not a “no build tools” example. — [zeklop/weather](https://github.com/zeklop/weather)
- Planet Location Marker is static/GitHub Pages–friendly but explicitly uses **three.js r170** for a 3D globe—useful as a counterexample of WebGL bloat for astronomy, not a pattern to copy under Noctilucent constraints. — [Anshler/planet-location-marker](https://github.com/Anshler/planet-location-marker)

### Inferences
- The dominant “science aesthetic without bloat” pattern is: **CSS atmosphere + SVG icons + either static SVG figures or one purposeful canvas/map**—matching Noctilucent’s current direction more than SPA dashboards.
- Pre-rendered SVG/HTML charts fit explanatory “toelichting” callouts better than live interactive heatmaps; keep Noctilucent’s existing Canvas for dense sounding fields.
- Sites that stay under the constraint “no new build tools” look more like aurora-dashboard / mimocosmos / lluckymou than SvelteKit weather apps.
- MapLibre itself is already a WebGL renderer; “no WebGL bloat” for Noctilucent means **avoid additional WebGL frameworks** (Three.js, custom MapLibre GLSL layers) on top of the existing map, not ripping MapLibre out.

### Gaps
- Few published postmortems quantify KB saved by choosing CSS/SVG over Lottie on science sites; Charmotion’s player-size table is the clearest primary size comparison found.
- Institutional data-journalism case studies (NYT/Guardian) often use their own toolchains; they were not deeply audited here because they rarely match “no build / GitHub Pages / vanilla” constraints.

## What accessibility and prefers-reduced-motion constraints matter?

### Takeaway
Decorative motion must honor `prefers-reduced-motion: reduce`, avoid vestibular triggers (parallax, large scaling/panning), meet WCAG flash and auto-moving content rules, and keep data meaning available without animation—opacity/fade substitutes and static frames are preferred over silence that removes information.

### Cited Findings
- `prefers-reduced-motion` detects OS preference to minimize non-essential motion; `reduce` means interfaces should minimize movement, preferably removing non-essential motion. Baseline widely available since January 2020. — [MDN: prefers-reduced-motion](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@media/prefers-reduced-motion)
- Vestibular triggers include **parallax** (background moving at a different rate than foreground) and **scaling/panning large objects**; reactions can include dizziness, nausea, migraine. — [web.dev: prefers-reduced-motion](https://web.dev/articles/prefers-reduced-motion); [MDN](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@media/prefers-reduced-motion)
- MDN notes the preference is `reduce`, not “none”: not every animation must be removed with `* { animation: none }`; disable non-essential motion, keep essential functional/informational motion. — [MDN: Using media queries for accessibility](https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Media_queries/Using_for_accessibility)
- web.dev recommends preferring animations only under `@media (prefers-reduced-motion: no-preference)`, optionally loading animation CSS via `<link media="(prefers-reduced-motion: no-preference)">`, and listening to `matchMedia` `change` for JS/WAAPI animations. — [web.dev](https://web.dev/articles/prefers-reduced-motion)
- W3C technique SCR40: evaluate `prefers-reduced-motion` in JavaScript to prevent interaction-triggered motion animations (WCAG 2.3.3 Animation from Interactions). — [WAI SCR40](https://www.w3.org/WAI/WCAG22/Techniques/client-side-script/SCR40)
- WCAG 2.2.2 Pause, Stop, Hide (Level A): moving/blinking/scrolling content that starts automatically, lasts **>5 seconds**, and is parallel with other content needs a pause/stop/hide mechanism unless essential. — [WAI Understanding 2.2.2](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide)
- WCAG 2.3.1 Three Flashes (Level A): nothing may flash more than three times in any one-second period (or exceed general/red flash area thresholds); looping GIFs must be analyzed while looping; non-interference applies to the whole page. — [WAI Understanding 2.3.1](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold)
- web.dev Learn Accessibility motion guidance: if movement is not essential to understanding, consider removing it; otherwise follow WCAG pause/stop/hide for auto-starting motion lasting >5s. — [web.dev Learn: Motion](https://web.dev/learn/accessibility/motion)
- `<picture>` can swap animated AVIF/GIF for static PNG when `(prefers-reduced-motion: no-preference)` fails. — [web.dev](https://web.dev/articles/prefers-reduced-motion)
- CSS-only reduced-motion works for CSS/SVG; SMIL needs a static alternate; Lottie needs `goToAndStop` (or equivalent) after a `matchMedia` check. — [Charmotion](https://charmotion.app/guides/lottie-vs-svg-css-animation)
- WordPress Cover block precedent: disable fixed/parallax backgrounds when reduced motion is set. — [Gutenberg PR #14848](https://github.com/WordPress/gutenberg/pull/14848)

### Inferences
- Noctilucent already disables hero/sky/contact CSS animations and map zoom/fade animations under reduced motion—new visuals should extend that same pattern (CSS media query + `matchMedia` for canvas loops).
- Safe decorative motion: slow opacity dissolves, gentle gradient shifts, static grain tiles, non-scaling marker highlights.
- Risky for a11y: scroll-linked parallax, infinite large-scale pulse on map markers, canvas starfields that twinkle faster than 3 Hz over large bright areas, autoplay Lottie loops without controls.
- For looping hero motion >5s beside charts/text, either treat it as pure decoration that fully stops under reduced motion, or provide an explicit pause control to satisfy 2.2.2 if it remains visually moving for others.
- Chart data must not depend on animation: hover cursors and crosshairs are interaction-driven (user-controlled), which is a better a11y profile than auto-animating time scrubbers.

### Gaps
- No WCAG audit of the current Noctilucent page was performed in this research pass; findings are constraint guidance, not a conformance report.
- Whether subtle continuous sky drift is legally “essential” under 2.2.2 is interpretive; safest product stance is disable under reduced motion and keep contrast/readability without motion.

## Rank candidate visuals by fit for (a) hero atmosphere, (b) chart cards, (c) sounding sidebar, (d) toelichting/map, (e) team/contact/footer — with rough effort (S/M/L) and risk

### Takeaway
Prioritize low-risk CSS/SVG atmosphere and marker polish first; use small Canvas particles only in the hero; treat MapLibre custom WebGL layers and Lottie as low priority / high risk relative to Noctilucent’s static stack.

### Cited Findings
- DOM/SVG animation practical limits (~100 stable, degradation by ~500) and Canvas advantages for many particles. — [MDPI 2026 benchmark](https://www.mdpi.com/2313-433X/12/1/45); [Particles, 5 ways](https://ghost.jamesaproctor.com/particles-5-ways/)
- Tiled SVG noise is cheap; live full-viewport `feTurbulence` can tank mobile FPS. — [Gustavo Fior Noise](https://craft.gustavofior.com/noise); [Gradiently](https://gradiently.design/guide/svg-noise-filter)
- Lottie/Rive player sizes vs zero-cost CSS. — [Charmotion](https://charmotion.app/guides/lottie-vs-svg-css-animation)
- MapLibre custom layers require WebGL shaders and per-frame `render`. — [MapLibre custom style layer example](https://maplibre.org/maplibre-gl-js/docs/examples/add-a-custom-style-layer/)
- Leaflet pulse markers work when animation is on an inner element, not the positioned root. — [SO pulsating marker](https://stackoverflow.com/questions/31961549/pulsating-leaflet-marker-using-css3-animations)
- Parallax / large scale motion are vestibular risks; reduced-motion opt-out required. — [web.dev](https://web.dev/articles/prefers-reduced-motion); [MDN](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@media/prefers-reduced-motion)
- Static SVG/HTML chart patterns support storytelling without new JS chart libs. — [shown](https://stephenhutchings.github.io/shown/); [ChartS.css](https://rbitr.github.io/ChartS.css/); [bare.style](https://bare.style/docs/chart-time)
- Comparable atmosphere sites succeed with CSS+SVG only. — [aurora-dashboard](https://github.com/robeertm/aurora-dashboard); [mimocosmos](https://github.com/gyoomei/mimocosmos)

### Inferences
Ranking uses **fit** (visual payoff for that section × stack alignment), **effort** S/M/L, and **risk** (a11y, perf, maintainability). Effort assumes Noctilucent’s existing CSS animations, Canvas charts, and Leaflet+MapLibre map.

#### (a) Hero atmosphere — highest visual ROI

| Candidate | Fit | Effort | Risk | Notes |
|---|---|---|---|---|
| Tiled SVG/CSS grain + gradient sky | High | S | Low | Atmosphere without continuous JS; keep opacity low |
| Slow CSS drift / opacity on existing sky art | High | S | Low–Med | Already patterned in site CSS; gate with reduced motion |
| Small Canvas 2D star/particle field | High | M | Med | Cap particle count; pause via `matchMedia`; avoid bright flicker |
| Inline SVG NLC / balloon sprite animation | Med–High | M | Low–Med | CSS stroke/opacity; themeable; no player |
| CSS parallax (`background-attachment: fixed`) | Med | S | High | Vestibular + mobile bugs; prefer avoid or hard-disable on reduced motion/mobile |
| Lottie hero illustration | Med | M | High | Player weight; a11y wiring; optional only if design-authored |
| Three.js / full WebGL sky | Low | L | High | Conflicts with “no heavy frameworks” constraint |

#### (b) Chart cards

| Candidate | Fit | Effort | Risk | Notes |
|---|---|---|---|---|
| CSS card atmosphere (soft border, grain corner, focus ring) | High | S | Low | Does not touch data canvas path |
| Canvas annotation / readout polish (labels, units chrome) | High | S–M | Low | Builds on existing Canvas charts |
| Subtle CSS hover lift / opacity | Med | S | Low | Disable under reduced motion |
| SVG sparkline insets beside stats | Med | M | Low | Good for KPIs; not for dense heat fields |
| Animated heatmap “playback” scrub autoplay | Med | M–L | High | Distracting; needs pause; competes with user hover |
| Replace Canvas with DOM/SVG charts | Low | L | High | Dense sounding fields exceed DOM limits |

#### (c) Sounding sidebar (profile canvas)

| Candidate | Fit | Effort | Risk | Notes |
|---|---|---|---|---|
| Static SVG layer icons (tropopause, cloud, balloon) | High | S | Low | Legend storytelling without motion |
| Soft CSS highlight of active sounding time | High | S | Low | State, not decoration |
| Canvas crosshair / level markers (already interaction-shaped) | High | S–M | Low | User-driven motion is preferable |
| Continuous “rising radiosonde” animation | Med | M | Med–High | Cute but distracts from reading profile; reduced-motion mandatory |
| Particle trail along profile path | Low–Med | M | Med | Easy to overdo; little scientific value |

#### (d) Toelichting / map

| Candidate | Fit | Effort | Risk | Notes |
|---|---|---|---|---|
| Leaflet `DivIcon` pulse / ring on station (child-animated) | High | S | Med | Aligns with existing DivIcon; respect reduced motion |
| MapLibre style tweaks (fog/sky paint, softer sea) | Med–High | S–M | Low–Med | Uses already-loaded MapLibre; no new framework |
| SVG/HTML explainers (height schematic, launch path diagram) | High | M | Low | Static storytelling; matches science-site patterns |
| MapLibre custom WebGL atmosphere/wind layer | Med | L | High | Shader skill; fragile with `maplibre-gl-leaflet`; hard a11y story |
| Animated trajectory replay across Europe | Med | L | Med–High | Data+perf+controls; optional later |
| Extra map library / Three.js globe | Low | L | High | Duplicate WebGL; out of scope |

#### (e) Team / contact / footer

| Candidate | Fit | Effort | Risk | Notes |
|---|---|---|---|---|
| Quiet CSS transitions on focus/hover only | High | S | Low | Interaction-triggered; still honor reduced motion |
| Small SVG icons (mail, radio, wave) | High | S | Low | No continuous motion |
| Static grain / divider SVG | Med | S | Low | Brand continuity with hero |
| Continuous ambient canvas / Lottie in footer | Low | M | High | Competes with content; 2.2.2 concerns |
| Parallax footer artwork | Low | S | High | Vestibular risk for little gain |

#### Cross-cutting priority stack (recommended order)

1. **S / low risk:** tiled grain, CSS card chrome, SVG icons/sprites, reduced-motion completeness, DivIcon pulse off-by-default or slow.
2. **M / medium risk:** small hero Canvas stars; SVG explainers in toelichting; MapLibre style polish.
3. **L / high risk or optional:** MapLibre custom GLSL layers; Lottie/Rive; autoplay chart scrubbing; parallax; any Three.js.

### Gaps
- Effort (S/M/L) and risk rankings are research-informed engineering judgments for Noctilucent’s stack, not timed implementation studies.
- Visual impact was not A/B tested with users; “fit” reflects technical suitability and comparable-site practice, not measured engagement.
- Exact interaction between additional hero Canvas and existing multi-canvas chart pages on low-end mobiles was not profiled; particle caps should be validated on device.
