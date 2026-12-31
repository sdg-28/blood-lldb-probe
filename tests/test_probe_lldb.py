"""Unit tests for probe_lldb.py using stubbed LLDB objects."""

import io
import json
import pathlib
import struct
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class FakeSBError:
    def __init__(self, msg=None):
        self._msg = msg

    def Fail(self):
        return self._msg is not None

    def GetCString(self):
        return self._msg


class FakeSBData:
    def __init__(self, raw, err_msg=None):
        self._raw = raw
        self._err_msg = err_msg

    def IsValid(self):
        return self._raw is not None

    def GetByteSize(self):
        return len(self._raw) if self._raw is not None else 0

    def ReadRawData(self, error, offset, size):
        if self._err_msg is not None:
            error._msg = self._err_msg
            return b""
        return self._raw[offset : offset + size]


class FakeSBProcess:
    def __init__(self, mem_map, target=None):
        self._mem_map = mem_map
        self._target = target

    def GetTarget(self):
        return self._target

    def ReadMemory(self, address, size, error):
        if address not in self._mem_map:
            error._msg = "memory read failed (guard page)"
            return b""
        return self._mem_map[address][:size]


class FakeSBValue:
    def __init__(self, name, type_name, raw, load_addr=0x1000, mem_map=None, valid=True):
        self._name = name
        self._type_name = type_name
        self._raw = raw
        self._load_addr = load_addr
        self._process = FakeSBProcess(mem_map or {})
        self._valid = valid

    def IsValid(self):
        return self._valid

    def GetName(self):
        return self._name

    def GetTypeName(self):
        return self._type_name

    def GetByteSize(self):
        return len(self._raw) if self._raw is not None else 0

    def GetValue(self):
        return None

    def GetSummary(self):
        return None

    def GetLoadAddress(self):
        return self._load_addr

    def GetData(self):
        return FakeSBData(self._raw)

    def GetProcess(self):
        return self._process


class FakeSBValueList:
    def __init__(self, items):
        self._items = items

    def IsValid(self):
        return True

    def GetSize(self):
        return len(self._items)

    def GetValueAtIndex(self, idx):
        return self._items[idx]


class FakeSymbol:
    def __init__(self, name):
        self._name = name

    def GetName(self):
        return self._name


class FakeModule:
    def __init__(self, symbols):
        self._symbols = [FakeSymbol(s) for s in symbols]

    def symbol_iter(self):
        return iter(self._symbols)

    def GetNumSymbols(self):
        return len(self._symbols)

    def GetSymbolAtIndex(self, idx):
        return self._symbols[idx]


class FakeTarget:
    def __init__(self, symbols):
        self._modules = [FakeModule(symbols)]

    def IsValid(self):
        return True

    def module_iter(self):
        return iter(self._modules)


class FakeThread:
    def __init__(self, target):
        self._process = FakeSBProcess({}, target=target)

    def GetProcess(self):
        return self._process


class FakeCU:
    def IsValid(self):
        return True

    def GetFileSpec(self):
        return "fixtures/main.blood"


class FakeFn:
    def __init__(self, lang):
        self._lang = lang

    def IsValid(self):
        return True

    def GetLanguage(self):
        return self._lang


class FakeFrame:
    def __init__(self, variables, symbols, lang=0):
        self._variables = variables
        self._target = FakeTarget(symbols)
        self._lang = lang

    def IsValid(self):
        return True

    def GetPC(self):
        return 0x401234

    def GetFunctionName(self):
        return "blood_lldb_probe.blood_lldb_breakpoint"

    def GetCompileUnit(self):
        return FakeCU()

    def GetFunction(self):
        return FakeFn(self._lang)

    def GetThread(self):
        return FakeThread(self._target)

    def GetVariables(self, args, locals_, statics, in_scope):
        return FakeSBValueList(self._variables)

    def FindVariable(self, name):
        for item in self._variables:
            if item.GetName() == name:
                return item
        return FakeSBValue(name, "", b"", valid=False)


def _install_fake_lldb():
    mod = types.ModuleType("lldb")
    mod.SBError = FakeSBError
    mod.LLDB_INVALID_ADDRESS = 0xFFFFFFFFFFFFFFFF
    sys.modules["lldb"] = mod


def _encode_inline_str(text):
    raw = text.encode("utf-8")
    assert len(raw) <= 23
    return raw.ljust(23, b"\x00") + bytes([0x80 + len(raw)])


class ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_fake_lldb()
        sys.path.insert(0, str(REPO_ROOT))
        import probe_lldb  # noqa: E402

        cls.probe_lldb = probe_lldb

    def test_inspect_enumerates_variables_and_fingerprint(self):
        short_val = FakeSBValue("short_text", "str", _encode_inline_str("short"))
        frame = FakeFrame(
            [short_val],
            symbols=["blood$std.rt.alloc$abc123", "std.rt.free$def456", "unrelated_sym"],
            lang=0,
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            report = self.probe_lldb.inspect(frame, expected_names=("short_text", "long_text"))
        parsed = json.loads(buf.getvalue())
        self.assertEqual(parsed["variable_count"], 1)
        self.assertEqual(parsed["variables"][0]["name"], "short_text")
        self.assertEqual(parsed["explicit_lookup"]["short_text"]["valid"], True)
        self.assertEqual(parsed["explicit_lookup"]["long_text"]["valid"], False)
        self.assertEqual(parsed["runtime_fingerprint"]["symbol_count"], 2)
        self.assertEqual(report["language_enum"], 0)

    def test_inspect_empty_frame_reports_zero_variables(self):
        frame = FakeFrame([], symbols=[], lang=0)
        buf = io.StringIO()
        with redirect_stdout(buf):
            report = self.probe_lldb.inspect(frame, expected_names=("short_text",))
        self.assertEqual(report["variable_count"], 0)
        self.assertFalse(report["explicit_lookup"]["short_text"]["valid"])

    def test_dwarf_patch_is_copy_only(self):
        from scripts.patch_dwarf_lang import patch_elf_dwarf_language

        source = REPO_ROOT / "fixtures" / "probe.out"
        if not source.exists():
            self.skipTest("real ELF fixture is not present on this host")
        original = source.read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            output = pathlib.Path(directory) / "probe.c11.out"
            offsets = patch_elf_dwarf_language(source, output)
            self.assertGreater(len(offsets), 0)
            self.assertEqual(source.read_bytes(), original)
            self.assertNotEqual(output.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
