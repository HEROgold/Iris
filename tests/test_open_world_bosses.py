"""Open world's boss NPCs (Iris-Dev#43): placement, flags, and the scripts each NPC gets."""

from collections.abc import Iterator

import pytest

from iris.build import Options, build
from iris.constants import AP_OPT_BOSS_STRENGTH
from iris.enums.flags import EventFlag
from iris.enums.patches import Patch
from iris.helpers import files
from iris.helpers.files import open_rom, session, use
from iris.patches.HEROgold.scale_battles import REWARD_CALL, REWARD_CALLS, STAT_DERIVE_CALL
from iris.patches.open_world import apply_open_world
from iris.constants import AP_REMOTE_TEXT_SIZE
from iris.patches.open_world.bosses import (
    BOSSES,
    DAOS,
    PLACEHOLDER_ITEM,
    SPOTS,
    BOSS_SCALING_NONE,
    BOSS_SCALING_PARTY,
    _flags_of,
    boss_monsters,
    fixed_placement,
    place_bosses,
    reward_slot,
    reward_text_slots,
    shuffled_placement,
    talk_script,
)
from iris.patches.open_world.leader import set_leader
from iris.structures.event_script.codec import render_text
from iris.structures.event_script.containers import MapEvent, reset_map_events
from iris.structures.event_script.event_patch import resolve_or_create
from iris.structures.monster import Monster
from iris.structures.zone import move_all_zone_data
from iris.tables import MapEventObject


@pytest.fixture(scope="module")
def source() -> bytes:
    return files.original_file.read_bytes()


@pytest.fixture
def placed(source: bytes) -> Iterator[list]:
    rom = session()
    open_rom(source)
    move_all_zone_data()
    apply_open_world()
    yield place_bosses(fixed_placement())
    use(rom)


def test_fixed_placement_follows_the_story() -> None:
    placement = fixed_placement()
    assert list(placement) == list(SPOTS)
    order = [BOSSES.index(boss) for boss in placement.values()]
    assert order == sorted(order)
    assert set(placement.values()) == set(BOSSES)


def test_shuffled_placement_is_seeded() -> None:
    assert shuffled_placement(1) == shuffled_placement(1)
    assert shuffled_placement(1) != shuffled_placement(2)
    assert set(shuffled_placement(1).values()) == set(BOSSES)  # every boss stands somewhere


def test_every_spot_gets_a_boss_npc(placed: list) -> None:
    assert len(placed) == len(SPOTS) + 1
    assert placed[-1].boss == DAOS
    assert placed[-1].flag == int(EventFlag.DAOS_DEFEATED)
    flags = [npc.flag for npc in placed[:-1]]
    assert len(set(flags)) == len(flags)


def test_boss_npc_scripts(placed: list) -> None:
    reset_map_events()  # parse what was written
    for npc in placed[:-1]:
        letters = npc.signature.replace("-B-", "-C-")  # Iris's B is terrorwave's C
        talk = resolve_or_create(letters).instructions
        assert (0x53, [npc.boss.formation]) in [(ins.opcode, ins.operands) for ins in talk]
        assert sum(ins.opcode == 0x20 for ins in talk) == npc.spot.rewards
        assert (0x1A, [npc.flag]) in [(ins.opcode, ins.operands) for ins in talk]
        load = MapEvent.from_index(npc.spot.map_index).npc_script.instructions
        assert any(ins.opcode == 0x15 and ins.operands[0] == npc.flag for ins in load)  # two spots can share a map
        assert (0x68, [npc.npc_slot, npc.boss.sprite]) in [(ins.opcode, ins.operands) for ins in load]


def _get_item(talk: list, at: int) -> list:
    """The hand-over before the grant at ``at``: (opcode, operands) of the seven instructions before it, the text box's
    operands left out."""
    return [(ins.opcode, ins.operands if ins.opcode != 0x9E else None) for ins in talk[at - 7 : at]]


def test_boss_rewards_hand_the_item_over(placed: list) -> None:
    """Each reward plays a story scene's hand-over: the jingle, Maxim holding up the item, "Gets Miracle." in a text
    slot the world overwrites, then the grant; the map's music comes back at the end (Iris-Dev#96)."""
    reset_map_events()
    for npc in placed[:-1]:
        talk = talk_script(npc).instructions
        grants = [n for n, ins in enumerate(talk) if ins.opcode == 0x20]
        assert len(grants) == npc.spot.rewards
        for at in grants:
            assert talk[at].operands == [PLACEHOLDER_ITEM, 1]
            assert _get_item(talk, at) == [
                (0x4B, [0x33]), (0x8C, [0x00, 0x0A, 0x1A]), (0x86, [0x00, 0x40]), (0x49, [0xC8]),
                (0x9E, None), (0x89, [0x00]), (0x49, [0x00]),
            ]
            text = render_text(talk[at - 3].operands[0]).replace("<PAUSE 80>", "")
            assert text == "<POSITION 06>Gets Miracle.<END MESSAGE>"
        assert [(ins.opcode, ins.operands) for ins in talk[-2:]] == [(0x4B, [npc.spot.map_bgm]), (0x00, [])]


def test_boss_reward_text_slots(placed: list) -> None:
    """Every reward's text box is a slot that fits the longest message the world writes, next to its grant."""
    reset_map_events()
    slot = reward_slot()
    assert len(slot) >= AP_REMOTE_TEXT_SIZE
    for npc in placed[:-1]:
        script = talk_script(npc)
        slots = reward_text_slots(script)
        assert len(slots) == npc.spot.rewards
        for grant, text, size in slots:
            assert size == len(slot)
            assert script.raw[text - script.pointer : text - script.pointer + size + 1] == slot + b""
            assert script.raw[grant - script.pointer] == PLACEHOLDER_ITEM
    assert reward_text_slots(talk_script(placed[-1])) == []  # Daos gives nothing


def test_leader_holds_up_the_boss_rewards(placed: list) -> None:
    """``set_leader`` runs after the bosses, so the leader is the one who holds up their items."""
    set_leader(3)
    reset_map_events()
    for npc in placed[:-1]:
        talk = talk_script(npc).instructions
        assert {ins.operands[0] for ins in talk if ins.opcode in {0x86, 0x8C}} == {3}  # 89 is not a leader operand


def test_boss_flags_are_only_the_bosses(placed: list) -> None:
    """No script but a boss NPC's own reads or writes its flag."""
    reset_map_events()
    flags = {npc.flag for npc in placed[:-1]}
    own = {(npc.spot.map_index, npc.npc_slot) for npc in placed}
    for index in range(MapEventObject.count):
        map_event = MapEvent.from_index(index)
        for event_list in map_event.event_lists:
            for script in event_list.events:
                if (index, script.index) in own or script is map_event.npc_script:
                    continue
                assert not (_flags_of(script.instructions) & flags), (hex(index), script)


def test_depth_scaling(source: bytes) -> None:
    """A boss at a spot deeper than its own story place gets stronger, and the other way round."""
    rom = session()
    try:
        build(source, Options(7, selected_patch=Patch.VANILLA, open_world=True))
        before = {b.name: Monster.level_from_index(boss_monsters(b)[0]) for b in BOSSES}
        build(source, Options(7, selected_patch=Patch.VANILLA, open_world=True, boss_strength="depth"))
        after = {b.name: Monster.level_from_index(boss_monsters(b)[0]) for b in BOSSES}
    finally:
        use(rom)
    placement = shuffled_placement(7)
    late = next(b for s, b in placement.items() if BOSSES.index(b) > SPOTS.index(s) * len(BOSSES) // len(SPOTS) + 3)
    assert after[late.name] < before[late.name]


def test_party_scaling_hooks_the_monster_loader(source: bytes) -> None:
    rom = session()
    try:
        out = build(source, Options(1, selected_patch=Patch.VANILLA, open_world=True, boss_strength="party"))
    finally:
        use(rom)
    address, vanilla = STAT_DERIVE_CALL
    assert out[address] == 0x22  # still a JSL, now to scale_battle
    assert out[address : address + 4] != vanilla
    assert out[AP_OPT_BOSS_STRENGTH] == BOSS_SCALING_PARTY
    # Boss rewards stay vanilla (Iris-Dev#95): only encounter scaling hooks the reward reads.
    assert all(out[call : call + len(REWARD_CALL)] == REWARD_CALL for call in REWARD_CALLS)


def test_archipelago_installs_boss_scaling_switched_off(source: bytes) -> None:
    """An Archipelago open-world build hooks the loader with mode 0; the world's tokens pick the mode per seed."""
    rom = session()
    try:
        out = build(source, Options(1, selected_patch=Patch.VANILLA, open_world=True, archipelago=True))
    finally:
        use(rom)
    address, vanilla = STAT_DERIVE_CALL
    assert out[address : address + 4] != vanilla
    assert out[AP_OPT_BOSS_STRENGTH] == BOSS_SCALING_NONE
