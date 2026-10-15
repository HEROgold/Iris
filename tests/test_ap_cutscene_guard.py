"""Cutscene guard (Iris-Dev#47): every overworld Archipelago base patch, linear and open world, hooks the actor lookup
of the seven event opcodes that ignore a failed lookup (30, 31, 34, 6C, 86, 89, A3), so a command on a party member
(actor 00-06) with no object is skipped instead of acting on the previous command's object. A plain build keeps the
vanilla handlers. What the code does at run time is checked in Mesen (tests/emulator/cutscene_guard.lua)."""

from collections.abc import Iterator

import pytest
from iris.build import Options, build
from iris.constants import CUTSCENE_GUARD_CODE_REGION
from iris.enums.patches import Patch
from iris.helpers.addresses import address_from_lorom, address_to_lorom
from iris.helpers.files import original_file, session, use
from iris.structures.event_script.opcodes import OPERAND_SHAPES
from iris.structures.monster import Monster
from iris.structures.shop import Shop
from iris.tables import select, selected


VISIBLE = 0x80BF6F
"""$80:BF6F: find actor A's object, skipping hidden ones."""
ANY = 0x80BF92
"""$80:BF92: find actor A's object, hidden or not."""
NEXT_OPCODE = 0x809D00
HOOKS = {
    # opcode: (SNES address of the JSL to the lookup, the lookup)
    0x30: (0x80A731, VISIBLE),
    0x31: (0x80A797, VISIBLE),
    0x34: (0x80A8FB, VISIBLE),
    0x6C: (0x80B07B, ANY),
    0x89: (0x80AFEA, VISIBLE),
    0x86: (0x80A989, VISIBLE),
    0xA3: (0x80A989, VISIBLE),
}
"""Each hook site is ``JSR $C0B7 : JSL lookup``; 86 and A3 share theirs, inside $80:A986."""
READ_OPERAND = bytes.fromhex("20 B7 C0")


def _long(address: int) -> bytes:
    return address.to_bytes(3, "little")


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


def test_vanilla_sites(source: bytes) -> None:
    for site, lookup in HOOKS.values():
        offset = address_from_lorom(site)
        assert source[offset - 3 : offset] == READ_OPERAND
        assert source[offset : offset + 4] == bytes([0x22]) + _long(lookup)


@pytest.mark.parametrize("ap", ["linear", "open_world"])
def test_ap_hooks_each_site(ap: str, request: pytest.FixtureRequest) -> None:
    """The JSL goes to a guard in the region: CMP #7 : BCS .npc : JSL lookup : BCS .absent : RTL ; .absent: LDX #left,
    and .npc tail-jumps to the vanilla lookup. ``left`` is the opcode's operands after the actor."""
    rom: bytes = request.getfixturevalue(ap)
    for opcode, (site, lookup) in HOOKS.items():
        offset = address_from_lorom(site)
        assert rom[offset - 3 : offset] == READ_OPERAND
        assert rom[offset] == 0x22, "JSL"
        guard = address_from_lorom(int.from_bytes(rom[offset + 1 : offset + 4], "little"))
        assert guard in CUTSCENE_GUARD_CODE_REGION
        code = rom[guard : guard + 20]
        assert code[:3] == bytes.fromhex("C9 07 B0"), "CMP #7 : BCS .npc"
        assert code[4:8] == bytes([0x22]) + _long(lookup)
        assert code[8:11] == bytes.fromhex("B0 01 6B"), "BCS .absent : RTL"
        npc = guard + 4 + code[3]
        assert rom[npc : npc + 4] == bytes([0x5C]) + _long(lookup), "JML lookup"
        left = len(OPERAND_SHAPES[opcode]) - 1
        if site == 0x80A989:
            assert code[11:16] == bytes([0x68] * 5), "drops its own and $A986's return addresses"
            assert code[16:19] == bytes([0xA2]) + left.to_bytes(2, "little")
        else:
            assert code[11:14] == bytes([0xA2]) + left.to_bytes(2, "little")


@pytest.mark.parametrize("ap", ["linear", "open_world"])
def test_ap_skip_goes_to_the_next_opcode(ap: str, request: pytest.FixtureRequest) -> None:
    rom: bytes = request.getfixturevalue(ap)
    code = rom[CUTSCENE_GUARD_CODE_REGION.start : CUTSCENE_GUARD_CODE_REGION.stop]
    assert bytes([0x5C]) + _long(NEXT_OPCODE) in code
    assert address_to_lorom(CUTSCENE_GUARD_CODE_REGION.start) >> 16 == 0xE8


def test_plain_build_keeps_the_vanilla_handlers(source: bytes) -> None:
    rom = build(source, Options(1, selected_patch=Patch.VANILLA))
    for site, lookup in HOOKS.values():
        offset = address_from_lorom(site)
        assert rom[offset : offset + 4] == bytes([0x22]) + _long(lookup)
    assert not any(rom[CUTSCENE_GUARD_CODE_REGION.start : CUTSCENE_GUARD_CODE_REGION.stop])
