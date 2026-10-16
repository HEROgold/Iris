"""Scale a battle's monsters to a target level as the battle loads them: random encounters and scripted (boss) battles.

One hook (``scale_battles.asm``, over the ``JSL $81F4D5`` at the end of the battle's monster loader) serves both, so
a build installs it once with every feature it wants:

- encounters (``--scale-encounters``, the Archipelago base patch): roaming map monsters and world-map/sea random
  encounters scale to the party's average level plus a roll in a band. The formation stays the map's own: swapping it
  broke the map's monster bookkeeping (Iris-Dev#88). Their EXP and gold follow the stats with the same factor
  (Iris-Dev#95).
- bosses (open world): scripted battles scale by the mode in ``constants.AP_OPT_BOSS_STRENGTH``.
"""

from enum import Enum, auto
from pathlib import Path

from iris.constants import (
    AP_OPT_BOSS_LEVELS,
    AP_OPT_BOSS_LEVELS_SIZE,
    AP_OPT_BOSS_STRENGTH,
    AP_OPT_SCALING_ENABLED,
    AP_OPT_SCALING_LOW,
    AP_OPT_SCALING_RANGE,
    EXPANDED_ROM_SIZE,
    SCALE_BATTLES_CODE_REGION,
    SCALE_ENCOUNTERS_LOW,
    SCALE_ENCOUNTERS_RANGE,
)
from iris.helpers.addresses import address_to_lorom
from iris.helpers.files import read_file, write_file
from iris.helpers.rom_expansion import ensure_rom_expanded
from iris.logger import iris
from iris.patcher import apply_asm_patch


SCALE_BATTLES_ASM = Path(__file__).parent / "scale_battles.asm"
STAT_DERIVE_CALL = (0x00FCDA, bytes.fromhex("22D5F481"))
"""$81:FCDA, ``JSL $81F4D5`` at the end of the battle's monster loader: the hook scale_battles.asm replaces."""
REWARD_CALLS = (0x00C6EB, 0x02D6C3)
"""$81:C6EB and $85:D6C3, the ``JSL $81FBDB`` that reads a dying monster's EXP and gold: scaled encounters hook both."""
REWARD_CALL = bytes.fromhex("22DBFB81")
MONSTER_BANK_OPERAND = 0x00FC1A
"""$81:FC1A, the operand of the loader's ``LDA #$96`` (then PHA : PLB): the bank of the monster records."""


class EncounterBand(Enum):
    """Where the encounter hook reads its band."""

    ARCHIPELAGO = auto()
    """The config block (AP_OPT_SCALING_*), with its on/off byte: the world's tokens switch it per seed."""
    FIXED = auto()
    """SCALE_ENCOUNTERS_LOW/RANGE, always on: the ``--scale-encounters`` option."""


def _snes(offset: int) -> str:
    return f"${address_to_lorom(offset) | 0x800000:06X}"


def install_battle_scaling(*, boss_mode: int | None = None, encounters: EncounterBand | None = None) -> None:
    """Hook the battle's monster loader with scale_battles.asm.

    ``boss_mode`` ``None`` leaves scripted battles alone; otherwise they scale by the mode byte, which is written when
    the mode isn't 0 (an Archipelago base patch installs mode 0 and the world's tokens choose). ``encounters`` ``None``
    leaves random battles alone.
    """
    if boss_mode is None and encounters is None:
        return
    address, vanilla = STAT_DERIVE_CALL
    hooks = [(address, vanilla), *((call, REWARD_CALL) for call in REWARD_CALLS if encounters is not None)]
    for address, vanilla in hooks:
        read_file.seek(address)
        if read_file.read(len(vanilla)) != vanilla:
            msg = f"The battle code at {address:#x} isn't vanilla; scale_battles.asm can't hook it."
            raise ValueError(msg)
    read_file.seek(MONSTER_BANK_OPERAND)
    defines = {"monster_bank": f"${read_file.read(1)[0]:02X}"}
    if boss_mode is not None:
        defines |= {
            "boss_strength": _snes(AP_OPT_BOSS_STRENGTH),
            "boss_levels": _snes(AP_OPT_BOSS_LEVELS),
            "boss_level_count": str(AP_OPT_BOSS_LEVELS_SIZE),
        }
    if encounters is EncounterBand.ARCHIPELAGO:
        defines |= {
            "encounter_enabled": _snes(AP_OPT_SCALING_ENABLED),
            "encounter_low": _snes(AP_OPT_SCALING_LOW),
            "encounter_range": _snes(AP_OPT_SCALING_RANGE),
        }
    elif encounters is EncounterBand.FIXED:
        defines |= {"encounter_low": _snes(SCALE_ENCOUNTERS_LOW), "encounter_range": _snes(SCALE_ENCOUNTERS_RANGE)}
    apply_asm_patch(SCALE_BATTLES_ASM, defines=defines, code_region=SCALE_BATTLES_CODE_REGION)
    if boss_mode:
        ensure_rom_expanded(EXPANDED_ROM_SIZE)
        write_file.seek(AP_OPT_BOSS_STRENGTH)
        write_file.write(bytes([boss_mode]))
    iris.info(f"Battle scaling: boss mode {boss_mode} (0 none, 1 party level, 2 per formation), encounters {encounters}.")
