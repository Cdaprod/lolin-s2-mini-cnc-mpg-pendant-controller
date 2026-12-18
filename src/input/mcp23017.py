"""Minimal MCP23017 input bank for dry-contact selectors over shared I2C."""

import time

IODIRA = 0x00
IODIRB = 0x01
IPOLA = 0x02
IOCON = 0x0A
GPPUA = 0x0C
GPPUB = 0x0D
GPIOA = 0x12


def parse_virtual_pin(name):
    """Return the MCP23017 bit for a canonical GPA0..GPB7 name."""
    value = str(name or "").upper()
    if len(value) != 4 or value[:3] not in ("GPA", "GPB") or value[3] not in "01234567":
        raise ValueError("invalid MCP23017 virtual pin: {}".format(name))
    return int(value[3]) + (8 if value[2] == "B" else 0)


def virtual_pin_name(bit):
    """Return the canonical virtual name for an MCP23017 bit."""
    bit = int(bit)
    if not 0 <= bit <= 15:
        raise ValueError("MCP23017 bit must be 0..15")
    return "GP{}{}".format("A" if bit < 8 else "B", bit % 8)


class MCP23017Pin:
    def __init__(self, bank, bit):
        self.bank = bank
        self.bit = int(bit)

    @property
    def value(self):
        return bool(self.bank.value & (1 << self.bit))


class MCP23017InputBank:
    """Cache a 16-bit input snapshot so one application poll uses one I2C read."""

    def __init__(self, i2c, address=0x20, pullup_mask=0x01FF):
        if not 0x20 <= int(address) <= 0x27:
            raise ValueError("MCP23017 address must be between 0x20 and 0x27")
        self.i2c = i2c
        self.address = int(address)
        self.value = 0xFFFF
        self.read_errors = 0
        self._sample = bytearray(2)
        self._gpio_command = bytes((GPIOA,))
        self._last_sample = None
        self._last_report = None
        self._max_gap = 0.0
        self._seen_low = 0
        self._seen_high = 0
        self._transitions = [0] * 16
        # 0x05 is IOCON in BANK=1 and GPINTENB in BANK=0.
        # This polling-only bank does not use interrupts.
        self._write_byte(0x05, 0)
        self._write_byte(IOCON, 0)
        self._write_pair(IODIRA, 0xFFFF)
        self._write_pair(IPOLA, 0)
        self._write_pair(GPPUA, int(pullup_mask) & 0xFFFF)
        for register, wanted in ((IODIRA, 0xFFFF), (IPOLA, 0),
                                 (GPPUA, int(pullup_mask) & 0xFFFF),
                                 (IOCON, 0)):
            actual = self._read_pair(register)
            print("[event] event=mcp23017_register register=0x%02X expected=0x%04X actual=0x%04X" %
                  (register, wanted, actual))
            if actual != wanted:
                raise RuntimeError("MCP23017 configuration readback mismatch")

    def _lock(self):
        if not self.i2c.try_lock():
            raise RuntimeError("I2C bus busy during MCP23017 setup")

    def _write_byte(self, register, value):
        self._lock()
        try:
            self.i2c.writeto(self.address, bytes((register, value)))
        finally:
            self.i2c.unlock()

    def _read_pair(self, register):
        self._lock()
        try:
            data = bytearray(2)
            self.i2c.writeto_then_readfrom(
                self.address, bytes((register,)), data)
            return data[0] | (data[1] << 8)
        finally:
            self.i2c.unlock()

    def _write_pair(self, register, value):
        self._lock()
        try:
            self.i2c.writeto(
                self.address,
                bytes((register, value & 0xFF, (value >> 8) & 0xFF)),
            )
        finally:
            self.i2c.unlock()

    def pin(self, bit):
        if not 0 <= int(bit) <= 15:
            raise ValueError("MCP23017 bit must be 0..15")
        return MCP23017Pin(self, bit)

    def resolve(self, name):
        """Resolve a virtual pin without consulting CircuitPython ``board``."""
        return self.pin(parse_virtual_pin(name))

    def refresh(self):
        if not self.i2c.try_lock():
            self.read_errors += 1
            return False
        try:
            self.i2c.writeto_then_readfrom(
                self.address, self._gpio_command, self._sample
            )
            value = self._sample[0] | (self._sample[1] << 8)
        except OSError:
            self.read_errors += 1
            return False
        finally:
            self.i2c.unlock()
        self._observe(value, time.monotonic())
        return True

    def _observe(self, value, now):
        if self._last_sample is not None:
            self._max_gap = max(self._max_gap, now - self._last_sample)
            changed = self.value ^ value
            if changed:
                for bit in range(16):
                    if changed & (1 << bit):
                        self._transitions[bit] += 1
        self.value = value
        self._last_sample = now
        self._seen_low |= (~value) & 0xFFFF
        self._seen_high |= value
        if self._last_report is None:
            self._last_report = now
        elif now - self._last_report >= 5:
            print("[event] event=mcp23017_capture gpio=0x%04X low=0x%04X high=0x%04X max_gap_ms=%d transitions=%s" %
                  (value, self._seen_low, self._seen_high,
                   int(self._max_gap * 1000), str(self._transitions)))
            self._last_report = now
            self._max_gap = 0.0
            self._seen_low = 0
            self._seen_high = 0
            for bit in range(16):
                self._transitions[bit] = 0

