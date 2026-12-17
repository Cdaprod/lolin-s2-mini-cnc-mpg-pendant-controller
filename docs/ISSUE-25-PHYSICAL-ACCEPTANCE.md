# Issue #25 — MPG physical input acceptance (XIAO ESP32-S3)

This change is **source-only**. It does not flash the XIAO, commission machine motion, bypass the hardwired E-stop, or assert that the deployed image matches this GitHub branch. Issue #25 stays open until actual electrical/firmware acceptance.

## Proposed wiring after the GPB3 revision

| MCP23017 bit | Physical function | Semantic effect |
| --- | --- | --- |
| GPA0 / GPA1 / GPA2 | X / Y / Z | Motion-axis selection (subject to deadman and all interlocks) |
| GPA3 / GPA4 / GPA5 | selector detents 4 / 5 / 6 | A axis (display baseline) or Explorer with explicit MPG_AXIS_MAP_4="FILES" / Configuration / Preview **only with individual contact closure** |
| GPA6 | ×1 increment | 1× base jog increment |
| GPB3 | ×10 increment | 10× base jog increment, **no BACK button** |
| GPB0 | ×100 increment | 100× base jog increment |
| GPB1 | supplementary E-stop observation | Latched inhibit, independent of the cabinet's hardwired stop |
| GPB2 | side/SELECT button (verify actual signal) | Short click select/menu; long hold home/recover |
| GPB6 | deadman / jog-hold (verify independently) | Required for motion; shared actuator is not an independent safety control |

Other button wiring remains configurable; unverified pins must not be fabricated. The MCP23017 address is configured through `MPG_MCP23017_ADDRESS`; for an actual device strapped to **0x27**, set `MPG_MCP23017_ADDRESS = "0x27"` in `settings.toml`. The board profile's legacy 0x20 default is **not** evidence of this unit's live I²C address. Use an I²C scan.

**Physical OFF limitation:** A seven-detent knob with *both* outer OFF detents open-circuit cannot be decoded as seven distinct states from six one-hot contacts. If the rightmost OFF has the same GPIO pattern as left OFF, the firmware cannot reliably identify it as Preview at startup, after bounce, or after a power cycle. Position 6 can select Preview only if the actual rightmost detent closes GPA5 (or equivalent distinguishable contact). This implementation deliberately does **not** infer 6 from history or elapsed time.

## Fail-closed behavior

- One active axis detent maps to its configured function. Zero axis contacts is neutral/OFF. Multiple simultaneous contacts become OFF and inhibit jog; the OFF state clears any prior advanced page.
- Exactly one step contact must be active. No contact, overlapping contacts, or a failed GPIO snapshot yields `STEP INVALID` and zero configured jog increment. No previous increment may be reused.
- An I²C read failure invalidates the cached sample, disables deadman and selector inputs, and latches supplementary stop observation until the physical input stream has recovered and the operator performs explicit recovery.
- Any selector/step change, side-button action, E-stop or reconnect clears unfinished MPG deltas and revokes queued jogs. Menu wheel rotation does not call the controller jog path.
- E-stop release does **not** clear the latch; hold SELECT to recover after physical release. Recovery never starts a job or jog, and a previously held deadman must be released before it can authorize jog again.
- Physical side-button hold is a dedicated `SIDE_HOLD` gesture; it exits nested pages to the selector's root. It must not simultaneously submit password text entry. A long hold suppresses short click.
- The round menu preserves menu entries under an E-stop/alarm while showing a compact top/bottom warning, rather than a central opaque modal. HOME retains the prominent modal.
- All actual machine actions remain subject to the controller and SafetyStateMachine interlocks.

## Physical acceptance procedure — **motion power isolated first**

1. Record deployed `code.py` revision, CircuitPython version, board profile, applied `settings.toml`, selector interface verification flag, and MCP23017 I²C address. Keep CNC drive/VFD power disabled during the first tests.
2. Open **System → System Info** and record `MCP GPIO`, `Input sample`, `Axis detent`, `Step contact` for each physical selector position. Record multiple samples during contact transitions. Assert one-hot truth tables. Compare both OFF positions at startup and after reboots.
3. For ×1, ×10, ×100, record the raw GPIO value and decoded step. On the revised hardware, ×10 must assert GPB3, not GPA7. Verify all intermediate zero/multiple contact states show INVALID and cannot jog.
4. Independently verify GPB2 short-click/hold behavior and GPB6 deadman level. If SELECT and deadman share hardware, **stop** commissioning and resolve the wiring/safety design before enabling jog.
5. With CNC motion power still isolated, spin the encoder in both directions in each of the seven main-menu entries and advanced screens. Check no GRBL `$J=` is emitted in menus, selector changes, recovery, reconnect, or demo.
6. Repeat at least three full E-stop cycles: assert → observe immediate inhibit → release physical stop → confirm recovery required → long hold SELECT → verify latch clears only on release and rearm requires a released jog hold. Include unplugged/reconnected controller and transient I²C failures.
7. Validate compact safety banner readability on the round display and retained full HOME warning. Check display clipping on 240×240 hardware.
8. Reconnect the machine only after independent hardwired E-stop verification and operator approval. Confirm controlled, bounded X/Y/Z jog only under explicit deadman, valid selector, valid step, healthy transport and cleared recovery state.

## Source-only qualification

GitHub regression: `python -m unittest discover -s tests -v` and `python -m compileall -q src tests`. Do not merge into the divergent local deployed firmware without reconciling the exact local commit and working-tree changes. A successful test run is **not** physical acceptance or deployment authorization.
