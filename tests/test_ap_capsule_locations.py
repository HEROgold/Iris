"""Capsule locations (Iris-Dev#47): the linear Archipelago base patch hooks event opcode 81 (a capsule joins) at
$80:BDA4 so that, with the config block's capsule-locations byte at 1, the seven capsule scenes give nothing; RX's
ReceiveCapsule then leaves the species' story flag alone. Open world and a plain build keep the vanilla handler. What the
code does at run time is checked in Mesen (tests/emulator/capsules.lua)."""

from collections.abc import Iterator

import pytest
from iris.build import Options, build
from iris.constants import AP_OPT_CAPSULE_LOCATIONS, CAPSULE_LOCATIONS_CODE_REGION, RX_CODE_REGION
from iris.enums.patches import Patch
from iris.helpers.addresses import address_to_lorom
from iris.helpers.files import original_file, session, use
from iris.structures.event_script.containers import MapEvent
from iris.structures.event_script.dump import _signature
from iris.structures.monster import Monster
from iris.structures.shop import Shop
from iris.tables import select, selected


HANDLER = 0x003D99
"""$80:BD99, event opcode 81's handler."""
VANILLA_HANDLER = bytes.fromhex("20 B7 C0 85 31 8B 5A A9 03 85 30 22 EA AF 83 64 6A 22 46 E7 82 20 50 A3 7A AB A9 01 0C 22 06")
"""JSR $C0B7 : STA $31 : PHB : PHY : LDA #3 : STA $30 : JSL $83AFEA : STZ $6A : JSL $82E746 : JSR $A350 : PLY : PLB :
LDA #1 : TSB $0622, then the BRL to the next opcode at $80:BDB8."""
HOOK_SITE = 0x003DA4
"""$80:BDA4: JSL $83AFEA, the fade-out before the naming menu."""
NEXT_OPCODE = 0x003DB8
"""$80:BDB8: BRL $9D00."""
CAPSULE_SCENES = {
    0: ("0E-C-01", 0x08),
    1: ("49-B-54", 0x09),
    2: ("70-B-57", 0x0C),
    3: ("EF-B-50", 0x0D),
    4: ("ED-B-50", 0x0E),
    5: ("7E-B-52", 0x0F),
    6: ("27-B-54", 0x10),
}
"""Species -> the scene that gives it with 81(species), and the story flag it sets (the location's flag)."""
SET_FLAG = 0x1A


def _long(address: int) -> bytes:
    return address.to_bytes(3, "little")


def _option() -> bytes:
    return _long(address_to_lorom(AP_OPT_CAPSULE_LOCATIONS))


@pytest.fixture(autouse=True)
def _restore_session() -> Iterator[None]:
    """build() swaps the session; give the rest of the suite back the one conftest opened."""
    rom, patch = session(), selected()
    verify_pointers, easy_mode = Shop.verify_pointers, Monster.easy_mode
    yield
    Shop.verify_pointers, Monster.easy_mode = verify_pointers, easy_mode
    select(patch)
    use(rom)


@pytest.fixture(scope="module")
def source() -> bytes:
    return original_file.read_bytes()


def _build(source: bytes, *, open_world: bool) -> Iterator[bytes]:
    rom, patch = session(), selected()
    verify_pointers, easy_mode = Shop.verify_pointers, Monster.easy_mode
    yield build(source, Options(1, selected_patch=Patch.VANILLA, archipelago=True, open_world=open_world))
    Shop.verify_pointers, Monster.easy_mode = verify_pointers, easy_mode
    select(patch)
    use(rom)


@pytest.fixture(scope="module")
def linear(source: bytes) -> Iterator[bytes]:
    """Built once; module fixtures run before _restore_session, so this one restores its own."""
    yield from _build(source, open_world=False)


@pytest.fixture(scope="module")
def open_world(source: bytes) -> Iterator[bytes]:
    yield from _build(source, open_world=True)


def test_vanilla_handler(source: bytes) -> None:
    assert source[HANDLER : HANDLER + len(VANILLA_HANDLER)] == VANILLA_HANDLER
    assert source[NEXT_OPCODE] == 0x82, "BRL"


def test_each_capsule_scene_sets_its_flag_before_81() -> None:
    """The scene's 1A(flag) runs before its 81(species), so with 81 a no-op the flag still reports the location."""
    for species, (signature, flag) in CAPSULE_SCENES.items():
        map_index = int(signature[:2], 16)
        map_event = MapEvent.from_index(map_index)
        map_event.read()
        script = next(
            script
            for event_list in map_event.event_lists
            for script in event_list.events
            if _signature(map_index, script) == signature
        )
        ops = [(instruction.opcode, instruction.operands[:1]) for instruction in script.instructions]
        assert (0x81, [species]) in ops, signature
        assert ops.index((SET_FLAG, [flag])) < ops.index((0x81, [species])), signature


def test_linear_hooks_opcode_81(linear: bytes) -> None:
    jsl = bytes([0x22]) + _long(address_to_lorom(CAPSULE_LOCATIONS_CODE_REGION.start))
    assert linear[HANDLER:HOOK_SITE] == VANILLA_HANDLER[: HOOK_SITE - HANDLER]
    assert linear[HOOK_SITE : HOOK_SITE + 4] == jsl
    assert linear[HOOK_SITE + 4 : HANDLER + len(VANILLA_HANDLER)] == VANILLA_HANDLER[HOOK_SITE + 4 - HANDLER :]


def test_the_hook_skips_the_join_with_the_byte_on(linear: bytes) -> None:
    code = linear[CAPSULE_LOCATIONS_CODE_REGION.start : CAPSULE_LOCATIONS_CODE_REGION.stop]
    # LDA.l option : BNE .skip : JML $83AFEA ; .skip: PLA x3 : PLY : PLB : JML $80BDB8
    head = bytes([0xAF]) + _option() + bytes.fromhex("D0 04 5C EA AF 83 68 68 68 7A AB 5C B8 BD 80")
    assert code.startswith(head)
    assert not any(code[len(head) :]), "the rest of the region is free"


def test_receive_capsule_skips_the_flag_with_the_byte_on(linear: bytes, open_world: bytes) -> None:
    for rom in (linear, open_world):
        code = rom[RX_CODE_REGION.start : RX_CODE_REGION.stop]
        # LDA.l option : BNE .no_flag (22 bytes: LDA.l CapsuleFlagOffset,X ... STA $077E,Y) : LDA #1 : STA.l $7E11BB,X
        start = code.index(bytes([0xAF]) + _option() + bytes.fromhex("D0 16 BF"))
        flag_write = code[start + 6 : start + 6 + 0x16]
        assert flag_write.endswith(bytes.fromhex("99 7E 07")), "STA $077E,Y, the story flag"
        assert code[start + 6 + 0x16 : start + 6 + 0x16 + 6] == bytes.fromhex("A9 01 9F BB 11 7E")


def test_default_is_off(linear: bytes, open_world: bytes) -> None:
    assert linear[AP_OPT_CAPSULE_LOCATIONS] == 0
    assert open_world[AP_OPT_CAPSULE_LOCATIONS] == 0


def test_open_world_keeps_the_vanilla_handler(open_world: bytes) -> None:
    assert open_world[HANDLER : HANDLER + len(VANILLA_HANDLER)] == VANILLA_HANDLER
    assert not any(open_world[CAPSULE_LOCATIONS_CODE_REGION.start : CAPSULE_LOCATIONS_CODE_REGION.stop])


def test_plain_build_keeps_the_vanilla_handler(source: bytes) -> None:
    rom = build(source, Options(1, selected_patch=Patch.VANILLA))
    assert rom[HANDLER : HANDLER + len(VANILLA_HANDLER)] == VANILLA_HANDLER
