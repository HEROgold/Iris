"""Level-scale every normal enemy encounter to the party's current strength.

Each monster of a random battle (a roaming map monster, a world-map or sea encounter) has its stats scaled from its
own level to a target level: the party's live average level plus a random offset in a configurable ``[low, high]``
band, clamped to 1..99. The formation stays the one the game picked. The hook is ``scale_battles.asm``
(:func:`~iris.patches.HEROgold.scale_battles.install_battle_scaling`), shared with open world's boss scaling; this
module writes the band it reads.

Boss and event battles, the Archipelago death-link battle and the Ancient Cave (which scales itself) are untouched.
"""

from iris.constants import (
    AP_OPT_SCALING_ENABLED,
    AP_OPT_SCALING_LOW,
    AP_OPT_SCALING_RANGE,
    EXPANDED_ROM_SIZE,
    SCALE_ENCOUNTERS_LOW,
    SCALE_ENCOUNTERS_MAX_BAND,
    SCALE_ENCOUNTERS_MAX_OFFSET,
    SCALE_ENCOUNTERS_RANGE,
    SCALE_ENCOUNTERS_REGION,
    SCALE_ENCOUNTERS_ROM_SIZE,
)
from iris.helpers.files import write_file
from iris.helpers.rom_expansion import assert_region_blank, ensure_rom_expanded
from iris.logger import iris


AP_DEFAULT_BAND = (-2, 2)
"""The band the Archipelago base patch carries until the world's tokens set one (the apworld's defaults)."""


def _check_band(low: int, high: int) -> None:
    limit = SCALE_ENCOUNTERS_MAX_OFFSET
    if not (-limit <= low <= high <= limit):
        msg = f"Encounter scaling band must satisfy {-limit} <= low <= high <= {limit}, got {low}..{high}."
        raise ValueError(msg)
    if high - low + 1 > SCALE_ENCOUNTERS_MAX_BAND:
        msg = (
            f"Encounter scaling band spans {high - low + 1} levels, "
            f"more than the {SCALE_ENCOUNTERS_MAX_BAND} the ROM can store."
        )
        raise ValueError(msg)


def write_scale_band(low: int, high: int) -> None:
    """The ``--scale-encounters`` band: the low offset (two's complement) and the band's size, at $E2:8063/8064.

    The hook reading them is installed by ``install_battle_scaling(encounters=EncounterBand.FIXED)``.
    """
    _check_band(low, high)
    iris.info(f"Scaling normal encounters to party level, offset by [{low}, {high}].")
    ensure_rom_expanded(SCALE_ENCOUNTERS_ROM_SIZE)
    assert_region_blank(SCALE_ENCOUNTERS_REGION, owner="scale_encounters")
    write_file.seek(SCALE_ENCOUNTERS_LOW)
    write_file.write(low.to_bytes(1, "little", signed=True))
    write_file.seek(SCALE_ENCOUNTERS_RANGE)
    write_file.write((high - low + 1).to_bytes(1, "little"))


def write_ap_scaling_defaults(low: int, high: int, *, enabled: bool = False) -> None:
    """Write the config block's scaling bytes: on/off, the band's low end (two's complement) and its size."""
    _check_band(low, high)
    ensure_rom_expanded(EXPANDED_ROM_SIZE)
    write_file.seek(AP_OPT_SCALING_ENABLED)
    write_file.write(bytes([int(enabled)]))
    write_file.seek(AP_OPT_SCALING_LOW)
    write_file.write(low.to_bytes(1, "little", signed=True))
    write_file.seek(AP_OPT_SCALING_RANGE)
    write_file.write((high - low + 1).to_bytes(1, "little"))
