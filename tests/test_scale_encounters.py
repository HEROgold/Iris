"""Tests for encounter scaling: the band bytes and the battle-loader hook (scale_battles.asm) they switch.

The runtime behaviour (are the monsters' stats scaled, does a beaten map monster leave?) needs an emulator: see
``tests/emulator/encounter_scaling.lua``. What is testable here is that the band lands where the hook reads it, that
the hook sits on the battle's monster loader, and that the roaming-monster formation store at $83:B9EC stays vanilla
(swapping the formation there broke the map's monsters, Iris-Dev#88).
"""

from collections.abc import Iterator

import pytest
from iris.build import Options, build
from iris.constants import (
    AP_OPT_BOSS_STRENGTH,
    AP_OPT_SCALING_ENABLED,
    AP_OPT_SCALING_LOW,
    AP_OPT_SCALING_RANGE,
    SCALE_BATTLES_CODE_REGION,
    SCALE_ENCOUNTERS_LOW,
    SCALE_ENCOUNTERS_RANGE,
    SCALE_ENCOUNTERS_REGION,
    SCALE_ENCOUNTERS_ROM_SIZE,
)
from iris.enums.patches import Patch
from iris.helpers.addresses import address_to_lorom
from iris.helpers.files import original_file, read_file, session, use
from iris.patches.HEROgold.scale_battles import REWARD_CALL, REWARD_CALLS, STAT_DERIVE_CALL
from iris.patches.HEROgold.scale_encounters import AP_DEFAULT_BAND, write_scale_band
from iris.structures.monster import Monster
from iris.structures.shop import Shop
from iris.tables import select, selected


_LOW, _HIGH = -5, 10
_LOW_BYTE = 0xFB  # -5 in two's complement
_RANGE_BYTE = _HIGH - _LOW + 1
_BASE_ROM_SIZE = 3 * 1024 * 1024  # the unexpanded cart
_FORMATION_STORE = (0x01B9EC, b"\x8f\xa4\xf8\x7f")
"""$83:B9EC, STA.l $7FF8A4: the roaming-monster formation store the old patch hooked. It must stay vanilla."""
_HOOK_JSL = b"\x22" + (address_to_lorom(SCALE_BATTLES_CODE_REGION.start) | 0x800000).to_bytes(3, "little")


def _lda_long(offset: int) -> bytes:
    return bytes([0xAF]) + (address_to_lorom(offset) | 0x800000).to_bytes(3, "little")


def _code(rom: bytes) -> bytes:
    return rom[SCALE_BATTLES_CODE_REGION.start : SCALE_BATTLES_CODE_REGION.stop]


def _hook(rom: bytes) -> bytes:
    address, vanilla = STAT_DERIVE_CALL
    return rom[address : address + len(vanilla)]


def _reward_calls(rom: bytes) -> list[bytes]:
    return [rom[call : call + len(REWARD_CALL)] for call in REWARD_CALLS]


def _rewards_hooked(rom: bytes) -> bool:
    """Both reward reads are JSLs into the scaling code (Iris-Dev#95)."""
    return all(call[0] == _HOOK_JSL[0] and call[3] == _HOOK_JSL[3] and call != REWARD_CALL for call in _reward_calls(rom))


def test_hook_site_holds_the_expected_vanilla_instruction() -> None:
    """The patch replaces the loader's 4-byte JSL $81F4D5 with a JSL to scale_battle, so the site must be what we think."""
    address, vanilla = STAT_DERIVE_CALL
    read_file.seek(address)
    assert read_file.read(len(vanilla)) == vanilla
    for call in REWARD_CALLS:
        read_file.seek(call)
        assert read_file.read(len(REWARD_CALL)) == REWARD_CALL
    address, vanilla = _FORMATION_STORE
    read_file.seek(address)
    assert read_file.read(len(vanilla)) == vanilla


def test_reserved_region_is_blank_in_the_base_rom() -> None:
    """The band's region must be expansion space, not something the cart already uses."""
    assert SCALE_ENCOUNTERS_REGION.start >= _BASE_ROM_SIZE
    assert SCALE_ENCOUNTERS_REGION.stop <= SCALE_ENCOUNTERS_ROM_SIZE
    assert SCALE_ENCOUNTERS_LOW in SCALE_ENCOUNTERS_REGION
    assert SCALE_ENCOUNTERS_RANGE in SCALE_ENCOUNTERS_REGION
    assert len(original_file.read_bytes()) <= _BASE_ROM_SIZE, "base ROM is larger than expected; re-check the reservation"


@pytest.mark.parametrize(("low", "high"), [(3, 2), (-99, 0), (0, 99)])
def test_bad_bands_are_rejected(low: int, high: int) -> None:
    with pytest.raises(ValueError, match="band"):
        write_scale_band(low, high)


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


@pytest.fixture(scope="module")
def ap_rom(source: bytes) -> Iterator[bytes]:
    """Built once for the module; module fixtures run before _restore_session, so this one restores its own."""
    rom, patch = session(), selected()
    verify_pointers, easy_mode = Shop.verify_pointers, Monster.easy_mode
    yield build(source, Options(1, selected_patch=Patch.VANILLA, archipelago=True, unlock_warps=False))
    Shop.verify_pointers, Monster.easy_mode = verify_pointers, easy_mode
    select(patch)
    use(rom)


def test_archipelago_hooks_the_loader_and_reads_the_config_block(ap_rom: bytes) -> None:
    assert _hook(ap_rom) == _HOOK_JSL
    assert _rewards_hooked(ap_rom)
    assert ap_rom[_FORMATION_STORE[0] : _FORMATION_STORE[0] + 4] == _FORMATION_STORE[1]
    code = _code(ap_rom)
    for offset in (AP_OPT_SCALING_ENABLED, AP_OPT_SCALING_LOW, AP_OPT_SCALING_RANGE):
        assert _lda_long(offset) in code, f"the hook doesn't read {offset:#x}"
    for offset in (SCALE_ENCOUNTERS_LOW, SCALE_ENCOUNTERS_RANGE, AP_OPT_BOSS_STRENGTH):
        assert _lda_long(offset) not in code
    # Off by default, with the default band, so the base patch alone plays like vanilla.
    low, high = AP_DEFAULT_BAND
    assert ap_rom[AP_OPT_SCALING_ENABLED] == 0
    assert ap_rom[AP_OPT_SCALING_LOW] == low.to_bytes(1, "little", signed=True)[0]
    assert ap_rom[AP_OPT_SCALING_RANGE] == high - low + 1


def test_plain_builds_keep_the_vanilla_loader(source: bytes) -> None:
    rom = build(source, Options(1, selected_patch=Patch.VANILLA))
    assert _hook(rom) == STAT_DERIVE_CALL[1]
    assert _reward_calls(rom) == [REWARD_CALL] * len(REWARD_CALLS)
    assert rom[_FORMATION_STORE[0] : _FORMATION_STORE[0] + 4] == _FORMATION_STORE[1]


def test_cli_scaling_keeps_its_own_bytes_and_no_switch(source: bytes) -> None:
    rom = build(source, Options(1, selected_patch=Patch.VANILLA, scale_encounters=(_LOW, _HIGH)))
    assert _hook(rom) == _HOOK_JSL
    assert _rewards_hooked(rom)
    assert rom[_FORMATION_STORE[0] : _FORMATION_STORE[0] + 4] == _FORMATION_STORE[1]
    assert rom[SCALE_ENCOUNTERS_LOW] == _LOW_BYTE
    assert rom[SCALE_ENCOUNTERS_RANGE] == _RANGE_BYTE
    code = _code(rom)
    assert _lda_long(SCALE_ENCOUNTERS_LOW) in code
    assert _lda_long(SCALE_ENCOUNTERS_RANGE) in code
    assert _lda_long(AP_OPT_SCALING_ENABLED) not in code
    assert _lda_long(AP_OPT_BOSS_STRENGTH) not in code


def test_bosses_and_encounters_share_one_hook(source: bytes) -> None:
    """Open world with party boss scaling and --scale-encounters: one routine reads the boss mode and the band."""
    options = Options(1, selected_patch=Patch.VANILLA, open_world=True, boss_strength="party", scale_encounters=(_LOW, _HIGH))
    rom = build(source, options)
    assert _hook(rom) == _HOOK_JSL
    code = _code(rom)
    assert _lda_long(AP_OPT_BOSS_STRENGTH) in code
    assert _lda_long(SCALE_ENCOUNTERS_LOW) in code
