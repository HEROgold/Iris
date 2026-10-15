"""Death link (Iris-Dev#48): an Archipelago build hooks the overworld's game over at $83:841A (TX), rx.asm's field main
loop calls DeathLinkRX at the start of DEATH_LINK_CODE_REGION (RX), and the config block's death link byte is off by
default; a plain build keeps the vanilla game over. What the code does at run time is checked in Mesen
(tests/emulator/death_link.lua)."""

from collections.abc import Iterator

import pytest
from iris.build import Options, build
from iris.constants import (
    AP_OPT_DEATH_LINK,
    AP_SRAM_DEATH_RX,
    AP_SRAM_DEATH_TX,
    DEATH_LINK_CODE_REGION,
    NEW_GAME_CODE_REGION,
    RESERVED_REGIONS,
    RX_CODE_REGION,
)
from iris.enums.patches import Patch
from iris.helpers.addresses import address_to_lorom
from iris.helpers.files import original_file, session, use
from iris.patches.archipelago.overworld.death_link import DEATH_LINK_FORMATION
from iris.structures.monster import Monster
from iris.structures.shop import Shop
from iris.tables import select, selected


GAME_OVER_SITE = 0x01841A
"""$83:841A: the game over after a lost battle outside the Ancient Cave."""
LOST_CHECK = bytes.fromhex("AF A2 F8 7F C9 01 D0 1C AD AC 05 C9 F1 F0 04 C9 F0 D0 06 22 9C 8B 84 80 40")
"""$83:8401: LDA $7FF8A2 : CMP #$01 : BNE, the Ancient Cave's maps $F1/$F0 to JSL $848B9C : BRA."""
VANILLA = bytes.fromhex("C2 20 A9 FF 1F")
"""REP #$20 : LDA #$1FFF, replaced by the hook."""
AFTER = bytes.fromhex("1B E2 20 4C EF AC")
"""TCS : SEP #$20 : JMP $ACEF (Game Over), left as it is."""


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


@pytest.fixture(scope="module", params=[False, True], ids=["linear", "open_world"])
def ap_rom(request: pytest.FixtureRequest, source: bytes) -> Iterator[bytes]:
    """Built once per base patch; module fixtures run before _restore_session, so this one restores its own."""
    rom, patch = session(), selected()
    verify_pointers, easy_mode = Shop.verify_pointers, Monster.easy_mode
    yield build(source, Options(1, selected_patch=Patch.VANILLA, archipelago=True, open_world=request.param))
    Shop.verify_pointers, Monster.easy_mode = verify_pointers, easy_mode
    select(patch)
    use(rom)


def _code(rom: bytes) -> bytes:
    return rom[DEATH_LINK_CODE_REGION.start : DEATH_LINK_CODE_REGION.stop]


def test_death_link_formation_is_demise_alone() -> None:
    from iris.lookups.formations import Formations  # noqa: PLC0415 - the lookups decode on import
    from iris.lookups.monsters import Monsters  # noqa: PLC0415

    formation = Formations.FORMATION_130
    assert formation.index == DEATH_LINK_FORMATION
    assert [monster.index for monster in formation.monsters] == [Monsters.DEMISE.index] + [0xFF] * 7


def test_sram_bytes_sit_in_the_unused_rx_area() -> None:
    assert AP_SRAM_DEATH_RX == AP_SRAM_DEATH_TX + 1
    assert 0xF027D2 <= AP_SRAM_DEATH_TX < AP_SRAM_DEATH_RX < 0xF027E0


def test_region_is_reserved() -> None:
    assert DEATH_LINK_CODE_REGION in RESERVED_REGIONS


def test_vanilla_site(source: bytes) -> None:
    assert source[GAME_OVER_SITE - len(LOST_CHECK) : GAME_OVER_SITE] == LOST_CHECK
    assert source[GAME_OVER_SITE : GAME_OVER_SITE + 5] == VANILLA
    assert source[GAME_OVER_SITE + 5 : GAME_OVER_SITE + 11] == AFTER


def test_archipelago_hooks_the_game_over(ap_rom: bytes) -> None:
    assert ap_rom[GAME_OVER_SITE - len(LOST_CHECK) : GAME_OVER_SITE] == LOST_CHECK
    assert ap_rom[GAME_OVER_SITE] == 0x22  # JSL
    target = int.from_bytes(ap_rom[GAME_OVER_SITE + 1 : GAME_OVER_SITE + 4], "little")
    tx = _code(ap_rom).index(bytes([0x08, 0xE2, 0x20, 0xC2, 0x10]))  # DeathLinkTX: PHP : SEP #$20 : REP #$10
    assert target == address_to_lorom(DEATH_LINK_CODE_REGION.start + tx)
    assert ap_rom[GAME_OVER_SITE + 4] == 0xEA  # NOP
    assert ap_rom[GAME_OVER_SITE + 5 : GAME_OVER_SITE + 11] == AFTER


def test_main_loop_calls_death_link_rx(ap_rom: bytes) -> None:
    jsl = bytes([0x22]) + _long(address_to_lorom(DEATH_LINK_CODE_REGION.start))
    assert ap_rom[RX_CODE_REGION.start : RX_CODE_REGION.start + 4] == jsl, "MainLoop starts with JSL DeathLinkRX"


def test_death_link_rx(ap_rom: bytes) -> None:
    code = _code(ap_rom)
    # LDA.l RX : BEQ : LDA #0 : STA.l RX : LDA.l option : CMP #1 : BNE
    head = bytes([0xAF]) + _long(AP_SRAM_DEATH_RX) + bytes.fromhex("F0 3C A9 00 8F") + _long(AP_SRAM_DEATH_RX)
    head += bytes([0xAF]) + _long(address_to_lorom(AP_OPT_DEATH_LINK)) + bytes.fromhex("C9 01 D0 2E A9 04")
    assert code.startswith(head)
    for status in range(0x0BBC, 0x1031, 0xBE):  # every character's status byte, dead
        assert bytes([0x8F]) + _long(0x7E0000 | status) in code
    battle = bytes.fromhex("A9 FE 8F A3 F8 7F A9") + bytes([DEATH_LINK_FORMATION]) + bytes.fromhex("8F A4 F8 7F")
    battle += bytes.fromhex("22 EB 83 83 6B")  # JSL $8383EB : RTL
    assert battle in code


def test_death_link_tx(ap_rom: bytes) -> None:
    code = _code(ap_rom)
    tx = code[code.index(bytes([0x08, 0xE2, 0x20, 0xC2, 0x10])) :]
    assert tx[5:9] == bytes([0xAF]) + _long(address_to_lorom(AP_OPT_DEATH_LINK))
    assert bytes.fromhex("C9 82") in tx, "skips death link's own formation"
    for table in (0x97BE93, 0x7FF756, 0x97C53D):  # global, the map's and boss formations
        assert bytes([0xBF]) + _long(table) in tx
    assert bytes.fromhex("1A 8F") + _long(AP_SRAM_DEATH_TX) in tx, "INC : STA.l TX"
    assert bytes.fromhex("28 C2 20 A9 FF 1F 6B") in tx, "PLP, then the overwritten REP #$20 : LDA #$1FFF, RTL"


def test_the_rest_of_the_region_is_free(ap_rom: bytes) -> None:
    code = _code(ap_rom)
    end = code.rindex(bytes.fromhex("A9 FF 1F 6B")) + 4
    assert end < len(code) // 2
    assert not any(code[end:])


def test_new_game_clears_both_bytes(ap_rom: bytes) -> None:
    clear = bytes([0x8F]) + _long(AP_SRAM_DEATH_TX)  # 16-bit STA.l: TX and RX
    assert clear in ap_rom[NEW_GAME_CODE_REGION.start : NEW_GAME_CODE_REGION.stop]


def test_default_is_off(ap_rom: bytes) -> None:
    assert ap_rom[AP_OPT_DEATH_LINK] == 0


def test_plain_build_keeps_the_vanilla_game_over(source: bytes) -> None:
    rom = build(source, Options(1, selected_patch=Patch.VANILLA))
    assert rom[GAME_OVER_SITE : GAME_OVER_SITE + 5] == VANILLA
