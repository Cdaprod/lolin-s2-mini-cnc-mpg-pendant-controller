# Ambient Instrument UI

Owner-approved aesthetic: Nest Learning Thermostat only. The supplied four-page and component reference images define the intended composition; sample readings are illustrative, not live data. Preserve original JPEGs IMG_1118.jpeg and IMG_1122.jpeg under references/ when binary transfer is available. Earlier depth anatomy and screen-family illustrations must also be recreated as SVG.

## Existing architecture (ffb3ba2)
| File (under src/display unless noted) | Responsibility |
|---|---|
| ui.py:81–194 | Logical screen registry |
| ui.py:283–298 | Physical selector context |
| ui.py:779–810 | Safety overlay and view model |
| round_ui/display.py:265–554 | Retained displayio scene |
| round_ui/renderer.py:798+ | State-driven rendering |
| round_ui/renderer.py:964–974 | HOME vs shared menu dispatch |
| round_ui/theme.py:32–48 | Page themes and bezel palettes |
| round_ui/geometry.py | 240px safe regions |
| round_ui/components.py | Shared components |
| round_ui/effects.py | Effects |
| round_ui/rotor.py | Rotary feedback |
| round_ui/bezel_palette.py | Bezel palettes |
| navigation.py | Menu windowing |

| Selector | Screen | Registry line | Existing scene | Proposed module |
|---|---|---|---|---|
| X/Y/Z | HOME | 87 | home_group | pages/home.py |
| 4/A | EXPLORER | 88–90 | menu_group | pages/explorer.py |
| 5/B | CONFIGURATION | 91–98 | menu_group | pages/configuration.py |
| 6/C | PREVIEW | 99–101 | menu_group | pages/preview.py |

Selector assignments remain configurable; do not change input decoding.

## Component inventory
| Existing component | Intended refinement |
|---|---|
| TextComponent | Consistent thin typography |
| InstrumentRing | Subdued concentric perimeter |
| AxisReadout | Dominant central coordinate |
| IncrementBadge | Secondary telemetry |
| SelectorFeedback | Contextual identity |
| MotionPrompt | Explicit operational status |
| ConnectivityGlyphs | Minimal status indicators |
| MenuHighlight | Recessed selection |
| Overlay | Highest priority safety modal |

| Proposed reusable primitive | Visual contract |
|---|---|
| AmbientSurface | Soft blue-gray radial illumination fading to near black |
| ConcentricBezel | Directional graphite highlights, simulated depth |
| PrimaryReadout | Large optically centered white telemetry |
| InsetSelection | Rounded recessed blue-gray selection |
| RadialValueControl | Pale cyan progress arc and central value |
| ToolpathViewport | Clipped data-driven geometry; never fabricate a toolpath |

## Visual contract
240×240, center (120,120). Outer radius 119, bevel radius 114, recessed radius 106, ambient radius 101. Reference palette: outer #080A0B, bevel #676D73 to #14181C to #343A40, center #285B75 fading through #1B2229 to #090B0D. Primary text #F7F9FA, secondary #B5C4D0, cyan #B1DAED. Home coordinate ~52px; page title ~11px with tracking; secondary ~11px. Explorer selected row x36 y104 w168 h34 radius7; configuration arc center (120,123), radius48, stroke6. Preview must use real available geometry or explicit unavailable state. These are starting geometry tokens, subject to safe-circle and physical readability tests.

## Acceptance
- [ ] Original reference images and standalone depth/screen-family SVGs committed.
- [ ] Shared materials, typography and components implemented and reused.
- [ ] Four dedicated page compositions integrated into existing renderer.
- [ ] Existing themes retained as fallback.
- [ ] Native 240px fixtures for normal, disconnected, invalid selector, long filename, empty storage, E-stop and recovery states.
- [ ] Existing regression tests pass; measured memory and refresh performance on hardware.
- [ ] Safety overlay immediate; no changes to motion authorization, transport, selector decoding or recovery.
- [ ] Physical visual acceptance before deployment.

This initial documentation commit does not implement or qualify firmware.

## Illustrated page compositions

![Four dedicated page compositions](references/approved-page-compositions.svg)

[Open page illustration](references/approved-page-compositions.svg). Vector reconstruction of IMG_1118.jpeg, not the original JPEG or firmware output.

Home prioritizes coordinate telemetry; Explorer centers the selected filename with neighboring entries subdued; Configuration uses a radial value control for editable numeric settings; Preview presents actual available geometry and filename, with an explicit unavailable state when necessary. Safety and connection indicators must remain legible even though omitted from this simplified illustration.

## Illustrated reusable components

![Reusable ambient instrument components](references/component-illustrations.svg)

[Open component illustration](references/component-illustrations.svg). Vector reconstruction of IMG_1122.jpeg, with AmbientSurface included for completeness.

| Primitive | Rendering and acceptance |
|---|---|
| AmbientSurface | Cached radial gradient, smooth falloff, no per-frame full-screen allocation |
| ConcentricBezel | Continuous graphite ring, directional highlights, shared across all pages |
| PrimaryReadout | Optically centered white numeric glyphs; accommodate signed and long values |
| InsetSelection | Rounded blue-gray surface, centered selected text, clip or abbreviate long filenames |
| RadialValueControl | Retained arc and value; update from authorized configuration state only |
| ToolpathViewport | Clip actual geometry to safe bounds; sample illustration is not machine data |

Original JPEG transfer and physical visual comparison remain outstanding. The SVGs are reconstructed documentation assets, not pixel-identical originals.

## Implementation roadmap

| Phase | Planned commit | Scope |
|---|---|---|
| 1 | docs(ui): complete authoritative visual reference collection | Original images, depth anatomy, screen family, acceptance |
| 2 | feat(ui): implement ambient instrument materials and design tokens | materials.py, typography.py, theme.py, geometry.py, bezel_palette.py, offline asset generator |
| 3 | feat(ui): implement reusable ambient instrument components | AmbientSurface, ConcentricBezel, PrimaryReadout, InsetSelection, RadialValueControl, ToolpathViewport; reuse existing components |
| 4a | feat(ui): compose ambient home and jog page | pages/home.py |
| 4b | feat(ui): compose ambient file explorer | pages/explorer.py |
| 4c | feat(ui): compose radial configuration controls | pages/configuration.py |
| 4d | feat(ui): compose data-driven toolpath preview | pages/preview.py |
| 5 | refactor(ui): integrate dedicated ambient page compositions | renderer.py, display.py, pages registry, effects.py, rotor.py, settings fallback |
| 6 | feat(ui): integrate semantic illumination and safety overlays | Explicit disconnected, invalid, inhibited, E-stop and recovery states; no authorization changes |
| 7 | perf(ui): optimize ambient assets and retained display rendering | Indexed bitmaps, cached palettes, retained groups, selective updates, font subsets, measured heap and refresh |
| 8a | test(ui): qualify ambient instrument visual and functional regressions | Native 240×240 fixtures and existing tests |
| 8b | docs(ui): publish native-resolution previews and acceptance results | Revision-bound visual evidence |
| 9 | docs(ui): record physical display acceptance | Owner hardware review; no deployment without authorization |

Four initial commits precede this roadmap. The 17-commit estimate is illustrative; documentation updates may add commits.

## CI visual review contract

Extend the existing host renderer and CI rather than introducing an unrelated rendering implementation. Produce native 240×240 PNGs for HOME, EXPLORER, CONFIGURATION, PREVIEW, all six shared primitives, normal/OFF/inhibited/E-stop/recovery/disconnected states, invalid selector, long filenames, empty storage and unavailable geometry. Use deterministic fixture inputs, actual runtime assets and shared composition logic; label any host approximation. Never fabricate machine data.

Publish a contact sheet and per-view reference/current/difference images, manifest (head SHA, run ID, renderer version, fixture inputs, dimensions, checksums, test status), and downloadable Actions artifact. Keep approved references immutable. A trusted publishing job should expose durable image URLs (e.g. a dedicated preview branch with SHA-scoped paths) and update only a marker-delimited visual review section in PR #31. GitHub Actions artifact ZIP links alone are not inline image URLs. Do not execute untrusted PR code with write credentials; use least privilege, validate artifact paths and SHA, reject stale runs, and preserve manual PR text. Show pending/failed status and never label stale previews current. No automatic acceptance, merge, deployment or motion. Physical LCD review remains separate. Implementation of this CI publishing mechanism is planned, not yet active.

## Material anatomy

![Material anatomy](references/ambient-material-anatomy.svg)

Reconstruction of IMG_1127.jpeg. Directional bevel, recessed perimeter, ambient illumination and optical falloff are shared material layers. Palette: #080A0B, #14181C, #343A40, #676D73, #285B75, #B1DAED.

## Operational state reference

![Operational states](references/operational-state-reference.svg)

Reconstruction of IMG_1128.jpeg. READY is not an independent authorization signal; OFF, INHIBITED and E-STOP must reflect authoritative state. Red safety overlay takes immediate precedence. Original JPEG binaries are not yet committed.

## Existing visual CI — authoritative implementation sequence

The existing .github/workflows/round-ui-visuals.yml invokes tools/generate_hud_bezels.py and tools/render_round_ui.py and uploads round-ui-snapshots (30 days). Reuse this pipeline; do not create a second renderer. Existing round-ui-tests.yml remains the regression gate. The Pillow renderer is a host approximation, not a device capture. Share runtime geometry, assets and composition definitions progressively.

Move visual review to the beginning of implementation: establish baseline publication, then add fixtures with every materials, components, Home, Explorer, Configuration, Preview, safety and optimization commit. Preserve legacy themes and existing snapshots. Extend artifact collection to GIFs and provenance manifest. Existing physical-pages-themed.png and contact sheets provide baseline review. The missing capability is trusted revision-bound inline PR publication, not rendering or artifact upload. The hardware preview publication workflow is a separate precedent, not a UI dependency. Final qualification consolidates evidence rather than introducing visual CI for the first time.
