"""Death link, switched by the config block (Iris-Dev#48).

``death_link.asm`` hooks the overworld's game over ($83:841A) to hand the client the monster that wiped the party
(``AP_SRAM_DEATH_TX``), and rx.asm's field main loop calls its ``DeathLinkRX`` to turn a received death
(``AP_SRAM_DEATH_RX``) into a lost battle against Demise. ``AP_OPT_DEATH_LINK`` turns both on (the base patch's
default is off). Every overworld Archipelago base patch, linear and open world.
"""

from pathlib import Path

from iris.constants import (
    AP_OPT_DEATH_LINK,
    AP_SRAM_DEATH_RX,
    AP_SRAM_DEATH_TX,
    DEATH_LINK_CODE_REGION,
    EXPANDED_ROM_SIZE,
)
from iris.helpers.addresses import address_to_lorom
from iris.helpers.files import write_file
from iris.helpers.rom_expansion import ensure_rom_expanded
from iris.patcher import apply_asm_patch


DEATH_LINK_ASM = Path(__file__).parent / "death_link.asm"
DEATH_LINK_FORMATION = 0x82
"""Global formation 130 (``Formations.FORMATION_130``): Demise alone, as lufia2ac uses."""


def death_link_rx() -> str:
    """SNES address of ``DeathLinkRX``, the start of its code region, for rx.asm's ``!death_link_rx``."""
    return f"${address_to_lorom(DEATH_LINK_CODE_REGION.start):06X}"


def apply_death_link() -> None:
    """Hook the game over and assemble ``DeathLinkRX`` / ``DeathLinkTX``."""
    defines = {
        "death_link": f"${address_to_lorom(AP_OPT_DEATH_LINK):06X}",
        "death_tx": f"${AP_SRAM_DEATH_TX:06X}",
        "death_rx": f"${AP_SRAM_DEATH_RX:06X}",
        "death_link_formation": f"${DEATH_LINK_FORMATION:02X}",
    }
    apply_asm_patch(DEATH_LINK_ASM, defines=defines, code_region=DEATH_LINK_CODE_REGION)


def write_death_link(*, enabled: bool = False) -> None:
    """Write the config block's death link byte (the base patch's default is off)."""
    ensure_rom_expanded(EXPANDED_ROM_SIZE)
    write_file.seek(AP_OPT_DEATH_LINK)
    write_file.write(bytes([int(enabled)]))
