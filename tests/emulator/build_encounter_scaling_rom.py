# ruff: noqa: T201, INP001, E402, S101, CPY001, PLR2004 - a command-line check script: printing is its output, tests/emulator
# isn't a package, sys.path comes before the imports, and asserts guard the build.
"""Build a check ROM for ``encounter_scaling.lua`` (Iris-Dev#25, #88).

A debug build with the overworld Archipelago base patch whose new game starts in the Secret Skills Cave (map 05, a
dungeon with roaming monsters). ``off`` keeps the base patch's config bytes (scaling off); ``on LOW HIGH`` writes them
as the apworld does (on, LOW in two's complement, HIGH - LOW + 1). The test-only ``encounter_scaling_harness.asm`` lets
Lua start a battle from the field main loop. Run from ``iris/``::

    uv run python tests/emulator/build_encounter_scaling_rom.py <vanilla rom> <out.sfc> off|on [LOW HIGH]
    Mesen.exe --testRunner <out.sfc> tests/emulator/encounter_scaling.lua
"""

import sys
from pathlib import Path


sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / "src")]

from iris.args import parse_args
from iris.build import Options, build
from iris.constants import AP_OPT_SCALING_ENABLED, AP_OPT_SCALING_LOW, AP_OPT_SCALING_RANGE
from iris.enums.patches import Patch
from iris.helpers.addresses import address_from_lorom
from iris.helpers.files import output_bytes, write_file
from iris.patcher import apply_asm_patch


ALWAYS_DROP_33 = 0xFB55
"""``CMP $09FB`` at $81:FB55; the ALWAYS_DROP_33 code (which freezes item drops) would make it ``BRA``."""
HARNESS = Path(__file__).parent / "encounter_scaling_harness.asm"
HARNESS_REGION = range(0x341C00, 0x341D00)
"""Blank expansion space past BLUE_CHESTS_CODE_REGION; only check ROMs use it."""
MAIN_LOOP_SITE = 0x01BC16
"""$83:BC16: rx.asm's JSL to MainLoop."""
SPAWN_MAP, SPAWN_ENTRANCE = 0x01ADAB, 0x01ADB3
"""``LDA #map`` and ``LDA #entrance`` of the new-game spawn (patcher.set_spawn_location; --skip-intro set Elcid 3)."""
SKILL_CAVE = (0x05, 0x01)
"""The Secret Skills Cave and its one entrance."""


def _jsl_target(rom: bytes, site: int) -> str:
    assert rom[site] == 0x22
    return f"${int.from_bytes(rom[site + 1:site + 4], 'little'):06X}"


def main() -> None:
    source, out, kind = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    assert kind in {"on", "off"}, kind
    parse_args(["--file", str(source), "--vanilla", "--debug", "--debug-party"])
    options = Options(1, selected_patch=Patch.VANILLA, debug=True, debug_party=True, skip_intro=True, archipelago=True)
    rom = build(source, options)
    defines = {"main_loop": _jsl_target(rom, MAIN_LOOP_SITE)}
    apply_asm_patch(HARNESS, defines=defines, code_region=HARNESS_REGION)
    write_file.seek(SPAWN_MAP)
    assert write_file.read(2) == bytes([0xA9, 0x03]), "the new game doesn't spawn in Elcid"
    write_file.seek(SPAWN_ENTRANCE)
    assert write_file.read(2) == bytes([0xA9, 0x03]), "the new game doesn't spawn at Elcid entrance 3"
    write_file.seek(SPAWN_MAP + 1)
    write_file.write(bytes([SKILL_CAVE[0]]))
    write_file.seek(SPAWN_ENTRANCE + 1)
    write_file.write(bytes([SKILL_CAVE[1]]))
    if kind == "on":
        low, high = int(sys.argv[4]), int(sys.argv[5])
        for offset, value in (
            (AP_OPT_SCALING_ENABLED, 1),
            (AP_OPT_SCALING_LOW, low.to_bytes(1, "little", signed=True)[0]),
            (AP_OPT_SCALING_RANGE, high - low + 1),
        ):
            write_file.seek(offset)
            write_file.write(bytes([value]))
    rom = output_bytes()
    assert rom[ALWAYS_DROP_33 : ALWAYS_DROP_33 + 3] == bytes.fromhex("CD FB 09"), "ALWAYS_DROP_33 is in"
    assert address_from_lorom(int(defines["main_loop"][1:], 16)) < HARNESS_REGION.start
    out.write_bytes(rom)
    print("wrote", out, "scaling", rom[AP_OPT_SCALING_ENABLED], rom[AP_OPT_SCALING_LOW], rom[AP_OPT_SCALING_RANGE])


if __name__ == "__main__":
    main()
