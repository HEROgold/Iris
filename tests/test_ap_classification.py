"""The Archipelago item classification ``tools/export_ap_data`` exports (Iris-Dev#68): "useful" is equipment that is
neither cursed nor sold in a vanilla shop."""

import pytest
from iris.enums.flags import Usability
from iris.lookups.items import Items


bsdiff4 = pytest.importorskip("bsdiff4")

from tools.export_ap_data import _classification, _shop_wares  # noqa: E402


def test_shop_weapon_is_filler() -> None:
    assert Items.SHORT_SWORD.index in _shop_wares()
    assert _classification(Items.SHORT_SWORD.index, Items.SHORT_SWORD) == "filler"


def test_chest_only_weapon_is_useful() -> None:
    assert Items.DUAL_BLADE.index not in _shop_wares()
    assert _classification(Items.DUAL_BLADE.index, Items.DUAL_BLADE) == "useful"


def test_cursed_copy_is_filler() -> None:
    assert Usability.CURSED in Items.CURSED_BOW.usability
    assert Usability.EQUIPABLE in Items.CURSED_BOW.usability
    assert _classification(Items.CURSED_BOW.index, Items.CURSED_BOW) == "filler"


def test_tool_is_progression() -> None:
    assert _classification(Items.HOOK.index, Items.HOOK) == "progression"
