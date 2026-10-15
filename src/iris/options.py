from dataclasses import KW_ONLY
from datetime import datetime

from herogold.argparse import Namespace
from herogold.argparse.argument import Argument

from iris.constants import SUGGESTED_PATCH
from iris.enums.patches import Patch


# TODO: Ideally we have a single source of truth for the options, and Args and Options are just two different views of it.
# We prefer to use Namespace + Argument from herogold.argparse.
class Options(Namespace):
    """What a build does. Field names match :class:`args.Args`, so :meth:`from_args` copies them over."""

    seed = Argument[int](help="The random seed to use for this build.", default_factory=datetime.now)
    _: KW_ONLY
    selected_patch = Argument[Patch](help="The patch to apply to the ROM.", default=SUGGESTED_PATCH)
    debug = Argument[bool](help="Enable debug mode.", default=False)
    no_patch = Argument[bool](help="Don't apply any patch.", default=False)
    debug_party = Argument[bool](default=False)
    easy_mode = Argument[bool](default=False)
    fix_softlocks = Argument[bool](default=False)
    foomy_firebird = Argument[bool](default=False)
    skip_tutorial = Argument[bool](default=False)
    skip_intro = Argument[bool](default=False)
    """Debug runs: a new game starts in Elcid past the intro scenes, with their flags set. Implies ``skip_tutorial``."""
    game_genie_codes: tuple[str, ...] = ()
    scale_encounters: tuple[int, int] | None = None
    start_capsule: int | None = None
    start_capsule_name: str | None = None
    start_items: tuple[tuple[int, int], ...] = ()
    """``(item index, quantity)`` pairs in the inventory at new game."""
    custom_spawn_city = Argument[bool](default=False)
    start_engine = Argument[bool](default=False)
    capsule_feeding_bonus = Argument[bool](default=False)
    clear_initial_spells = Argument[bool](default=False)
    eat_dragon_eggs = Argument[bool](default=False)
    no_boat_encounters = Argument[bool](default=False)
    secondary_tool = Argument[bool](default=False)
    unlock_gift_mode = Argument[bool](default=False)
    capsule_master_select = Argument[bool](default=False)
    capsule_tag = Argument[bool](default=False)
    ancient_cave_items = Argument[bool](default=False)
    no_maxim_boat = Argument[bool](default=False)
    no_maxim_warp = Argument[bool](default=False)
    no_submarine = Argument[bool](default=False)
    spell_target_limit = Argument[bool](default=False)
    zero_capsule_command = Argument[bool](default=False)
    zero_gold_command = Argument[bool](default=False)
    unlock_warps = Argument[bool](default=True, help="Unlock all warps from the start, for open-world play.")
    """Dev fix: every Warp destination is open from the start. Off for Archipelago, whose logic tracks travel."""
    open_world = Argument[bool](default=False)
    """terrorwave's open world: the story at its end, every area open (Iris-Dev#43)."""
    open_world_extras: tuple[str, ...] = ()
    """Optional open-world patches, by name (``patches.open_world.EXTRAS``). Each needs ``open_world``."""
    leader: int | None = None
    boss_placement = Argument[str](default="shuffled")
    boss_strength = Argument[str](default="unchanged")
    """Open world: ``"unchanged"``, ``"depth"`` (each boss as strong as the story's boss for its spot) or ``"party"``."""
    """Open world: which boss stands at which boss-NPC spot, ``"shuffled"`` (per seed) or ``"fixed"`` (story order)."""
    """Open world: the character index (1-6) who leads instead of Maxim."""
    archipelago = Argument[bool](default=False)
    """Add the overworld Archipelago base patch (config block, AP item); see tools/build_ap_basepatch.py."""
