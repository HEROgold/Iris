# ruff: noqa: T201, INP001, E402, S101, CPY001, PLR2004 - a command-line check script: printing is its output, tests/emulator
# isn't a package, sys.path comes before the imports, and asserts guard the build.
"""Build a check ROM for ``scenario_items.lua`` (Iris-Dev#26).

A debug build with the overworld Archipelago base patch, whose new game starts in Elcid past the intro, with the
scenario-item mode byte set to MODE (0 vanilla removals, 1 no removals). The debug build's NO_SCENARIO_ITEMS code is
undone: it makes every scenario item count as held, which the check needs to see. The test-only
``scenario_items_harness.asm`` lets Lua run the removals from the field main loop. Run from ``iris/``::

    uv run python tests/emulator/build_scenario_items_rom.py <vanilla rom> <out.sfc> 0|1
    Mesen.exe --testRunner <out.sfc> tests/emulator/scenario_items.lua
"""

import sys
from pathlib import Path


sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / "src")]

from iris.args import parse_args
from iris.build import Options, build
from iris.constants import AP_OPT_SCENARIO_ITEM_MODE
from iris.enums.patches import Patch
from iris.helpers.addresses import address_from_lorom
from iris.helpers.files import output_bytes, write_file
from iris.patcher import apply_asm_patch


ALWAYS_DROP_33 = 0xFB55
"""``CMP $09FB`` at $81:FB55; the ALWAYS_DROP_33 code (which freezes item drops) would make it ``BRA``."""
NO_SCENARIO_ITEMS = 0x017B80
"""$82:FB80: ``AND $091E,Y`` in the held? lookup ($39); NO_SCENARIO_ITEMS makes it ``RTS`` ($60)."""
VANILLA_AND, RTS = 0x39, 0x60
HARNESS = Path(__file__).parent / "scenario_items_harness.asm"
HARNESS_REGION = range(0x341C00, 0x341D00)
"""Blank expansion space past BLUE_CHESTS_CODE_REGION; only check ROMs use it."""
MAIN_LOOP_SITE = 0x01BC16
"""$83:BC16: rx.asm's JSL to MainLoop."""


def _jsl_target(rom: bytes, site: int) -> str:
    assert rom[site] == 0x22
    return f"${int.from_bytes(rom[site + 1:site + 4], 'little'):06X}"


def main() -> None:
    source, out, mode = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
    parse_args(["--file", str(source), "--vanilla", "--debug", "--debug-party"])
    options = Options(1, selected_patch=Patch.VANILLA, debug=True, debug_party=True, skip_intro=True, archipelago=True)
    rom = build(source, options)
    defines = {"main_loop": _jsl_target(rom, MAIN_LOOP_SITE)}
    apply_asm_patch(HARNESS, defines=defines, code_region=HARNESS_REGION)
    write_file.seek(NO_SCENARIO_ITEMS)
    assert write_file.read(1)[0] in (VANILLA_AND, RTS)
    write_file.seek(NO_SCENARIO_ITEMS)
    write_file.write(bytes([VANILLA_AND]))
    write_file.seek(AP_OPT_SCENARIO_ITEM_MODE)
    write_file.write(bytes([mode]))
    rom = output_bytes()
    assert rom[ALWAYS_DROP_33 : ALWAYS_DROP_33 + 3] == bytes.fromhex("CD FB 09"), "ALWAYS_DROP_33 is in"
    assert rom[NO_SCENARIO_ITEMS] == VANILLA_AND, "NO_SCENARIO_ITEMS is in"
    assert address_from_lorom(int(defines["main_loop"][1:], 16)) < HARNESS_REGION.start
    out.write_bytes(rom)
    print("wrote", out, "mode", rom[AP_OPT_SCENARIO_ITEM_MODE], defines)


if __name__ == "__main__":
    main()
