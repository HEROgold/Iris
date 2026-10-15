"""Cutscene commands on a party member who isn't in the party are skipped (Iris-Dev#47).

Seven actor opcodes (30, 31, 34, 6C, 86, 89, A3) ignore a failed actor lookup and act on the previous command's object,
so a scene that moves or animates an absent character moves someone else, and at Cave Bridge B4 (43-A-01) without Tia it
soft-locks. ``cutscene_guard.asm`` skips such a command when its actor is a party character (00-06) with no object;
NPC actors keep vanilla behaviour. Every overworld Archipelago base patch, linear and open world, with no option.
"""

from pathlib import Path

from iris.constants import CUTSCENE_GUARD_CODE_REGION
from iris.patcher import apply_asm_patch


CUTSCENE_GUARD_ASM = Path(__file__).parent / "cutscene_guard.asm"


def apply_cutscene_guard() -> None:
    """Hook the seven handlers' actor lookups."""
    apply_asm_patch(CUTSCENE_GUARD_ASM, code_region=CUTSCENE_GUARD_CODE_REGION)
