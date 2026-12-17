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
