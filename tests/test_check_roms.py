# ruff: noqa: INP001, CPY001, S101 - a pytest module
"""The emulator check registry in ``tools/check_roms.py`` (Iris-Dev#27): no ROM, no Mesen."""

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest


sys.path[:0] = [str(Path(__file__).resolve().parents[1])]

from tools.check_roms import CHECKS, EMULATOR, RESULTS_HEADER, Result, format_row, main, record, select  # noqa: E402


def test_every_build_script_is_registered() -> None:
    scripts = {path.name.removeprefix("build_").removesuffix("_rom.py") for path in EMULATOR.glob("build_*_rom.py")}
    assert scripts == {check.name for check in CHECKS}


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.name)
def test_registered_files_exist(check) -> None:  # noqa: ANN001 - a Check
    assert check.build_script.is_file()
    assert check.lua.is_file()
    assert check.doc.strip()
    assert check.variants


def test_variant_names_are_unique() -> None:
    variants = [variant for check in CHECKS for variant in check.variants]
    assert len(variants) == len(set(variants))
    assert not set(variants) & {check.name for check in CHECKS} - {"ship_warp"}


def test_select() -> None:
    assert len(select([])) == sum(len(check.variants) for check in CHECKS)
    assert [variant for _, variant in select(["locked_arrow"])] == ["locked_arrow_0", "locked_arrow_1"]
    assert [variant for _, variant in select(["locked_arrow_1"])] == ["locked_arrow_1"]
    with pytest.raises(SystemExit):
        select(["no_such_check"])


def test_format_row() -> None:
    when = datetime(2026, 10, 15, 9, 5, tzinfo=UTC)
    assert format_row(when, "abc1234+dirty", Result("locked_arrow", "locked_arrow_1", "PASS", 0, 12.5)) == (
        "| 2026-10-15 09:05 | abc1234+dirty | locked_arrow | locked_arrow_1 | PASS | 0 |\n"
    )
    assert format_row(when, "abc1234", Result("ship_warp", "ship_warp", "TIMEOUT", None, 300.0)) == (
        "| 2026-10-15 09:05 | abc1234 | ship_warp | ship_warp | TIMEOUT | - |\n"
    )


def test_record_appends(tmp_path: Path) -> None:
    path = tmp_path / "RESULTS.md"
    when = datetime(2026, 10, 15, 9, 5, tzinfo=UTC)
    record([Result("a", "a_0", "PASS", 0, 1.0)], "abc1234", when, path)
    record([Result("a", "a_1", "FAIL", 1, 1.0)], "abc1234", when, path)
    text = path.read_text(encoding="utf-8")
    assert text.startswith(RESULTS_HEADER)
    assert text.count("\n| 2026") == 2  # noqa: PLR2004 - two rows


def test_list(capfd: pytest.CaptureFixture[str]) -> None:
    assert main(["--list"]) == 0
    out = capfd.readouterr().out
    for check in CHECKS:
        assert f"{check.name}: " in out
        for variant in check.variants:
            assert variant in out
