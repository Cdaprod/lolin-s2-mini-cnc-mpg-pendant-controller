"""Application safety policy; not a substitute for a hardwired E-stop."""


class SafetyError(RuntimeError):
    pass


class SafetyStateMachine:
    JOG_STATES = ("idle", "jog")
    COMMAND_STATES = ("idle", "hold")

    def __init__(self, state):
        self.state = state

    def inhibit_reason(self, require_deadman=False):
        if require_deadman and getattr(self.state, "input_valid", True) is not True:
            return "physical input sample unavailable"
        if self.state.estop_observed or self.state.estop_latched:
            return "E-stop inhibited"
        if self.state.connection_state != "connected":
            return "controller disconnected"
        if require_deadman and not self.state.deadman_enabled:
            return "dead-man not enabled"
        if self.state.alarm is not None:
            return "controller alarm"
        return None

    def require_jog(self):
        reason = self.inhibit_reason(require_deadman=True)
        if reason:
            raise SafetyError(reason)
        if self.state.ui_handwheel_mode != "MOTION":
            raise SafetyError("UI context does not own machine motion")
        if self.state.machine_state not in self.JOG_STATES:
            raise SafetyError("jog disallowed in " + self.state.machine_state)
        if not getattr(self.state, "selectors_valid", True):
            raise SafetyError("axis or increment selector state is invalid")
        if self.state.selected_axis is None:
            raise SafetyError("axis selector is OFF")
        if (self.state.selected_multiplier not in ("X1", "X10", "X100") or
                self.state.jog_increment <= 0):
            raise SafetyError("step selector is invalid")
        if self.state.jog_rearm_required:
            raise SafetyError("release jog hold to rearm")

    def require_command(self, motion=True):
        reason = self.inhibit_reason(require_deadman=motion)
        if reason:
            raise SafetyError(reason)
        if motion and not self.state.selectors_valid:
            raise SafetyError("axis or increment selector state is invalid")
        if motion and (self.state.selected_multiplier not in ("X1", "X10", "X100")
                       or self.state.jog_increment <= 0):
            raise SafetyError("step selector is invalid")
        if motion and self.state.jog_rearm_required:
            raise SafetyError("release jog hold to rearm")
        if self.state.machine_state not in self.COMMAND_STATES:
            raise SafetyError("command disallowed in " + self.state.machine_state)

    def require_recovery(self):
        if self.state.estop_observed or self.state.estop_latched:
            raise SafetyError("E-stop inhibited")
        if self.state.connection_state != "connected":
            raise SafetyError("controller disconnected")

    def observe_estop(self, active):
        self.state.set_estop(active)
