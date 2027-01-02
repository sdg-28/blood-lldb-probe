"""Blood LLDB helpers.

The module deliberately fails closed. A layout profile must be selected before
reading composite values. No guessed offsets are used.
"""

import codecs
import json
import struct

import lldb


UNKNOWN = "<not available>"
FREED = "<freed>"
MAX_STRING = 1024


class LayoutProfile:
    def __init__(self, name, string_size=24, vec_fields=None):
        self.name = name
        self.string_size = string_size
        self.vec_fields = vec_fields
        self.fingerprint = None


PROFILES = {
    # Bloodier established this 24-byte representation for Blood 0.0.25/0.0.26.
    # Keep it isolated until v0.0.28 is verified by the probe.
    "blood-0.0.25-0.0.26": LayoutProfile("blood-0.0.25-0.0.26"),
    "blood-0.0.28": LayoutProfile("blood-0.0.28"),
}
ACTIVE_PROFILE = None


def _raw(value, size):
    error = lldb.SBError()
    sbdata = value.GetData()
    if not sbdata or not sbdata.IsValid():
        return None, error
    data = sbdata.ReadRawData(error, 0, size)
    if error.Fail() or len(data) != size:
        return None, error
    return data, error


def _read_process(value, address, size):
    error = lldb.SBError()
    data = value.GetProcess().ReadMemory(address, size, error)
    if error.Fail() or len(data) != size:
        return None, error
    return data, error


def decode_str(value, profile):
    raw, error = _raw(value, profile.string_size)
    if raw is None:
        return UNKNOWN

    tag = raw[23]
    if 0x80 <= tag <= 0x97:
        payload = raw[: tag - 0x80]
        length = len(payload)
    else:
        pointer, length, capacity = struct.unpack("<QQQ", raw)
        if not pointer:
            if length == 0:
                return '""'
            return UNKNOWN
        if not (capacity == (0xB0 << 56) or (tag < 0x80 and (capacity == 0 or length <= capacity))):
            return UNKNOWN
        payload, read_error = _read_process(value, pointer, min(length, MAX_STRING))
        if read_error.Fail() or payload is None:
            return FREED

    try:
        text = codecs.getincrementaldecoder("utf-8")().decode(payload, length <= MAX_STRING)
    except UnicodeDecodeError:
        return UNKNOWN
    return json.dumps(text, ensure_ascii=False) + ("…" if length > MAX_STRING else "")


def summary(value, internal_dict):
    """Compatibility entry point for `type summary add -F`."""
    profile = ACTIVE_PROFILE
    if profile is None:
        return UNKNOWN
    return decode_str(value, profile)


def install(debugger, layout=None):
    internal_dict = {"blood_layout": layout} if layout else {}
    debugger.HandleCommand("type summary add -F blood_lldb.summary str")
    return internal_dict


def __lldb_init_module(debugger, internal_dict):
    # Do not silently select a layout. Users must select one after a verified
    # compiler fingerprint is available.
    debugger.HandleCommand("command script add -f blood_lldb.select_layout blood-lldb-layout")
    debugger.HandleCommand("command script add -f blood_lldb.show_status blood-lldb-status")


def show_status(debugger, command, exe_ctx, result, internal_dict):
    selected = ACTIVE_PROFILE.name if ACTIVE_PROFILE else "none"
    result.AppendMessage("blood-lldb loaded; layout profile: " + selected)


def select_layout(debugger, command, exe_ctx, result, internal_dict):
    global ACTIVE_PROFILE
    name = command.strip()
    if name not in PROFILES:
        result.SetError("unknown or unverified Blood layout profile: " + (name or "<empty>"))
        return
    ACTIVE_PROFILE = PROFILES[name]
    debugger.HandleCommand("type summary add -F blood_lldb.summary str")
    result.AppendMessage("selected Blood layout profile: " + name)
