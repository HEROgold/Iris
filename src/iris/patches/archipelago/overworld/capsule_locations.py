"""Capsule finds as Archipelago locations in the linear game, chosen per seed by the config block (Iris-Dev#47).

With ``AP_OPT_CAPSULE_LOCATIONS`` at 1, ``capsule_locations.asm`` turns event opcode 81 (a capsule monster joins) into a
no-op, so the seven capsule scenes give nothing. Each scene still sets its story flag (8, 9, 12-16), which hides the spot
and is what the client reports as the location. The capsules come from the server as items ``$0210 + species``, and
``rx_specials.asm``'s ReceiveCapsule then leaves the story flag alone, so receiving a capsule doesn't check its spot.
The hook is in the linear base patch only; open world keeps the byte at 0.
"""

from pathlib import Path

from iris.constants import AP_OPT_CAPSULE_LOCATIONS, CAPSULE_LOCATIONS_CODE_REGION, EXPANDED_ROM_SIZE
from iris.helpers.addresses import address_to_lorom
from iris.helpers.files import write_file
from iris.helpers.rom_expansion import ensure_rom_expanded
from iris.patcher import apply_asm_patch


CAPSULE_LOCATIONS_ASM = Path(__file__).parent / "capsule_locations.asm"


def capsule_locations_define() -> dict[str, str]:
    """The asar define capsule_locations.asm and RX share: the option byte's SNES address."""
    return {"capsule_locations": f"${address_to_lorom(AP_OPT_CAPSULE_LOCATIONS):06X}"}


def apply_capsule_locations() -> None:
    """Hook event opcode 81 so it reads the option byte."""
    apply_asm_patch(CAPSULE_LOCATIONS_ASM, defines=capsule_locations_define(), code_region=CAPSULE_LOCATIONS_CODE_REGION)


def write_capsule_locations(*, enabled: bool = False) -> None:
    """Write the config block's capsule-locations byte (the base patch's default is off)."""
    ensure_rom_expanded(EXPANDED_ROM_SIZE)
    write_file.seek(AP_OPT_CAPSULE_LOCATIONS)
    write_file.write(bytes([int(enabled)]))
