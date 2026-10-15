# ruff: noqa: T201, INP001 - a command-line script: printing is its output, and tests/emulator isn't a package.
"""Build a check ROM for ``cutscene_guard.lua`` (Iris-Dev#47).

A debug build with the overworld Archipelago base patch (and so cutscene_guard.asm), whose new game starts at a
cutscene's map and entrance with a chosen party, set up by the test-only ``cutscene_guard_harness.asm``:

- ``bridge_no_tia``: 43-A-01 (Cave Bridge B4, Selan and Tia fall) with Maxim, Selan and Guy. Without the guard,
  86(04-79) animates the hidden Maxim and the exit to map 44 waits forever.
- ``tanbel_no_guy``: 1D-A-01 (Tanbel inn, Guy and Tia scripted) with Maxim, Selan and Artea. Without the guard,
  30(04-02) / 30(02-03) teleport Artea to Tia's and Guy's marks.
- ``bridge_full``: 43-A-01 with Maxim, Selan, Tia and Guy, the scripted cast.

The variant's parameters go in the last bytes of the harness region for the Lua script. Run from ``iris/``::

    uv run python tests/emulator/build_cutscene_guard_rom.py <vanilla rom> <out.sfc> <variant>
    Mesen.exe --testRunner <out.sfc> tests/emulator/cutscene_guard.lua
"""

import sys
from pathlib import Path


sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / "src")]

from iris.args import parse_args
from iris.build import Options, build
from iris.constants import CUTSCENE_GUARD_CODE_REGION, NEW_GAME_CODE_REGION
from iris.enums.patches import Patch
from iris.helpers.addresses import address_from_lorom, address_to_lorom
from iris.helpers.files import output_bytes, write_file
from iris.patcher import apply_asm_patch


ALWAYS_DROP_33 = 0xFB55
"""``CMP $09FB`` at $81:FB55; the ALWAYS_DROP_33 code (which freezes item drops) would make it ``BRA``."""
HARNESS = Path(__file__).parent / "cutscene_guard_harness.asm"
HARNESS_REGION = range(0x341C00, 0x341D00)
"""Blank expansion space past BLUE_CHESTS_CODE_REGION; only check ROMs use it."""
PARAMS = HARNESS_REGION.stop - 4
"""$E8:9CFC: the scene's map, the map its exit goes to (0 = none), the watched character (FF = none), 0."""
SPAWN_MAP, SPAWN_ENTRANCE = 0x01ADAB, 0x01ADB3
"""``LDA #map`` and ``LDA #entrance`` of the new-game spawn (patcher.set_spawn_location; --skip-intro set Elcid 3)."""
NEW_GAME_EXIT = bytes.fromhex("8F 9D 09 7E 5C 8E B1 03")
"""new_game.asm's last two instructions: STA $7E099D : JML $03B18E."""
GUARD_SITE = 0x002989
"""$80:A989: the JSL in $80:A986 that cutscene_guard.asm points at its guard (86 and A3)."""
PARTY_FLAG = {0: 1, 1: 2, 2: 3, 3: 4, 4: 6, 5: 5, 6: 7}
"""Character index -> party flag (Tia is flag 6 and Dekar flag 5, lufia2ow's EventFlag)."""
VARIANTS = {
    # variant: (map, entrance, characters, exit map, watched character)
    "bridge_no_tia": (0x43, 0x01, (0, 1, 2), 0x44, 0xFF),
    "tanbel_no_guy": (0x1D, 0x01, (0, 1, 3), 0x00, 3),
    "bridge_full": (0x43, 0x01, (0, 1, 4, 2), 0x44, 0xFF),
}


def main() -> None:
    source, out, variant = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    scene_map, entrance, chars, exit_map, watched = VARIANTS[variant]
    parse_args(["--file", str(source), "--vanilla", "--debug", "--debug-party"])
    options = Options(1, selected_patch=Patch.VANILLA, debug=True, debug_party=True, skip_intro=True, archipelago=True)
    rom = build(source, options)
    guard = address_from_lorom(int.from_bytes(rom[GUARD_SITE + 1 : GUARD_SITE + 4], "little"))
    assert rom[GUARD_SITE] == 0x22, "JSL"
    assert guard in CUTSCENE_GUARD_CODE_REGION, "the cutscene guard isn't in the base patch"
    site = rom.find(NEW_GAME_EXIT, NEW_GAME_CODE_REGION.start, NEW_GAME_CODE_REGION.stop) + 4
    assert site >= NEW_GAME_CODE_REGION.start, "new_game.asm's JML $03B18E not found"
    mask = 0
    for char in chars:
        mask |= 1 << PARTY_FLAG[char]
    defines = {
        "jml_site": f"${address_to_lorom(site):06X}",
        "chars": ",".join(f"${char:02X}" for char in chars),
        "count": str(len(chars)),
        "mask": f"${mask & 0xFE:02X}",
    }
    apply_asm_patch(HARNESS, defines=defines, code_region=range(HARNESS_REGION.start, PARAMS))
    write_file.seek(SPAWN_MAP)
    assert write_file.read(2) == bytes([0xA9, 0x03]), "the new game doesn't spawn in Elcid"
    write_file.seek(SPAWN_ENTRANCE)
    assert write_file.read(2) == bytes([0xA9, 0x03]), "the new game doesn't spawn at Elcid entrance 3"
    write_file.seek(SPAWN_MAP + 1)
    write_file.write(bytes([scene_map]))
    write_file.seek(SPAWN_ENTRANCE + 1)
    write_file.write(bytes([entrance]))
    write_file.seek(PARAMS)
    write_file.write(bytes([scene_map, exit_map, watched, 0]))
    rom = output_bytes()
    assert rom[ALWAYS_DROP_33 : ALWAYS_DROP_33 + 3] == bytes.fromhex("CD FB 09"), "ALWAYS_DROP_33 is in"
    assert rom[site] == 0x5C, "JML Setup"
    out.write_bytes(rom)
    print("wrote", out, variant, defines)


if __name__ == "__main__":
    main()
