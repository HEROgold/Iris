# ruff: noqa: T201, INP001 - a command-line script: printing is its output, and tests/emulator isn't a package.
"""Build a check ROM for ``death_link.lua`` (Iris-Dev#48).

A debug build with the overworld Archipelago base patch, whose new game starts in Elcid past the intro (``town``) or in
the Secret Skills Cave (``dungeon``), with the death link config byte set to ON (1) or off (0), plus the test-only
``death_link_harness.asm``, which lets Lua start a battle the party loses from the field main loop. ``world`` starts in
Elcid too, and sets a marker byte that tells the Lua script to walk out onto the world map (a new game can't start
there) for the received death. Run from ``iris/``::

    uv run python tests/emulator/build_death_link_rom.py <vanilla rom> <out.sfc> on|off [town|dungeon|world]
    Mesen.exe --testRunner <out.sfc> tests/emulator/death_link.lua
"""

import sys
from pathlib import Path


sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / "src")]

from iris.args import parse_args
from iris.build import Options, build
from iris.constants import AP_OPT_DEATH_LINK, DEATH_LINK_CODE_REGION
from iris.enums.patches import Patch
from iris.helpers.addresses import address_from_lorom
from iris.helpers.files import output_bytes, write_file
from iris.patcher import apply_asm_patch
from iris.patches.archipelago.overworld.death_link import write_death_link


ALWAYS_DROP_33 = 0xFB55
"""``CMP $09FB`` at $81:FB55; the ALWAYS_DROP_33 code (which freezes item drops) would make it ``BRA``."""
HARNESS = Path(__file__).parent / "death_link_harness.asm"
HARNESS_REGION = range(0x341C00, 0x341D00)
"""Blank expansion space past BLUE_CHESTS_CODE_REGION; only check ROMs use it."""
MAIN_LOOP_SITE = 0x01BC16
"""$83:BC16: rx.asm's JSL to MainLoop."""
GAME_OVER_SITE = 0x01841A
"""$83:841A: death_link.asm's JSL DeathLinkTX on the game over path."""
SPAWN_MAP, SPAWN_ENTRANCE = 0x01ADAB, 0x01ADB3
"""``LDA #map`` and ``LDA #entrance`` of the new-game spawn (patcher.set_spawn_location; --skip-intro set Elcid 3)."""
SPAWNS = {"town": None, "dungeon": (0x05, 0x01), "world": None}
"""Where the new game starts: Elcid as --skip-intro leaves it, or the Secret Skills Cave's one entrance."""
WORLD_MARKER = HARNESS_REGION.stop - 1
"""$E8:9CFF: 1 tells death_link.lua to test the received death on the world map."""


def _jsl_target(rom: bytes, site: int) -> str:
    assert rom[site] == 0x22
    return f"${int.from_bytes(rom[site + 1 : site + 4], 'little'):06X}"


def main() -> None:
    source, out, state = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    where = sys.argv[4] if len(sys.argv) > 4 else "town"  # noqa: PLR2004 - the optional fourth argument
    assert state in {"on", "off"}, state
    parse_args(["--file", str(source), "--vanilla", "--debug", "--debug-party"])
    options = Options(1, selected_patch=Patch.VANILLA, debug=True, debug_party=True, skip_intro=True, archipelago=True)
    rom = build(source, options)
    defines = {"main_loop": _jsl_target(rom, MAIN_LOOP_SITE)}
    assert address_from_lorom(int(_jsl_target(rom, GAME_OVER_SITE)[1:], 16)) in DEATH_LINK_CODE_REGION
    apply_asm_patch(HARNESS, defines=defines, code_region=HARNESS_REGION)
    if (spawn := SPAWNS[where]) is not None:
        write_file.seek(SPAWN_MAP)
        assert write_file.read(2) == bytes([0xA9, 0x03]), "the new game doesn't spawn in Elcid"
        write_file.seek(SPAWN_ENTRANCE)
        assert write_file.read(2) == bytes([0xA9, 0x03]), "the new game doesn't spawn at Elcid entrance 3"
        write_file.seek(SPAWN_MAP + 1)
        write_file.write(bytes([spawn[0]]))
        write_file.seek(SPAWN_ENTRANCE + 1)
        write_file.write(bytes([spawn[1]]))
    write_file.seek(WORLD_MARKER)
    write_file.write(bytes([int(where == "world")]))
    write_death_link(enabled=state == "on")
    rom = output_bytes()
    assert rom[ALWAYS_DROP_33 : ALWAYS_DROP_33 + 3] == bytes.fromhex("CD FB 09"), "ALWAYS_DROP_33 is in"
    assert address_from_lorom(int(defines["main_loop"][1:], 16)) < HARNESS_REGION.start
    out.write_bytes(rom)
    print("wrote", out, "death link", rom[AP_OPT_DEATH_LINK], "start", where, defines)


if __name__ == "__main__":
    main()
