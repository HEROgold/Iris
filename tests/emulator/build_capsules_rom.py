# ruff: noqa: T201, INP001, E402, S101 - a command-line check script: printing is its output, tests/emulator
# isn't a package, sys.path comes before the imports, and asserts guard the build.
"""Build a check ROM for ``capsules.lua`` (Iris-Dev#47).

A debug build with the linear Archipelago base patch, whose new game starts in Elcid past the intro (entrance 3), with
the capsule-locations config byte set to ON (``on`` 1, ``off`` 0). The capsule maps have no entrance a new game can
spawn at, so the Armor Dog scene (27-B-54: its two message boxes, ``2E(54)``, ``1A(10)`` and ``81(06)``) is copied
into Elcid's entrance script 03-A-03, before its END: it runs as soon as the new game starts. Run from ``iris/``::

    uv run python tests/emulator/build_capsules_rom.py <vanilla rom> <out.sfc> on|off
    Mesen.exe --testRunner <out.sfc> tests/emulator/capsules.lua
"""

import sys
from dataclasses import replace
from pathlib import Path


sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / "src")]

from iris.args import parse_args
from iris.build import Options, build
from iris.constants import AP_OPT_CAPSULE_LOCATIONS, CAPSULE_LOCATIONS_CODE_REGION
from iris.enums.patches import Patch
from iris.helpers.addresses import address_to_lorom
from iris.helpers.files import output_bytes
from iris.patches.archipelago.overworld.capsule_locations import write_capsule_locations
from iris.structures.event_script.containers import MapEvent
from iris.structures.event_script.dump import _signature
from iris.structures.event_script.script import EventScript


ALWAYS_DROP_33 = 0xFB55
"""``CMP $09FB`` at $81:FB55; the ALWAYS_DROP_33 code (which freezes item drops) would make it ``BRA``."""
SPAWN_MAP, SPAWN_ENTRANCE = 0x01ADAB, 0x01ADB3
"""``LDA #map`` and ``LDA #entrance`` of the new-game spawn (--skip-intro: Elcid 3)."""
ELCID, RUBY_CAVE_B1 = 0x03, 0x27
HOOK_SITE = 0x003DA4
"""$80:BDA4: capsule_locations.asm's JSL in event opcode 81's handler."""
END = 0x00


def _script(map_index: int, signature: str) -> tuple[MapEvent, EventScript]:
    map_event = MapEvent.from_index(map_index)
    map_event.read()
    script = next(
        script
        for event_list in map_event.event_lists
        for script in event_list.events
        if _signature(map_index, script) == signature
    )
    return map_event, script


def _copy_armor_dog_scene() -> None:
    """Put 27-B-54's instructions (all but its END) into 03-A-03, before that script's END."""
    _, scene = _script(RUBY_CAVE_B1, "27-B-54")
    body = [instruction for instruction in scene.instructions if instruction.opcode != END]
    assert [i.opcode for i in body][-2:] == [0x1A, 0x81], "27-B-54 doesn't end with 1A(10) 81(06)"
    elcid, entrance = _script(ELCID, "03-A-03")
    end = next(position for position, instruction in enumerate(entrance.instructions) if instruction.opcode == END)
    # 03-A-03 (59(11), END) has no jumps: the copies take END's line on, END moves past them
    first = entrance.instructions[end].line
    copies = [replace(instruction, line=first + i) for i, instruction in enumerate(body)]
    entrance.instructions[end] = replace(entrance.instructions[end], line=first + len(body))
    entrance.instructions[end:end] = copies
    entrance.dirty = True
    elcid.write()


def main() -> None:
    source, out, variant = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    assert variant in {"on", "off"}
    parse_args(["--file", str(source), "--vanilla", "--debug", "--debug-party"])
    options = Options(1, selected_patch=Patch.VANILLA, debug=True, debug_party=True, skip_intro=True, archipelago=True)
    rom = build(source, options)
    assert rom[SPAWN_MAP : SPAWN_MAP + 2] == bytes([0xA9, ELCID]), "the new game doesn't spawn in Elcid"
    assert rom[SPAWN_ENTRANCE : SPAWN_ENTRANCE + 2] == bytes([0xA9, 0x03]), "the new game doesn't spawn at entrance 3"
    _copy_armor_dog_scene()
    write_capsule_locations(enabled=variant == "on")
    rom = output_bytes()
    assert rom[ALWAYS_DROP_33 : ALWAYS_DROP_33 + 3] == bytes.fromhex("CD FB 09"), "ALWAYS_DROP_33 is in"
    jsl = bytes([0x22]) + address_to_lorom(CAPSULE_LOCATIONS_CODE_REGION.start).to_bytes(3, "little")
    assert rom[HOOK_SITE : HOOK_SITE + 4] == jsl, "event opcode 81 isn't hooked"
    out.write_bytes(rom)
    print("wrote", out, "capsule locations", rom[AP_OPT_CAPSULE_LOCATIONS])


if __name__ == "__main__":
    main()
