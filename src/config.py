"""Configuration loader for CircuitPython ``settings.toml``."""

import os

from src.hardware_profiles import apply_hardware_profile
from src.input.mcp23017 import parse_virtual_pin


def _get(name, default=""):
    value = os.getenv(name)
    if value is None:
        return default
    return value


def _get_int(name, default):
    value = _get(name, str(default))
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _get_float(name, default):
    try:
        return float(_get(name, str(default)))
    except (TypeError, ValueError):
        return float(default)


def _get_bool(name, default=False):
    value = str(_get(name, "true" if default else "false")).lower()
    return value in ("1", "true", "yes", "on")


def _pin_map(prefix, names):
    return dict((name, _get(prefix + name, "")) for name in names)


def _get_mcp_address():
    value = _get("MPG_MCP23017_ADDRESS", "32")
    try:
        address = int(value, 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("MPG_MCP23017_ADDRESS must be an integer") from exc
    if not 0x20 <= address <= 0x27:
        raise ValueError("MPG_MCP23017_ADDRESS must be between 32 and 39")
    return address


def validate_input_config(config):
    """Validate native and expander namespaces before hardware is imported."""
    native = (config.get("mpg_a_pin"), config.get("mpg_b_pin"))
    if any(str(pin or "").upper().startswith(("GPA", "GPB")) for pin in native):
        raise ValueError("MPG encoder pins must be native MCU pins")
    if native[0] and native[0] == native[1]:
        raise ValueError("MPG encoder A and B cannot share a pin")
    if config.get("selector_backend") == "mcp23017":
        groups = (config.get("axis_pins", {}),
                  config.get("multiplier_pins", {}),
                  config.get("button_pins", {}))
        pins = [pin for group in groups for pin in group.values() if pin]
        pins.extend(pin for pin in (config.get("estop_observe_pin"),
                                    config.get("deadman_pin")) if pin)
        virtual = [pin for pin in pins
                   if str(pin).upper().startswith(("GPA", "GPB"))]
        bits = [parse_virtual_pin(pin) for pin in virtual]
        if len(bits) != len(set(bits)):
            raise ValueError("duplicate MCP23017 virtual pin allocation")
    return config


def load_config():
    config = {
        "hardware_profile": _get("MPG_HARDWARE_PROFILE", ""),
        "board_profile": _get("MPG_BOARD_PROFILE", ""),
        "display_profile": _get("MPG_DISPLAY_PROFILE", ""),
        "wifi_ssid": _get("CIRCUITPY_WIFI_SSID"),
        "wifi_password": _get("CIRCUITPY_WIFI_PASSWORD"),
        "hostname": _get("MPG_HOSTNAME", "cdaprod-cnc-pendant"),
        "network_ap_timeout": _get_float("MPG_NETWORK_AP_TIMEOUT", 600),
        "network_connect_timeout": _get_float(
            "MPG_NETWORK_CONNECT_TIMEOUT", 15
        ),
        "controller_mode": _get("MPG_CONTROLLER_MODE", "disabled").lower(),
        "bridge_motion_enabled": _get_bool("MPG_BRIDGE_MOTION_ENABLED", False),
        "controller_host": _get("MPG_CONTROLLER_HOST", ""),
        "controller_port": _get_int("MPG_CONTROLLER_PORT", 8080),
        "uart_tx_pin": _get("MPG_UART_TX_PIN", ""),
        "uart_rx_pin": _get("MPG_UART_RX_PIN", ""),
        "uart_baudrate": _get_int("MPG_UART_BAUDRATE", 115200),
        "base_increment": _get_float("MPG_BASE_INCREMENT", 0.001),
        "jog_feed": _get_float("MPG_JOG_FEED", 500),
        "status_interval": _get_float("MPG_STATUS_INTERVAL", 0.2),
        "jobs_path": _get("MPG_JOBS_PATH", "/jobs"),
        "macros_path": _get("MPG_MACROS_PATH", "/macros"),
        "probe_z": _get("MPG_PROBE_Z", "G91 G38.2 Z-10 F100"),
        "safe_z": _get("MPG_SAFE_Z", "G53 G0 Z0"),
        "park": _get("MPG_PARK", "G53 G0 X0 Y0"),
        "inputs_enabled": _get_bool("MPG_INPUTS_ENABLED"),
        "mpg_active_low": _get_bool("MPG_ENCODER_ACTIVE_LOW", False),
        "mpg_use_rotaryio": _get_bool("MPG_USE_ROTARYIO", True),
        "selector_active_low": _get_bool("MPG_SELECTOR_ACTIVE_LOW", True),
        "button_active_low": _get_bool("MPG_BUTTON_ACTIVE_LOW", True),
        "mpg_a_pin": _get("MPG_PIN_A", ""),
        "mpg_b_pin": _get("MPG_PIN_B", ""),
        "mpg_counts_per_detent": _get_int("MPG_COUNTS_PER_DETENT", 4),
        "mpg_direction": _get_int("MPG_DIRECTION", 1),
        "axis_map": dict((name, _get("MPG_AXIS_MAP_" + name, logical))
                         for name, logical in (
                             ("X", "AXIS_X"), ("Y", "AXIS_Y"),
                             ("Z", "AXIS_Z"), ("4", "AXIS_A"),
                             ("5", "CONFIG"), ("6", "PREVIEW"))),
        "axis_pins": _pin_map("MPG_PIN_AXIS_", ("X", "Y", "Z", "4", "5", "6")),
        "multiplier_pins": _pin_map("MPG_PIN_MULTIPLIER_", ("X1", "X10", "X100")),
        "button_pins": _pin_map("MPG_PIN_BUTTON_", (
            "SELECT", "BACK", "FN", "CANCEL"
        )),
        "estop_observe_pin": _get("MPG_PIN_ESTOP_OBSERVE", ""),
        "estop_active_low": _get_bool("MPG_ESTOP_ACTIVE_LOW", True),
        "deadman_pin": _get("MPG_PIN_DEADMAN", ""),
        "deadman_active_low": _get_bool("MPG_DEADMAN_ACTIVE_LOW", True),
        "selector_settle": _get_float("MPG_SELECTOR_SETTLE", 0.05),
        "selector_invalid_grace": _get_float("MPG_SELECTOR_INVALID_GRACE", 0.2),
        "button_debounce": _get_float("MPG_BUTTON_DEBOUNCE", 0.03),
        "button_long_press": _get_float("MPG_BUTTON_LONG_PRESS", 0.8),
        "display_enabled": _get_bool("MPG_DISPLAY_ENABLED"),
        "display_use_board_display": _get_bool("MPG_DISPLAY_USE_BOARD_DISPLAY"),
        "display_width": _get_int("MPG_DISPLAY_WIDTH", 0),
        "display_height": _get_int("MPG_DISPLAY_HEIGHT", 0),
        "display_rotation": _get_int("MPG_DISPLAY_ROTATION", 0),
        "display_driver": _get("MPG_DISPLAY_DRIVER", "").lower(),
        "display_renderer": _get("MPG_DISPLAY_RENDERER", "").lower(),
        "round_ui_bootstrap": _get_bool("MPG_ROUND_UI_BOOTSTRAP"),
        "sd_enabled": _get_bool("MPG_SD_ENABLED"),
        "sd_write_test": _get_bool("MPG_SD_WRITE_TEST"),
        "sd_sck_pin": _get("MPG_SD_SCK_PIN", ""),
        "sd_mosi_pin": _get("MPG_SD_MOSI_PIN", ""),
        "sd_miso_pin": _get("MPG_SD_MISO_PIN", ""),
        "sd_cs_pin": _get("MPG_SD_CS_PIN", ""),
        "sd_mount_path": _get("MPG_SD_MOUNT_PATH", "/sd"),
        "indicator_enabled": _get_bool("MPG_INDICATOR_ENABLED"),
        "indicator_verified": _get_bool("MPG_INDICATOR_ELECTRICALLY_VERIFIED"),
        "indicator_pin": _get("MPG_INDICATOR_PIN", ""),
        "indicator_active_high": _get_bool("MPG_INDICATOR_ACTIVE_HIGH", True),
        "selector_backend": _get("MPG_SELECTOR_BACKEND", "").lower(),
        "selector_interface_verified": _get_bool(
            "MPG_SELECTOR_INTERFACE_VERIFIED"
        ),
        "i2c_sda_pin": _get("MPG_I2C_SDA_PIN", ""),
        "i2c_scl_pin": _get("MPG_I2C_SCL_PIN", ""),
        "mcp23017_address": _get_mcp_address(),
        "mcp23017_axis_bits": {
            "X": 0, "Y": 1, "Z": 2, "4": 3, "5": 4, "6": 5,
        },
        "mcp23017_multiplier_bits": {"X1": 6, "X10": 7, "X100": 8},
        "spi_sck_pin": _get("MPG_SPI_SCK_PIN", ""),
        "spi_mosi_pin": _get("MPG_SPI_MOSI_PIN", ""),
        "spi_miso_pin": _get("MPG_SPI_MISO_PIN", ""),
        "display_sck_pin": _get("MPG_DISPLAY_SCK_PIN", ""),
        "display_mosi_pin": _get("MPG_DISPLAY_MOSI_PIN", ""),
        "display_cs_pin": _get("MPG_DISPLAY_CS_PIN", ""),
        "display_dc_pin": _get("MPG_DISPLAY_DC_PIN", ""),
        "display_reset_pin": _get("MPG_DISPLAY_RESET_PIN", ""),
        "display_backlight_pin": _get("MPG_DISPLAY_BACKLIGHT_PIN", ""),
        "display_touch_sda_pin": _get("MPG_DISPLAY_TOUCH_SDA_PIN", ""),
        "display_touch_scl_pin": _get("MPG_DISPLAY_TOUCH_SCL_PIN", ""),
        "ui_theme": _get("MPG_UI_THEME", "industrial").lower(),
        "ui_bezel": _get("MPG_UI_BEZEL", "cyan_reactor").lower(),
        "ui_animations": _get_bool("MPG_UI_ANIMATIONS", True),
        "bezel_rotation_enabled": _get_bool("MPG_BEZEL_ROTATION_ENABLED", True),
        "bezel_ambient_period_s": _get_float("MPG_BEZEL_AMBIENT_PERIOD_S", 46.0),
        "bezel_encoder_gain": _get_float("MPG_BEZEL_ENCODER_GAIN", 0.04),
        "bezel_max_speed_rad_s": _get_float("MPG_BEZEL_MAX_SPEED_RAD_S", 0.35),
        "bezel_inertia_s": _get_float("MPG_BEZEL_INERTIA_S", 0.9),
        "bezel_direction_change_min_s": _get_float(
            "MPG_BEZEL_DIRECTION_CHANGE_MIN_S", 20.0),
        "bezel_direction_change_max_s": _get_float(
            "MPG_BEZEL_DIRECTION_CHANGE_MAX_S", 40.0),
        "bezel_frame_rate": _get_int("MPG_BEZEL_FRAME_RATE", 24),
        "mirror_enabled": _get_bool("MPG_MIRROR_ENABLED", False),
        "mirror_navigation": _get_bool("MPG_MIRROR_NAVIGATION", False),
        "mirror_port": _get_int("MPG_MIRROR_PORT", 8080),
        "touch_enabled": _get_bool("MPG_TOUCH_ENABLED"),
        "touch_driver": _get("MPG_TOUCH_DRIVER", "chsc6x").lower(),
        "touch_irq_pin": _get("MPG_TOUCH_IRQ_PIN", "D7"),
        "touch_rotation": _get_int("MPG_TOUCH_ROTATION", 0),
        "touch_invert_x": _get_bool("MPG_TOUCH_INVERT_X", False),
        "touch_invert_y": _get_bool("MPG_TOUCH_INVERT_Y", False),
    }
    configured = apply_hardware_profile(config)
    if not configured.get("selector_backend"):
        configured["selector_backend"] = "direct"
    return validate_input_config(configured)
