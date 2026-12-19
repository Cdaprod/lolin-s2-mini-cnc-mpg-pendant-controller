<!-- cdaprod:branding:start -->
<p align="center">
  <img src="https://raw.githubusercontent.com/Cdaprod/Cdaprod/main/assets/branding/logo.svg#gh-light-mode-only" alt="Cdaprod/" width="80%">
  <img src="https://raw.githubusercontent.com/Cdaprod/Cdaprod/main/assets/branding/logo-dark.svg#gh-dark-mode-only" alt="Cdaprod/" width="80%">
</p>
<!-- cdaprod:branding:end -->

# CircuitPython CNC MPG Pendant Controller

CircuitPython firmware for a standalone, controller-agnostic CNC MPG pendant
with independent XIAO ESP32-S3 and legacy LOLIN S2 Mini board profiles. Generic
GRBL 1.1 support is the first implemented controller protocol.

The firmware currently provides:

- a shared pendant/controller/job state model;
- validated quadrature decoding and X/Y/Z/4/5/6 selector mapping;
- x1/x10/x100 increment ratios;
- a generic GRBL 1.1 parser, real-time commands, semantic actions, and bounded
  incremental jogging;
- fail-closed E-stop observation, dead-man policy, and watchdogs;
- UART and host-test mock transports;
- controller-reported MPos/WPos/WCO coordinates (not physical scale feedback);
- display and indicator abstractions with a console renderer;
- incremental `.nc`, `.gcode`, and `.tap` access, send-response streaming, and
  file-backed macros;
- CPython tests including an MPG-to-GRBL-to-display simulation.
- a cooperatively polled physical-input pipeline for conditioned MPG A/B,
  selectors, configurable buttons, dead-man, and supplementary E-stop state;
- a retained-object DisplayIO renderer for an already initialized, explicitly
  configured display, plus optional configured SPI SD mounting and indicator
  output adapters.

Physical GPIO assignments remain intentionally unset until the documented
electrical measurements and interface design are complete. Firmware can be
developed and simulated without connecting unknown-voltage pendant signals.

## Related CNC controller enclosure

The separate Doesbot CNC controller enclosure CAD and assembly are maintained at [Cdaprod/doesbot-cnc-enclosure](https://github.com/Cdaprod/doesbot-cnc-enclosure). This pendant firmware/hardware remains a distinct project.

## Hardware engineering and preview

![CNC MPG pendant assembly preview](docs/hardware/pendant-assembly.png)

The native FreeCAD and KiCad engineering sources are maintained together on the [hardware-integration branch](https://github.com/Cdaprod/lolin-s2-mini-cnc-mpg-pendant-controller/tree/hardware-integration). The [assembly image provenance](docs/hardware/SOURCE.md) identifies the source artifact and its verification limits. This image is a provisional preview and is **not** a verified rendering of the newest model revision.

The current schematic is a logical harness draft with provisional physical pin numbers. Additional SVG/PDF schematic previews will be published only after electrical review and reproducible export; the diagram must not be interpreted as a ready-to-solder wiring specification.

## Documentation

- [`docs/PRODUCT-SPEC.md`](docs/PRODUCT-SPEC.md) — product and safety contract
- [`docs/HARDWARE.md`](docs/HARDWARE.md) — manufacturer wiring map, unresolved
  electrical properties, interface rules, and verification checklist
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — runtime boundaries and flow
- [`docs/UI-IA-WIREFRAME.md`](docs/UI-IA-WIREFRAME.md) — authoritative HMI tree,
  contextual wheel ownership, overlays, interaction rules, and wireframes
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — staged hardware/firmware integration
- [`docs/todo/AGENTS.md`](docs/todo/AGENTS.md) — engineering ledger

## CircuitPython entry point and filesystem

CircuitPython automatically discovers and executes root-level `code.py` on
startup and reload. It is deliberately a small composition/bootstrap layer: it
loads configuration, constructs `PendantApplication`, and runs the cooperative
event loop. Application modules are under `src/`. Any external CircuitPython
libraries must be placed under `lib/` so imports resolve on the board.

```text
CIRCUITPY/
├── code.py
├── patterns.py
├── settings.toml
├── src/
│   ├── app.py
│   ├── state.py
│   ├── controller/
│   ├── display/
│   ├── gcode/
│   ├── input/
│   ├── safety/
│   ├── storage/
│   └── transport/
└── lib/
```

`deploy.sh` deploys only runtime Python files and vendored `lib/` content. It
reconciles configuration with this default precedence:

```text
existing CIRCUITPY/settings.toml > repo-local settings.toml > settings.toml.example
```

Existing device values and secrets are preserved. Local values populate missing
keys, and tracked defaults fill the remaining schema:

```bash
CIRCUITPY=/path/to/CIRCUITPY ./deploy.sh --dry-run
CIRCUITPY=/path/to/CIRCUITPY ./deploy.sh
CIRCUITPY=/path/to/CIRCUITPY ./deploy.sh --runtime-only
CIRCUITPY=/path/to/CIRCUITPY ./deploy.sh --verify
```

Use `--runtime-only` for firmware updates that must leave the device's
`settings.toml` byte-for-byte unchanged. It requires an existing valid device
settings file, deploys managed runtime files and the deployment manifest, and
cannot be combined with local settings overrides. Normal deployment continues
to add missing tracked defaults to the settings schema.

`--apply-local-settings` intentionally replaces existing non-secret values from
the ignored local file. `--apply-local-secrets` separately authorizes protected
credential replacement. Output remains redacted. The tool backs up settings,
stages replacements, records Git/profile/managed-file metadata, and removes
only stale files listed by its prior manifest. Run `./deploy.sh --help` for all
options.

Before a real deployment the tool checks host write access and aborts before
staging any file when the mounted target is read-only; it never attempts a
remount, host-service restart, or filesystem repair.

Manifest reconciliation accepts the narrowly retired historical `boot.py`
entry so a target written by the immediately preceding deployer can migrate
safely. A dry run reports it as `remove-managed`; an applied deployment removes
that formerly managed file and writes a new manifest containing only the
current runtime. Absolute, traversing, malformed, and unrelated root paths
remain invalid.

Deployment refuses a path that is not present in the host mount table and
requires a readable CircuitPython `boot_out.txt`; a stale directory named
`/Volumes/CIRCUITPY` is never a valid target. On macOS every `diskutil`
inspection has a bounded timeout. If the drive is absent and
`diskarbitrationd` is in the known stuck `Us` state, the tool prints this
operator-reviewed recovery command but never executes it:

```bash
sudo killall -9 com.apple.fskit.msdos fskit_helper fskitd fskit_agent diskarbitrationd DiskArbitrationAgent
```

Physical validation showed that restarting the stuck macOS FSKit/Disk
Arbitration processes changed the same connected XIAO from media/volume
read-only to writable without any CircuitPython storage change. There is no
repository `boot.py` storage workaround; recovery remains an explicit host
operator action after confirming the documented `Us` process state.

Do not remove the stale path, format the filesystem, or run the command unless
the process state has been confirmed. After recovery, unplug/replug the XIAO,
confirm `mount | grep CIRCUITPY`, then deploy with:

```bash
CIRCUITPY=/Volumes/CIRCUITPY ./deploy.sh
```

To observe first boot, connect USB, identify the CDC port with
`ls /dev/cu.usbmodem*`, then run `screen /dev/cu.usbmodemXXXX 115200` (exit with
Ctrl-A, then `k`, then `y`). CircuitPython `print()` output is available on its
USB CDC console; the application does not disable or redirect that interface.
Boot and subsystem messages are emitted during startup and are not replayed to
a monitor attached later. Each boot emits a bounded `startup_context` record
with CircuitPython `run_reason`, `safe_mode_reason`, USB serial connection
state, and processor reset reason when those APIs are available. This
distinguishes REPL reload, supervisor reload, filesystem auto-reload, and
hardware reset in a captured serial trace. Runtime diagnostics emit bounded `[event]`
records for normalized encoder movement, selector/button/E-stop/deadman state,
touch gestures and errors, Wi-Fi/controller transitions, render/loop/heap
summaries, and ESP-NOW packet/session/sequence activity. The runtime summary
is emitted every ten seconds; fast encoder movement is aggregated into that
summary to avoid slowing the cooperative input loop. Disabled/unplugged input
backends remain reported as disabled and do not fabricate physical readings.

## Configuration

`settings.toml.example` is the tracked schema/default inventory. The optional
ignored repo-local `settings.toml` contains per-device choices. Generic defaults
select no board/display and keep physical hardware disabled:

```toml
MPG_CONTROLLER_MODE="disabled"
MPG_UART_TX_PIN=""
MPG_UART_RX_PIN=""
MPG_BOARD_PROFILE=""
MPG_DISPLAY_PROFILE=""
```

At boot the network service first loads `/config/wifi.json`, then uses the
optional `CIRCUITPY_WIFI_SSID` settings. With no credentials, or after a failed
STA connection, it starts `Cdaprod-XXXX-Setup` and serves a setup form at
`http://192.168.4.1/`. The automatic AP expires after
`MPG_NETWORK_AP_TIMEOUT` seconds; **Network → Start Setup AP** starts it on
demand without that timeout. A successful connection stops the AP and enables
the configured `<hostname>.local` mDNS name. Network failure does not stop the
local UI, inputs, serial controller, or job runtime.

STA association starts from the cooperative application poll rather than the
application constructor. CircuitPython's association operation is synchronous,
so every call supplies `MPG_NETWORK_CONNECT_TIMEOUT`; reconnects are scheduled
between polls and never use an unbounded compatibility fallback.

The first XIAO pendant defaults to `cdaprod-cnc-pendant.local`. Override
`MPG_HOSTNAME` with another unique, lowercase name when provisioning additional
devices on the same network.

After electrical verification and a reviewed pin allocation, direct GRBL uses:

```toml
MPG_CONTROLLER_MODE="uart"
MPG_UART_TX_PIN="<CircuitPython board pin name>"
MPG_UART_RX_PIN="<CircuitPython board pin name>"
MPG_UART_BAUDRATE="115200"
```

Do not populate the pin names from guesswork. The machine UART and pendant MPG
inputs require their documented interface/protection circuitry.

All optional hardware is disabled when its pin/configuration values are blank.
`settings.toml.example` is the centralized inventory for UART, conditioned MPG,
selectors, buttons, dead-man/E-stop observation, board display, SD, and the
verified external indicator interface. Enabling inputs does not waive the
electrical verification requirements in `docs/HARDWARE.md`.

Board and display profiles remain independent. A repo-local configuration for
the round-display pendant can explicitly select both:

```toml
MPG_BOARD_PROFILE="xiao_esp32s3"
MPG_DISPLAY_PROFILE="seeed_round_240"
MPG_DISPLAY_ENABLED="true"
```

The repository template selects these current profiles while keeping display,
storage, and physical inputs safely disabled. Other XIAO devices can leave
`MPG_DISPLAY_PROFILE=""`. The legacy LOLIN S2
Mini/MCP23017 allocation remains supported without becoming a default:

```toml
MPG_HARDWARE_PROFILE="lolin_s2_mini_v1"
```

This reference profile uses CircuitPython's `IO<n>` aliases, shared predefined
SPI/I2C pins, native GPIO for conditioned MPG A/B, and MCP23017 inputs for the
slow selectors. Review the complete table and verification gates in
`docs/HARDWARE.md` before setting `MPG_INPUTS_ENABLED` or any verification flag.

## CircuitPython dependencies

`requirements-circuitpython.txt` is the deterministic dependency inventory.
Install it before selecting the Seeed round display:

```bash
circup --path /path/to/CIRCUITPY install -r requirements-circuitpython.txt
```

Deployment and `--verify` fail when a selected display profile's required
module is absent from both repository `lib/` and the mounted device.

## Runtime architecture

GPIO adapters emit normalized input events. Inputs never write serial data.

```text
normalized MPG/buttons/selectors
              │
              ▼
       central PendantState
              │
       semantic actions
              │
       safety/interlocks
              │
       GRBL 1.1 protocol
              │
        UART transport
              │
      controller / machine
```

GRBL status reports update the same central state consumed by the display and
streamer. A wheel event produces a bounded `$J=G91 ...` command only when the
connection, machine state, selector, dead-man, alarm, and observed E-stop state
are safe.

The software E-stop input is supplementary. The blue `C` and blue/black
`NC/CN` physical contact must interrupt the appropriate machine safety circuit
independently of the ESP32 and firmware.

The same physical MPG wheel is routed through `UIManager`: it creates semantic
jog events only on Home, and otherwise navigates menus, jobs, macros, SSIDs, or
text entry. `SafetyStateMachine` independently checks the mirrored UI ownership
before accepting a wheel-generated jog.

## Host tests

Core modules avoid CircuitPython-only imports; `busio` and `board` are imported
only when constructing a real UART transport. Run the complete host suite with:

```bash
python -m unittest discover -v
python -m compileall -q code.py src tests
```

No external Python test dependency is required.

### Optional browser pendant mirror (experimental)

CircuitPython's built-in Web API remains on port 80 (`/fs/`, `/code/`,
`/cp/serial/`). A separate cooperative HTTP server can show the current
pendant UI state at `http://<pendant-LAN-IP>:8080/pendant/`.

The example configuration enables the read-only mirror on trusted LANs. To control viewing, set in your local
`settings.toml`:

```toml
MPG_MIRROR_ENABLED=true
MPG_MIRROR_PORT=8080
MPG_MIRROR_NAVIGATION=false
```

For experimental, same-LAN **menu-only** remote navigation, explicitly set
`MPG_MIRROR_NAVIGATION=true`. The server accepts only static submenu entries,
Back and Home; **no** jogging, macros, job starts, confirmations, or CNC
commands are dispatched. View mode requires no input permission. The server
never exposes credentials or detail lists. It is a state-driven approximation,
**not** an RGB framebuffer capture, and requires Wi-Fi station connectivity.
Disable it on untrusted networks: port 8080 has no authentication or TLS.
Device RAM, simultaneous CircuitPython Web API access and touch must be
commissioned on real hardware before production use.

Deploy with `CIRCUITPY=/Volumes/CIRCUITPY ./deploy.sh --apply-local-settings`.
Existing device settings do not inherit template changes automatically.

### Round-display commissioning (touch and text)

Touch remains independent of the physical axis selector. A tap in the center
of HOME should open the main menu. At startup, inspect the serial subsystem
lines for `touch OK`, `touch ERROR`, or `touch DISABLED`; a new `touch diagnostic:`
line reports the initialization error category. Runtime I2C poll failures are
reported under System Info after three consecutive errors. Touch is not
assumed healthy merely because the SPI display works. Motion stays gated.

The round renderer ships native-size DejaVu Sans BDF fonts and the
CircuitPython bitmap-font dependency. It uses 10 px compact status labels,
12 px body text, 14 px bold headings, and 24 px bold primary readouts, avoiding the jagged enlarged
terminal glyphs and clipped long titles visible in earlier builds. See
`fonts/README.md` for licensing and regeneration. A terminal-font fallback is
kept for recovery if the optional bitmap-font dependency cannot load. The
normal UI only redraws on state or navigation changes; an idle offline screen
is intentionally stable, not evidence that its loop is stopped.

### Round Display microSD commissioning

The Seeed round display's KE switches control battery sensing (D0) and
backlight (D6); neither selects SD or touch. The GC9A01 round display is
initialized before optional SD mounting.

### Shared GC9A01 + microSD bus

PR #22 now passes one SPI object (SCK D8, MOSI D10, MISO D9) to both
GC9A01 display (CS D1) and SD (CS D2) rather than claiming the pins twice.
Touch and MCP23017 independently use shared I2C (D4/D5). The display is
created before SD is mounted and an SD failure must not stop the round UI.
A combined boot with GC9A01, CHSC6X, Wi-Fi, and SD mounted succeeded with the
controller disabled, and the one-shot mount-time write/read/remove test passed
on the installed card. In a later SD-enabled session, the app again reached
ready with SD mounted, then CircuitPython entered safe mode with a core hard
fault. The failure has occurred across SD-enabled trials, but its cause is not
confirmed; shared-SPI/SD interaction remains a hypothesis. With SD disabled,
display, touch, and Wi-Fi booted normally. Keep SD disabled on this installation
until the fault is diagnosed. SD defaults off in the template.
`MPG_SD_WRITE_TEST=true` runs a one-time hidden marker write/read/remove during
boot, never in the UI loop. Confirm `sd MOUNTED` and readable `/sd/jobs` before
using stored jobs.
The signal and SD chip-select assignments match [Seeed's Round Display
hardware guide](https://wiki.seeedstudio.com/seeedstudio_round_display_usage/)
and [XIAO Round Display setup guide](https://wiki.seeedstudio.com/get_start_round_display/).

### CHSC6X touch driver (Seeed Round Display)

Manufacturer source identifies the Round Display's touch controller as
CHSC6X, I2C address `0x2E`, with active-low interrupt on D7. The former
CST8XX default was incorrect for this board. The firmware now reads the
five-byte CHSC6X packet through the existing shared I2C bus; other board
profiles may explicitly select `MPG_TOUCH_DRIVER="cst8xx"`.
Default: `MPG_TOUCH_DRIVER="chsc6x"` and `MPG_TOUCH_IRQ_PIN="D7"`.
Physical touches require both `MPG_TOUCH_ENABLED=true` and responsive
I2C/IRQ hardware. The SD and display are separate from this I2C driver.

Reference: https://github.com/Seeed-Studio/Seeed_Arduino_RoundDisplay/blob/main/src/lv_xiao_round_screen.h
