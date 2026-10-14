# ruff: noqa: T201, INP001 - a command-line script: printing is its output, and tests/emulator isn't a package.
"""Build a check ROM for ``locked_arrow.lua`` (Iris-Dev#70).

A debug build with the overworld Archipelago base patch whose new game starts in the Secret Skills Cave (map 5, a
dungeon map, so Y fires the selected tool) instead of Elcid, with the locked-Arrow config byte set to LOCKED (0 off,
1 on). Maxim holds the Arrow, selected. The debug build's NO_SCENARIO_ITEMS code is undone: it makes every scenario
item count as held, so a received Progressive Arrow token (457) would never set its bit. Run from ``iris/``::

    uv run python tests/emulator/build_locked_arrow_rom.py <vanilla rom> <out.sfc> 0|1
    Mesen.exe --testRunner <out.sfc> tests/emulator/locked_arrow.lua
"""

import sys
from pathlib import Path


sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / "src")]

from iris.args import parse_args
from iris.build import Options, build
from iris.constants import AP_OPT_LOCKED_ARROW
from iris.enums.patches import Patch
from iris.helpers.files import output_bytes, write_file
from iris.patches.archipelago.overworld.locked_arrow import write_locked_arrow


ALWAYS_DROP_33 = 0xFB55
"""``CMP $09FB`` at $81:FB55; the ALWAYS_DROP_33 code (which freezes item drops) would make it ``BRA``."""
SPAWN_MAP, SPAWN_ENTRANCE = 0x01ADAB, 0x01ADB3
"""``LDA #map`` and ``LDA #entrance`` of the new-game spawn (patcher.set_spawn_location; --skip-intro set Elcid 3)."""
SECRET_SKILLS_CAVE, CAVE_ENTRANCE = 0x05, 0x01
"""The tutorial cave and its one LOAD_MAP entrance; --skip-intro's tutorial flags keep its lessons from running."""
NO_SCENARIO_ITEMS = 0x017B80
"""$82:FB80: ``AND $091E,Y`` in the held? lookup ($39); NO_SCENARIO_ITEMS makes it ``RTS`` ($60)."""
VANILLA_AND, RTS = 0x39, 0x60
HOOK_SITE = 0x01C26A
"""$83:C26A: locked_arrow.asm's JSL and BCS."""
JSL, BCS = 0x22, 0xB0


def main() -> None:
    source, out, locked = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
    parse_args(["--file", str(source), "--vanilla", "--debug", "--debug-party"])
    options = Options(1, selected_patch=Patch.VANILLA, debug=True, debug_party=True, skip_intro=True, archipelago=True)
    build(source, options)
    write_file.seek(SPAWN_MAP)
    assert write_file.read(2) == bytes([0xA9, 0x03]), "the new game doesn't spawn in Elcid"
    write_file.seek(SPAWN_ENTRANCE)
    assert write_file.read(2) == bytes([0xA9, 0x03]), "the new game doesn't spawn at Elcid entrance 3"
    write_file.seek(SPAWN_MAP + 1)
    write_file.write(bytes([SECRET_SKILLS_CAVE]))
    write_file.seek(SPAWN_ENTRANCE + 1)
    write_file.write(bytes([CAVE_ENTRANCE]))
    write_file.seek(NO_SCENARIO_ITEMS)
    assert write_file.read(1)[0] in (VANILLA_AND, RTS)
    write_file.seek(NO_SCENARIO_ITEMS)
    write_file.write(bytes([VANILLA_AND]))
    write_locked_arrow(locked=bool(locked))
    rom = output_bytes()
    assert rom[ALWAYS_DROP_33 : ALWAYS_DROP_33 + 3] == bytes.fromhex("CD FB 09"), "ALWAYS_DROP_33 is in"
    assert rom[NO_SCENARIO_ITEMS] == VANILLA_AND, "NO_SCENARIO_ITEMS is in"
    assert rom[HOOK_SITE] == JSL, "the tool-fire routine isn't hooked"
    assert rom[HOOK_SITE + 4] == BCS, "the tool-fire routine isn't hooked"
    out.write_bytes(rom)
    print("wrote", out, "locked arrow", rom[AP_OPT_LOCKED_ARROW])


if __name__ == "__main__":
    main()
