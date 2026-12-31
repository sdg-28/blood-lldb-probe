"""Read-only LLDB probe for Blood debug values.

Enumerates all in-scope arguments and locals in the stopped frame rather than
assuming fixed variable names, and records compile-unit language metadata plus
runtime symbol fingerprints for Go/No-Go verification.
"""

import hashlib
import json
import re
import lldb


RT_SYMBOL_RE = re.compile(r"^(?:blood\$)?std\.rt\.([A-Za-z0-9_]+)(?:\$[A-Za-z0-9_]+)?$")


def _extract_runtime_fingerprint(target):
    names = set()
    if not target or not target.IsValid():
        return {"symbol_count": 0, "sha256": None, "sample": []}
    for module in target.module_iter():
        symbols = module.symbol_iter() if hasattr(module, "symbol_iter") else (
            module.GetSymbolAtIndex(i) for i in range(module.GetNumSymbols())
        )
        for sym in symbols:
            sym_name = sym.GetName() or ""
            match = RT_SYMBOL_RE.match(sym_name)
            if match:
                names.add(match.group(1))
    ordered = sorted(names)
    digest = hashlib.sha256("\n".join(ordered).encode("utf-8")).hexdigest() if ordered else None
    return {
        "symbol_count": len(ordered),
        "sha256": digest,
        "sample": ordered[:10],
    }


def _read_value_row(value):
    valid = bool(value and value.IsValid())
    row = {
        "name": value.GetName() if valid else None,
        "valid": valid,
    }
    if not valid:
        return row

    load_addr = value.GetLoadAddress()
    row["type"] = value.GetTypeName()
    row["byte_size"] = value.GetByteSize()
    row["value"] = value.GetValue()
    row["summary"] = value.GetSummary()
    row["load_address"] = hex(load_addr) if load_addr != lldb.LLDB_INVALID_ADDRESS else None

    error = lldb.SBError()
    try:
        data = value.GetData()
        size = min(64, data.GetByteSize()) if data and data.IsValid() else 0
        row["data_size"] = data.GetByteSize() if data and data.IsValid() else 0
        if size > 0:
            raw = data.ReadRawData(error, 0, size)
            row["data_hex"] = raw.hex() if not error.Fail() else None
        else:
            row["data_hex"] = None
    except Exception as exc:
        row["data_error"] = repr(exc)
    row["read_memory_error"] = error.GetCString() if error.Fail() else None
    return row


def inspect(frame, expected_names=()):
    cu = frame.GetCompileUnit() if frame and frame.IsValid() else None
    fn = frame.GetFunction() if frame and frame.IsValid() else None
    target = frame.GetThread().GetProcess().GetTarget() if frame and frame.IsValid() else None

    variables = frame.GetVariables(True, True, False, True) if frame and frame.IsValid() else None
    enumerated = []
    if variables and variables.IsValid():
        for idx in range(variables.GetSize()):
            enumerated.append(_read_value_row(variables.GetValueAtIndex(idx)))

    explicit = {}
    for name in expected_names:
        if frame and frame.IsValid():
            explicit[name] = _read_value_row(frame.FindVariable(name))
        else:
            explicit[name] = {"name": name, "valid": False}

    language = fn.GetLanguage() if fn and fn.IsValid() else None
    if language is None and cu and cu.IsValid() and hasattr(cu, "GetLanguage"):
        language = cu.GetLanguage()
    report = {
        "pc": hex(frame.GetPC()) if frame and frame.IsValid() else None,
        "function": frame.GetFunctionName() if frame and frame.IsValid() else None,
        "compile_unit": str(cu.GetFileSpec()) if cu and cu.IsValid() else None,
        "language_enum": language,
        "variable_count": len(enumerated),
        "variables": enumerated,
        "explicit_lookup": explicit,
        "runtime_fingerprint": _extract_runtime_fingerprint(target),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def __lldb_init_module(debugger, internal_dict):
    # Do not auto-execute inspect on import (no active frame yet).
    pass
