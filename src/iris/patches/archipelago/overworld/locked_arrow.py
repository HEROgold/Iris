"""The locked Arrow, chosen per seed by the config block (Iris-Dev#70).

Maxim always holds the Arrow, but with ``AP_OPT_LOCKED_ARROW`` at 1 ``locked_arrow.asm`` keeps Y from firing it until
event flag 239 (``EventFlag.RECEIVED_ARROW``) is set. RX sets the flag when the Arrow, or the first Progressive Arrow,
is received (``rx.asm``, ``key_items.asm``, which take ``arrow_defines()`` too). Every overworld Archipelago base patch,
linear and open world.
"""

from pathlib import Path

from iris.constants import AP_OPT_LOCKED_ARROW, EXPANDED_ROM_SIZE, LOCKED_ARROW_CODE_REGION
from iris.enums.flags import EventFlag
from iris.helpers.addresses import address_to_lorom
from iris.helpers.files import write_file
from iris.helpers.rom_expansion import ensure_rom_expanded
from iris.patcher import apply_asm_patch


LOCKED_ARROW_ASM = Path(__file__).parent / "locked_arrow.asm"
EVENT_FLAGS = 0x7E077E
"""Event flag n is bit n & 7 of $7E:077E + (n >> 3)."""


def arrow_defines() -> dict[str, str]:
    """The asar defines locked_arrow.asm and RX share: the option byte, flag 239 and the Arrow's item id."""
    from iris.lookups.items import Items  # noqa: PLC0415 - the lookups decode items on import, which needs a ROM session

    flag = EventFlag.RECEIVED_ARROW
    return {
        "locked_arrow": f"${address_to_lorom(AP_OPT_LOCKED_ARROW):06X}",
        "received_arrow_byte": f"${EVENT_FLAGS + (flag >> 3):06X}",
        "received_arrow_bit": f"${1 << (flag & 7):02X}",
        "arrow_item": f"${Items.ARROW.index:04X}",
    }


def apply_locked_arrow() -> None:
    """Hook the tool-fire routine so it reads the option byte and flag 239."""
    apply_asm_patch(LOCKED_ARROW_ASM, defines=arrow_defines(), code_region=LOCKED_ARROW_CODE_REGION)


def write_locked_arrow(*, locked: bool = False) -> None:
    """Write the config block's locked-Arrow byte (the base patch's default is off)."""
    ensure_rom_expanded(EXPANDED_ROM_SIZE)
    write_file.seek(AP_OPT_LOCKED_ARROW)
    write_file.write(bytes([int(locked)]))
