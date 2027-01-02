#!/usr/bin/env python3
"""Precisely patch DW_AT_language=0xb100 -> DW_LANG_C11 (0x001d) in an ELF64 copy.

Used strictly as a controlled experiment to verify whether Blood's custom DWARF
language code (0xb100) is the sole reason upstream LLDB 18 skips local variables.
Never mutates the input binary in place.
"""

import pathlib
import shutil
import struct
import sys


DW_AT_LANGUAGE = 0x13
DW_FORM_ADDR = 0x01
DW_FORM_DATA2 = 0x05
DW_FORM_DATA4 = 0x06
DW_FORM_DATA8 = 0x07
DW_FORM_STRING = 0x08
DW_FORM_DATA1 = 0x0B
DW_FORM_FLAG = 0x0C
DW_FORM_SDATA = 0x0D
DW_FORM_STRP = 0x0E
DW_FORM_UDATA = 0x0F
DW_FORM_SEC_OFFSET = 0x17
DW_FORM_FLAG_PRESENT = 0x19
DW_FORM_STRX = 0x1A
DW_FORM_ADDRX = 0x1B
DW_FORM_LINE_STRP = 0x1F
DW_FORM_IMPLICIT_CONST = 0x21
DW_FORM_LOCLISTX = 0x22
DW_FORM_RNGLISTX = 0x23
DW_FORM_STRX1 = 0x25
DW_FORM_STRX2 = 0x26
DW_FORM_STRX4 = 0x28
DW_FORM_ADDRX1 = 0x29
DW_FORM_ADDRX2 = 0x2A
DW_FORM_ADDRX4 = 0x2C

BLOOD_LANG = 0xB100
DW_LANG_C11 = 0x001D


def _read_uleb128(buf, pos):
    result = 0
    shift = 0
    while True:
        byte = buf[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if (byte & 0x80) == 0:
            return result, pos
        shift += 7


def _read_sleb128(buf, pos):
    result = 0
    shift = 0
    while True:
        byte = buf[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        shift += 7
        if (byte & 0x80) == 0:
            if byte & 0x40:
                result |= -(1 << shift)
            return result, pos


def _find_elf64_sections(buf):
    if buf[:4] != b"\x7fELF" or buf[4] != 2 or buf[5] != 1:
        raise ValueError("Only 64-bit little-endian ELF binaries are supported")
    e_shoff = struct.unpack_from("<Q", buf, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", buf, 58)
    shstr_off = struct.unpack_from("<Q", buf, e_shoff + e_shstrndx * e_shentsize + 24)[0]
    shstr_size = struct.unpack_from("<Q", buf, e_shoff + e_shstrndx * e_shentsize + 32)[0]
    shstr = buf[shstr_off : shstr_off + shstr_size]

    sections = {}
    for i in range(e_shnum):
        ent = e_shoff + i * e_shentsize
        sh_name = struct.unpack_from("<I", buf, ent)[0]
        sh_offset, sh_size = struct.unpack_from("<QQ", buf, ent + 24)
        end = shstr.index(b"\x00", sh_name)
        name = shstr[sh_name:end].decode("ascii", errors="replace")
        sections[name] = (sh_offset, sh_size)
    return sections


def _parse_abbrev_table(abbrev_buf, start_offset):
    pos = start_offset
    table = {}
    while pos < len(abbrev_buf):
        code, pos = _read_uleb128(abbrev_buf, pos)
        if code == 0:
            break
        tag, pos = _read_uleb128(abbrev_buf, pos)
        _has_children = abbrev_buf[pos]
        pos += 1
        attrs = []
        while True:
            attr, pos = _read_uleb128(abbrev_buf, pos)
            form, pos = _read_uleb128(abbrev_buf, pos)
            if attr == 0 and form == 0:
                break
            if form == DW_FORM_IMPLICIT_CONST:
                _, pos = _read_sleb128(abbrev_buf, pos)
            attrs.append((attr, form))
        table[code] = (tag, attrs)
    return table


def _skip_form(buf, pos, form, addr_size, offset_size):
    if form in (DW_FORM_DATA1, DW_FORM_FLAG, DW_FORM_STRX1, DW_FORM_ADDRX1):
        return pos + 1
    if form in (DW_FORM_DATA2, DW_FORM_STRX2, DW_FORM_ADDRX2):
        return pos + 2
    if form in (DW_FORM_DATA4, DW_FORM_STRX4, DW_FORM_ADDRX4):
        return pos + 4
    if form == DW_FORM_DATA8:
        return pos + 8
    if form == DW_FORM_ADDR:
        return pos + addr_size
    if form in (DW_FORM_STRP, DW_FORM_SEC_OFFSET, DW_FORM_LINE_STRP):
        return pos + offset_size
    if form == DW_FORM_STRING:
        return buf.index(b"\x00", pos) + 1
    if form in (DW_FORM_UDATA, DW_FORM_STRX, DW_FORM_ADDRX, DW_FORM_RNGLISTX, DW_FORM_LOCLISTX):
        _, pos = _read_uleb128(buf, pos)
        return pos
    if form == DW_FORM_SDATA:
        _, pos = _read_sleb128(buf, pos)
        return pos
    if form in (DW_FORM_FLAG_PRESENT, DW_FORM_IMPLICIT_CONST):
        return pos
    raise ValueError(f"Unsupported DWARF form 0x{form:x} while scanning CU header")


def patch_elf_dwarf_language(src_path, dst_path, old_lang=BLOOD_LANG, new_lang=DW_LANG_C11):
    raw = bytearray(pathlib.Path(src_path).read_bytes())
    sections = _find_elf64_sections(raw)
    if ".debug_info" not in sections or ".debug_abbrev" not in sections:
        raise ValueError("Missing .debug_info or .debug_abbrev section")

    info_off, info_size = sections[".debug_info"]
    abbrev_off, abbrev_size = sections[".debug_abbrev"]
    abbrev_buf = bytes(raw[abbrev_off : abbrev_off + abbrev_size])

    pos = info_off
    end = info_off + info_size
    patched_offsets = []

    while pos < end:
        unit_len = struct.unpack_from("<I", raw, pos)[0]
        if unit_len == 0:
            break
        if unit_len == 0xFFFFFFFF:
            offset_size = 8
            unit_len = struct.unpack_from("<Q", raw, pos + 4)[0]
            hdr = pos + 12
        else:
            offset_size = 4
            hdr = pos + 4
        next_cu = hdr + unit_len

        version = struct.unpack_from("<H", raw, hdr)[0]
        if version == 4:
            abbrev_rel = struct.unpack_from("<Q" if offset_size == 8 else "<I", raw, hdr + 2)[0]
            addr_size = raw[hdr + 2 + offset_size]
            die_pos = hdr + 2 + offset_size + 1
        elif version == 5:
            unit_type = raw[hdr + 2]
            if unit_type != 1:
                pos = next_cu
                continue
            addr_size = raw[hdr + 3]
            abbrev_rel = struct.unpack_from("<Q" if offset_size == 8 else "<I", raw, hdr + 4)[0]
            die_pos = hdr + 4 + offset_size
        else:
            pos = next_cu
            continue

        abbrev_table = _parse_abbrev_table(abbrev_buf, abbrev_rel)
        abbrev_code, die_pos = _read_uleb128(raw, die_pos)
        if abbrev_code in abbrev_table:
            _tag, attrs = abbrev_table[abbrev_code]
            for attr, form in attrs:
                if attr == DW_AT_LANGUAGE:
                    if form == DW_FORM_DATA2:
                        val = struct.unpack_from("<H", raw, die_pos)[0]
                        if val == old_lang:
                            struct.pack_into("<H", raw, die_pos, new_lang)
                            patched_offsets.append(die_pos)
                    else:
                        print(f"warning: DW_AT_language uses unexpected form 0x{form:x}", file=sys.stderr)
                    break
                die_pos = _skip_form(raw, die_pos, form, addr_size, offset_size)

        pos = next_cu

    pathlib.Path(dst_path).write_bytes(raw)
    shutil.copymode(src_path, dst_path)
    return patched_offsets


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: patch_dwarf_lang.py INPUT_ELF OUTPUT_ELF")
    offsets = patch_elf_dwarf_language(sys.argv[1], sys.argv[2])
    print(f"patched_cu_count={len(offsets)}")
    for off in offsets:
        print(f"  patched .debug_info file_offset=0x{off:x} (0x{BLOOD_LANG:04x} -> 0x{DW_LANG_C11:04x})")
