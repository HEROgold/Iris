"""The locked Arrow (Iris-Dev#70): an Archipelago build hooks the tool-fire routine at $83:C26A, reads the config
block's locked-Arrow byte (off by default) and flag 239, and RX sets the flag for a received Arrow or a first
Progressive Arrow; a plain build keeps the vanilla routine. What the code does at run time is checked in Mesen
(tests/emulator/locked_arrow.lua)."""

from collections.abc import Iterator

import pytest
from iris.build import Options, build
from iris.constants import AP_OPT_LOCKED_ARROW, LOCKED_ARROW_CODE_REGION, RX_CODE_REGION
from iris.enums.flags import EventFlag
from iris.enums.patches import Patch
from iris.helpers.addresses import address_to_lorom
from iris.helpers.files import original_file, session, use
from iris.structures.monster import Monster
from iris.structures.shop import Shop
from iris.tables import select, selected


HOOK_SITE = 0x01C26A
"""$83:C26A, in the tool-fire routine $83:C24F."""
VANILLA = bytes.fromhex("AD 20 0C 8D 07 0A")
"""LDA $0C20 : STA $0A07, the selected tool's high byte."""
BEFORE = bytes.fromhex("AD 1F 0C 8D 06 0A")
"""LDA $0C1F : STA $0A06, left as it is."""
AFTER = bytes.fromhex("20 92 C6 29 0F")
"""JSR $C692 : AND #$0F, the tool's kind, left as it is."""
NOT_FIRED = 0x01C289
"""$83:C289: the routine's RTS, where the hook's BCS goes."""
FLAG_BYTE = 0x7E077E + (EventFlag.RECEIVED_ARROW >> 3)
FLAG_BIT = 1 << (EventFlag.RECEIVED_ARROW & 7)


def _long(address: int) -> bytes:
    return address.to_bytes(3, "little")


def _option() -> bytes:
    return _long(address_to_lorom(AP_OPT_LOCKED_ARROW))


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


@pytest.fixture(scope="module", params=[False, True], ids=["linear", "open_world"])
def ap_rom(request: pytest.FixtureRequest, source: bytes) -> Iterator[bytes]:
    """Built once per base patch; module fixtures run before _restore_session, so this one restores its own."""
    rom, patch = session(), selected()
    verify_pointers, easy_mode = Shop.verify_pointers, Monster.easy_mode
    yield build(source, Options(1, selected_patch=Patch.VANILLA, archipelago=True, open_world=request.param))
    Shop.verify_pointers, Monster.easy_mode = verify_pointers, easy_mode
    select(patch)
    use(rom)


def test_flag_is_239() -> None:
    assert EventFlag.RECEIVED_ARROW == 239
    assert (FLAG_BYTE, FLAG_BIT) == (0x7E079B, 0x80)


def test_vanilla_site(source: bytes) -> None:
    assert source[HOOK_SITE - 6:HOOK_SITE] == BEFORE
    assert source[HOOK_SITE:HOOK_SITE + 6] == VANILLA
    assert source[HOOK_SITE + 6:HOOK_SITE + 11] == AFTER
    assert source[NOT_FIRED] == 0x60


def test_archipelago_hooks_the_tool_fire_routine(ap_rom: bytes) -> None:
    jsl = bytes([0x22]) + _long(address_to_lorom(LOCKED_ARROW_CODE_REGION.start))
    bcs = bytes([0xB0, NOT_FIRED - (HOOK_SITE + 6)])
    assert ap_rom[HOOK_SITE - 6:HOOK_SITE] == BEFORE
    assert ap_rom[HOOK_SITE:HOOK_SITE + 6] == jsl + bcs
    assert ap_rom[HOOK_SITE + 6:HOOK_SITE + 11] == AFTER


def test_the_hook_reads_the_option_flag_and_tool(ap_rom: bytes) -> None:
    code = ap_rom[LOCKED_ARROW_CODE_REGION.start:LOCKED_ARROW_CODE_REGION.stop]
    # the overwritten copy, LDA.l option : CMP #1 : BNE, LDA.l flag byte : AND #bit : BNE, LDA $0A06 : CMP #$A9 : BNE
    head = VANILLA + bytes([0xAF]) + _option() + bytes.fromhex("C9 01 D0 1A")
    head += bytes([0xAF]) + _long(FLAG_BYTE) + bytes([0x29, FLAG_BIT, 0xD0, 0x12])
    head += bytes.fromhex("AD 06 0A C9 A9 D0 0B AD 07 0A 29 01 C9 01 D0 02 38 6B 18 6B")
    assert code.startswith(head)
    assert not any(code[len(head):]), "the rest of the region is free"


def test_rx_unlocks_the_arrow(ap_rom: bytes) -> None:
    code = ap_rom[RX_CODE_REGION.start:RX_CODE_REGION.stop]
    assert bytes.fromhex("C9 A9 01") in code, "RX singles out a received Arrow (CMP #$01A9)"
    # UnlockArrow: LDA.l option : CMP #1 : BNE .no : LDA.l flag byte : BIT #bit : BNE .no : ORA #bit : STA.l flag byte
    unlock = bytes([0xAF]) + _option() + bytes.fromhex("C9 01 D0 10")
    unlock += bytes([0xAF]) + _long(FLAG_BYTE) + bytes([0x89, FLAG_BIT, 0xD0, 0x08, 0x09, FLAG_BIT, 0x8F])
    unlock += _long(FLAG_BYTE) + bytes.fromhex("38 60 18 60")
    assert unlock in code


def test_default_is_off(ap_rom: bytes) -> None:
    assert ap_rom[AP_OPT_LOCKED_ARROW] == 0


def test_plain_build_keeps_the_vanilla_routine(source: bytes) -> None:
    rom = build(source, Options(1, selected_patch=Patch.VANILLA))
    assert rom[HOOK_SITE:HOOK_SITE + 6] == VANILLA
