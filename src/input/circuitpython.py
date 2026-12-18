"""Thin CircuitPython GPIO adapter; all pin names come from configuration."""

from .manager import InputSnapshot


class CircuitPythonInputAdapter:
    """Read conditioned logic only; A/A-/B/B- require external interfacing."""

    configured = True

    def __init__(self, inputs, axis_inputs, multiplier_inputs, button_inputs,
                 estop_input=None, mpg_active_low=False,
                 selector_active_low=True, button_active_low=True,
                 estop_active_low=True, deadman_input=None,
                 deadman_active_low=True, encoder=None, selector_refresh=None,
                 resources=None):
        self.inputs = inputs
        self.axis_inputs = axis_inputs
        self.multiplier_inputs = multiplier_inputs
        self.button_inputs = button_inputs
        self.estop_input = estop_input
        self.mpg_active_low = bool(mpg_active_low)
        self.selector_active_low = bool(selector_active_low)
        self.button_active_low = bool(button_active_low)
        self.estop_active_low = bool(estop_active_low)
        self.deadman_input = deadman_input
        self.deadman_configured = deadman_input is not None
        self.deadman_active_low = bool(deadman_active_low)
        self.encoder = encoder
        self.encoder_position = encoder.position if encoder is not None else 0
        self.selector_refresh = selector_refresh
        self.resources = resources or ()

    def _active(self, pin, active_low):
        value = bool(pin.value)
        return not value if active_low else value

    def _invalid_sample(self, reason):
        # Drop any native encoder movement that accumulated during a failed
        # shared-I2C read; it must not become a jog after the bus recovers.
        if self.encoder is not None:
            try:
                self.encoder_position = self.encoder.position
            except (AttributeError, OSError, RuntimeError):
                pass
        return InputSnapshot(
            axes=(), multipliers=(),
            buttons=dict((name, False) for name in self.button_inputs),
            estop=self.estop_input is not None, deadman=False, mpg_delta=0,
            valid=False, valid_reason=reason,
        )

    def read(self):
        if self.selector_refresh is not None:
            try:
                refreshed = self.selector_refresh()
            except (OSError, RuntimeError) as exc:
                return self._invalid_sample(
                    "mcp23017_read_" + type(exc).__name__.lower())
            if refreshed is False:
                return self._invalid_sample("mcp23017_read_failed")
        axes = tuple(name for name, pin in self.axis_inputs.items()
                     if self._active(pin, self.selector_active_low))
        multipliers = tuple(name for name, pin in self.multiplier_inputs.items()
                            if self._active(pin, self.selector_active_low))
        buttons = dict((name, self._active(pin, self.button_active_low))
                       for name, pin in self.button_inputs.items())
        estop = False
        if self.estop_input is not None:
            raw = bool(self.estop_input.value)
            estop = not raw if self.estop_active_low else raw
        deadman = False
        if self.deadman_input is not None:
            deadman = self._active(self.deadman_input, self.deadman_active_low)
        delta = None
        a = False
        b = False
        if self.encoder is not None:
            position = self.encoder.position
            delta = position - self.encoder_position
            self.encoder_position = position
        else:
            a = self._active(self.inputs["A"], self.mpg_active_low)
            b = self._active(self.inputs["B"], self.mpg_active_low)
        raw_gpio = (self.resources[0].value if self.selector_refresh is not None
                    and self.resources else None)
        return InputSnapshot(a, b, axes, multipliers, buttons, estop,
                             deadman, delta, raw_gpio=raw_gpio,
                             mpg_position=position if self.encoder is not None else None)


def _input_pin(board, digitalio, name, pull_up=True):
    pin = digitalio.DigitalInOut(resolve_native_pin(board, name))
    pin.direction = digitalio.Direction.INPUT
    pin.pull = digitalio.Pull.UP if pull_up else digitalio.Pull.DOWN
    return pin


def resolve_native_pin(board, name):
    """Resolve a configured MCU pin and reject MCP virtual namespaces."""
    from .mcp23017 import parse_virtual_pin
    value = str(name or "")
    if value.upper().startswith(("GPA", "GPB")):
        # Parse first so malformed MCP-looking names get a useful error.
        parse_virtual_pin(value)
        raise ValueError("MCP23017 virtual pin is not a native board pin: " + value)
    if not value:
        raise ValueError("native board pin is unavailable: " + value)
    if hasattr(board, value):
        return getattr(board, value)
    # XIAO underside JTAG pads may not be exported by board.py.
    if value.upper().startswith("GPIO") and value[4:].isdigit():
        try:
            import microcontroller
        except ImportError:
            microcontroller = None
        pin = (getattr(microcontroller.pin, value.upper(), None)
               if microcontroller is not None else None)
        if pin is not None:
            return pin
    raise ValueError("native board pin is unavailable: " + value)


def _configured_slow_pins(config):
    groups = (config.get("axis_pins", {}), config.get("multiplier_pins", {}),
              config.get("button_pins", {}))
    values = [pin for group in groups for pin in group.values() if pin]
    values.extend(pin for pin in (config.get("estop_observe_pin"),
                                  config.get("deadman_pin")) if pin)
    return values


def from_config(config, shared_i2c=None):
    """Build configured inputs or return `None`; never supplies default pins."""
    if not config.get("inputs_enabled"):
        return None
    if (config.get("selector_backend") == "mcp23017" and
            not config.get("selector_interface_verified")):
        # Do not partially start the native encoder while the coherent pendant
        # input interface is still explicitly unverified.
        return None
    required = (config.get("mpg_a_pin"), config.get("mpg_b_pin"))
    if not all(required):
        raise ValueError("enabled physical inputs require MPG_PIN_A and MPG_PIN_B")
    import board
    import digitalio
    mpg_active_low = config.get("mpg_active_low", False)
    selector_active_low = config.get("selector_active_low", True)
    button_active_low = config.get("button_active_low", True)
    encoder = None
    pins = {}
    if config.get("mpg_use_rotaryio", True):
        import rotaryio
        encoder = rotaryio.IncrementalEncoder(
            resolve_native_pin(board, required[0]),
            resolve_native_pin(board, required[1]), divisor=1
        )
    else:
        pins = {
            "A": _input_pin(board, digitalio, required[0], mpg_active_low),
            "B": _input_pin(board, digitalio, required[1], mpg_active_low),
        }
    selector_refresh = None
    resources = []
    if (config.get("selector_backend") == "mcp23017" and
            config.get("selector_interface_verified")):
        from .mcp23017 import MCP23017InputBank
        sda_name = config.get("i2c_sda_pin")
        scl_name = config.get("i2c_scl_pin")
        if not sda_name or not scl_name:
            raise ValueError("MCP23017 selector backend requires I2C pins")
        if shared_i2c is None:
            raise ValueError("MCP23017 selector backend requires shared I2C bus")
        i2c = shared_i2c
        configured_pins = _configured_slow_pins(config)
        from .mcp23017 import parse_virtual_pin
        virtual = [pin for pin in configured_pins
                   if str(pin).upper().startswith(("GPA", "GPB"))]
        bits = [parse_virtual_pin(pin) for pin in virtual]
        if len(bits) != len(set(bits)):
            raise ValueError("duplicate MCP23017 virtual pin allocation")
        pullup_mask = sum(1 << bit for bit in bits)
        bank = MCP23017InputBank(
            i2c, config.get("mcp23017_address", 0x20), pullup_mask
        )
        def slow_pin(pin, active_low=True):
            if str(pin).upper().startswith(("GPA", "GPB")):
                return bank.resolve(pin)
            return _input_pin(board, digitalio, pin, active_low)

        axes = dict((name, slow_pin(pin, selector_active_low)) for name, pin in
                    config.get("axis_pins", {}).items() if pin)
        multipliers = dict((name, slow_pin(pin, selector_active_low)) for name, pin in
                           config.get("multiplier_pins", {}).items() if pin)
        buttons = dict((name, slow_pin(pin, button_active_low)) for name, pin in
                       config.get("button_pins", {}).items() if pin)
        estop = (slow_pin(config["estop_observe_pin"],
                          config.get("estop_active_low", True))
                 if config.get("estop_observe_pin") else None)
        deadman = (slow_pin(config["deadman_pin"],
                            config.get("deadman_active_low", True))
                   if config.get("deadman_pin") else None)
        selector_refresh = bank.refresh
        resources.append(bank)
    else:
        axes = dict((name, _input_pin(board, digitalio, pin, selector_active_low))
                    for name, pin in config.get("axis_pins", {}).items() if pin)
        multipliers = dict(
            (name, _input_pin(board, digitalio, pin, selector_active_low))
            for name, pin in config.get("multiplier_pins", {}).items() if pin
        )
        buttons = dict((name, _input_pin(board, digitalio, pin, button_active_low))
                       for name, pin in config.get("button_pins", {}).items() if pin)
        estop = None
        if config.get("estop_observe_pin"):
            estop = _input_pin(board, digitalio,
                               config["estop_observe_pin"],
                               config.get("estop_active_low", True))
        deadman = None
        if config.get("deadman_pin"):
            deadman = _input_pin(board, digitalio, config["deadman_pin"],
                                 config.get("deadman_active_low", True))
    return CircuitPythonInputAdapter(
        pins, axes, multipliers, buttons, estop, mpg_active_low,
        selector_active_low, button_active_low,
        config.get("estop_active_low", True), deadman,
        config.get("deadman_active_low", True), encoder, selector_refresh,
        resources
    )
