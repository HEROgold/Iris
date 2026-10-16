# ruff: noqa: INP001, S603, S607, T201 - a CLI script in tools/ that runs git, cmd and the build scripts
"""Build the named emulator check ROMs, run them headless in Mesen 2 and record the results (Iris-Dev#27).

Every check is a pair in ``tests/emulator/``: ``build_<name>_rom.py`` builds a debug check ROM from the vanilla ROM,
and ``<name>.lua`` drives it in Mesen's test runner, prints PASS/FAIL lines and stops with ``emu.stop(0)`` when every
check passed (non-zero on a failure, a timeout or an error). A check has variants: the extra arguments its build
script takes after ``<vanilla rom> <out.sfc>``. Run from ``iris/``::

    python tools/check_roms.py --file <vanilla rom> [--mesen <Mesen.exe>] [names...]   # build, run, record
    python tools/check_roms.py --file <vanilla rom> --build-only [names...]           # ROMs to hand out
    python tools/check_roms.py --list

``names`` are check names (every variant) or variant names; all checks by default. ROMs go to ``--out`` (default
``%TEMP%/iris-checks/<commit>``), each one's Mesen output next to it as ``<variant>.txt``. Every built ROM must hold
``CD FB 09`` at 0xFB55 (``ALWAYS_DROP_33`` is out). Mesen comes from ``--mesen`` or the ``MESEN`` env var. Each run
appends a row per variant to ``tests/emulator/RESULTS.md`` (``--no-record`` skips that), and the tool exits 1 when any
variant didn't pass.

Adding a check:

1. Write ``tests/emulator/build_<name>_rom.py`` (CLI ``<vanilla rom> <out.sfc> [variant args...]``, a debug build with
   ``--debug --vanilla --debug-party``, exit non-zero on a failed assert) and ``tests/emulator/<name>.lua`` (prints
   ``ALL PASS`` and ``emu.stop(0)`` on success, ``emu.stop(n)`` with n > 0 otherwise).
2. Add a ``Check`` to ``CHECKS`` below: its name, a docstring saying what it confirms and its issue, and its variants
   (variant name -> extra build args). ``tests/test_check_roms.py`` fails until every build script has an entry.
3. Run ``python tools/check_roms.py --file <vanilla rom> <name>`` and commit the rows it adds to RESULTS.md.
"""

import argparse
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EMULATOR = ROOT / "tests" / "emulator"
RESULTS = EMULATOR / "RESULTS.md"
DEBUG_CHECK = 0xFB55
DEBUG_BYTES = bytes.fromhex("CDFB09")
DEFAULT_TIMEOUT = 300
MESEN_SAVES = Path.home() / "Documents" / "Mesen2" / "Saves"
"""Mesen keeps a ROM's battery save here as ``<rom stem>.srm``. A save left by an earlier run puts Continue on the title
screen, and the Lua scripts' A press then loads it instead of starting a new game, so each run starts without one."""
RESULTS_HEADER = (
    "# Emulator check results\n"
    "\n"
    "Appended by `tools/check_roms.py` (Iris-Dev#27), one row per variant per run.\n"
    "\n"
    "| date (UTC) | commit | check | variant | result | exit code |\n"
    "|---|---|---|---|---|---|\n"
)


@dataclass(frozen=True)
class Check:
    """A named check: ``build_<name>_rom.py`` + ``<name>.lua`` in tests/emulator, with its variants."""

    name: str
    doc: str
    variants: dict[str, tuple[str, ...]]

    @property
    def build_script(self) -> Path:
        return EMULATOR / f"build_{self.name}_rom.py"

    @property
    def lua(self) -> Path:
        return EMULATOR / f"{self.name}.lua"


CHECKS: tuple[Check, ...] = (
    Check(
        "blue_chests",
        """Iris-Dev#21: Ancient Cave blue chests count toward the config block's COUNT in an SRAM counter that
        survives save/load; past the count, and with the option off, a blue chest gives its item.""",
        {"blue_chests_2": ("2",), "blue_chests_0": ("0",)},
    ),
    Check(
        "capsules",
        """Iris-Dev#47: with capsule locations on, the Armor Dog scene sets story flag 16 (the location) but its 81
        opens no naming menu and gives no capsule, and a received $0211 makes Shaggy owned without setting flag 9;
        off, the scene gives Armor Dog and a received Shaggy sets flag 9.""",
        {"capsules_on": ("on",), "capsules_off": ("off",)},
    ),
    Check(
        "cutscene_guard",
        """Iris-Dev#47: a cutscene command on a party member who isn't in the party is skipped. Cave Bridge B4
        (43-A-01) without Tia exits to map 44 and gives control back instead of hanging; Tanbel's inn (1D-A-01)
        without Guy and Tia completes without moving Artea to their marks; 43-A-01 with the full cast completes.""",
        {
            "bridge_no_tia": ("bridge_no_tia",),
            "tanbel_no_guy": ("tanbel_no_guy",),
            "bridge_full": ("bridge_full",),
        },
    ),
    Check(
        "death_link",
        """Iris-Dev#48: with death link on, a lost battle (a map monster, a boss) leaves its first monster + 1 in the
        SRAM TX byte, and a received death (SRAM RX byte) kills the party in a Demise-only battle that ends in Game
        Over without being sent back, in a town or a dungeon; on the world map it waits for the next town. Off, TX
        stays 0 and RX is only cleared.""",
        {
            "death_link_on": ("on",),
            "death_link_off": ("off",),
            "death_link_on_dungeon": ("on", "dungeon"),
            "death_link_on_world": ("on", "world"),
        },
    ),
    Check(
        "encounter_scaling",
        """Iris-Dev#25, #88, #95: with the AP base patch's encounter scaling on, a roaming monster's and a world-map
        battle's monsters are scaled to the party's average level + [LOW, HIGH], their EXP and gold by the same
        factor (unchanged when off, and a scripted battle never); the map's formation is kept, and a beaten map
        monster's entry is emptied so it leaves.""",
        {"encounter_scaling_off": ("off",), "encounter_scaling_on": ("on", "-3", "3")},
    ),
    Check(
        "locked_arrow",
        """Iris-Dev#70: the locked Arrow can't fire until flag 239 is set by a received Arrow or Progressive Arrow;
        with the option off the Arrow works and arrives as an item.""",
        {"locked_arrow_0": ("0",), "locked_arrow_1": ("1",)},
    ),
    Check(
        "scenario_items",
        """Iris-Dev#26: the scenario-item mode byte; mode 0 removes scenario items as vanilla, mode 1 keeps them;
        normal items are removed either way.""",
        {"scenario_items_0": ("0",), "scenario_items_1": ("1",)},
    ),
    Check(
        "ship_dock",
        """Iris-Dev#67: a Ship received before the Treadool scene appears at the dock nearest the player (Elcid or
        Treadool, linear or open world).""",
        {
            "ship_dock_elcid": ("elcid",),
            "ship_dock_treadool": ("treadool",),
            "ship_dock_elcid_open": ("elcid", "open"),
            "ship_dock_treadool_open": ("treadool", "open"),
        },
    ),
    Check(
        "ship_warp",
        """Iris-Dev#51: a ship from an item follows Warp to the destination's dock, and the story ship keeps its
        vanilla Warp behaviour.""",
        {"ship_warp": ()},
    ),
    Check(
        "start_vehicles",
        """Iris-Dev#16, #24: a new game started with the Mermaid jade and/or the Engine (standalone or through the
        AP config block) has the right ship type at Elcid's dock.""",
        {f"start_vehicles_{kind}": (kind,) for kind in ("jade", "engine", "both", "ap", "ap-jade", "ap-engine")},
    ),
)


@dataclass(frozen=True)
class Result:
    check: str
    variant: str
    result: str  # PASS, FAIL, TIMEOUT, ERROR
    code: int | None
    seconds: float
    output: Path | None = None
    note: str = ""


def select(names: list[str]) -> list[tuple[Check, str]]:
    """The (check, variant) pairs ``names`` pick: check names take every variant; no names take everything."""
    pairs = [(check, variant) for check in CHECKS for variant in check.variants]
    if not names:
        return pairs
    known = {check.name for check in CHECKS} | {variant for _, variant in pairs}
    if unknown := [name for name in names if name not in known]:
        msg = f"unknown check or variant: {', '.join(unknown)}"
        raise SystemExit(msg)
    return [(check, variant) for check, variant in pairs if check.name in names or variant in names]


def commit() -> str:
    """The short hash of HEAD, with ``+dirty`` when tracked files have uncommitted changes."""
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True)
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return head.stdout.strip() + ("+dirty" if status.stdout.strip() else "")


def format_row(when: datetime, commit_id: str, result: Result) -> str:
    """One RESULTS.md table row."""
    code = "-" if result.code is None else str(result.code)
    stamp = when.astimezone(UTC).strftime("%Y-%m-%d %H:%M")
    return f"| {stamp} | {commit_id} | {result.check} | {result.variant} | {result.result} | {code} |\n"


def record(results: list[Result], commit_id: str, when: datetime, path: Path = RESULTS) -> None:
    """Append a row per result to ``path``, writing the header first if it's new."""
    text = path.read_text(encoding="utf-8") if path.exists() else RESULTS_HEADER
    path.write_text(text + "".join(format_row(when, commit_id, result) for result in results), encoding="utf-8")


def build_rom(check: Check, variant: str, vanilla: Path, out: Path) -> str | None:
    """Build one variant's ROM to ``out``; the reason it failed, or None."""
    args = [sys.executable, str(check.build_script), str(vanilla), str(out), *check.variants[variant]]
    done = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, check=False)
    log = out.with_suffix(".build.txt")
    log.write_text(done.stdout + done.stderr, encoding="utf-8")
    if done.returncode != 0:
        return f"build exited {done.returncode}, see {log}"
    if out.read_bytes()[DEBUG_CHECK : DEBUG_CHECK + 3] != DEBUG_BYTES:
        return f"no CD FB 09 at {DEBUG_CHECK:#X}: not a debug check ROM"
    return None


def run_mesen(mesen: Path, rom: Path, lua: Path, output: Path, timeout: int) -> int | None:
    """Run ``lua`` on ``rom`` in Mesen's test runner, output to ``output``; the exit code, or None on a timeout."""
    (MESEN_SAVES / f"{rom.stem}.srm").unlink(missing_ok=True)
    command = f'"{mesen}" --testRunner "{rom}" "{lua}" > "{output}" 2>&1'
    # cmd's redirect is the only way to get Mesen's stdout; a string, as a list would escape the quotes for cmd
    process = subprocess.Popen(f'cmd /s /c "{command}"')
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, check=False)
        process.wait()
        return None


def run_variant(  # noqa: PLR0913 - one variant's whole configuration
    check: Check,
    variant: str,
    vanilla: Path,
    out_dir: Path,
    *,
    mesen: Path | None,
    timeout: int,
) -> Result:
    """Build one variant and, with ``mesen``, run it."""
    start = time.monotonic()
    rom = out_dir / f"{variant}.sfc"
    if error := build_rom(check, variant, vanilla, rom):
        return Result(check.name, variant, "ERROR", None, time.monotonic() - start, note=error)
    if mesen is None:
        return Result(check.name, variant, "BUILT", None, time.monotonic() - start)
    output = rom.with_suffix(".txt")
    code = run_mesen(mesen, rom, check.lua, output, timeout)
    seconds = time.monotonic() - start
    if code is None:
        return Result(check.name, variant, "TIMEOUT", None, seconds, output)
    return Result(check.name, variant, "PASS" if code == 0 else "FAIL", code, seconds, output)


def describe(result: Result) -> str:
    """The console line for one result."""
    code = "-" if result.code is None else str(result.code)
    line = f"{result.result:<7} {result.variant:<28} exit {code:>3}  {result.seconds:6.1f}s"
    if result.note:
        line += f"  {result.note}"
    elif result.result not in {"PASS", "BUILT"} and result.output is not None:
        line += f"  output: {result.output}"
    return line


def list_checks() -> str:
    """The ``--list`` text: each check, its doc and its variants with their build args."""
    lines = []
    for check in CHECKS:
        lines.append(f"{check.name}: {' '.join(check.doc.split())}")
        lines.extend(f"    {variant:<28} {' '.join(args)}" for variant, args in check.variants.items())
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", help="checks or variants to run (default: all)")
    parser.add_argument("--file", type=Path, help="the vanilla headerless ROM")
    parser.add_argument("--mesen", type=Path, default=os.environ.get("MESEN"), help="Mesen.exe (default: $MESEN)")
    parser.add_argument("--out", type=Path, help="output dir (default: %%TEMP%%/iris-checks/<commit>)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="seconds per Mesen run")
    parser.add_argument("--build-only", action="store_true", help="build the ROMs without running them")
    parser.add_argument("--no-record", action="store_true", help="don't append to tests/emulator/RESULTS.md")
    parser.add_argument("--list", action="store_true", help="list the checks and their variants")
    args = parser.parse_args(argv)

    if args.list:
        print(list_checks())
        return 0
    if args.file is None:
        parser.error("--file is required")
    if not args.build_only and args.mesen is None:
        parser.error("Mesen not found: pass --mesen or set MESEN")
    selected = select(args.names)
    commit_id = commit()
    out_dir = args.out or Path(tempfile.gettempdir()) / "iris-checks" / commit_id
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"{len(selected)} variant(s) at {commit_id} -> {out_dir}")

    when = datetime.now(UTC)
    results = []
    for check, variant in selected:
        mesen = None if args.build_only else args.mesen.resolve()
        result = run_variant(check, variant, args.file.resolve(), out_dir, mesen=mesen, timeout=args.timeout)
        print(describe(result), flush=True)
        results.append(result)

    if not args.build_only and not args.no_record:
        record(results, commit_id, when)
    failed = [result for result in results if result.result not in {"PASS", "BUILT"}]
    print(f"{len(results) - len(failed)}/{len(results)} {'built' if args.build_only else 'passed'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
