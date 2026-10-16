"""Zip the lufia2ow world (the submodule next to this repo in Iris-Dev) into lufia2ow.apworld, for Archipelago's custom_worlds folder.

Run tools/build_ap_basepatch.py and tools/export_ap_data.py first (or with --check) so the vendored base patch and data
are current. Usage::

    python tools/build_apworld.py [--out DIR] [--install ARCHIPELAGO_DIR]
"""

import argparse
import json
import shutil
import zipfile
from pathlib import Path


WORLD = Path(__file__).resolve().parents[2] / "lufia2ow"
SKIP = {"__pycache__", ".git", "test", ".github", ".claude"}
"""Left out, like lufia2ow's .apignore does for Archipelago's own "Build APWorlds" (and its git directory)."""
MANIFEST = "archipelago.json"
CONTAINER_VERSION = 7
"""The apworld container format (Archipelago's ``worlds.Files.container_version``); 0.6.x warns without it."""


def build(out_dir: Path) -> Path:
    """Zip the world, its manifest completed with the container fields Archipelago's own apworld builder adds."""
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{WORLD.name}.apworld"
    manifest = json.loads((WORLD / MANIFEST).read_text(encoding="utf-8"))
    manifest |= {"version": CONTAINER_VERSION, "compatible_version": CONTAINER_VERSION}
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(WORLD.rglob("*")):
            if path.is_file() and not SKIP & set(path.relative_to(WORLD).parts) and path.name != MANIFEST:
                archive.write(path, Path(WORLD.name) / path.relative_to(WORLD))
        archive.writestr(f"{WORLD.name}/{MANIFEST}", json.dumps(manifest, indent=4))
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "dist", help="Where to write the .apworld.")
    parser.add_argument("--install", type=Path, help="An Archipelago install; the .apworld is copied to its custom_worlds.")
    args = parser.parse_args()
    target = build(args.out)
    print(f"Wrote {target}.")  # noqa: T201
    if args.install:
        installed = shutil.copy2(target, args.install / "custom_worlds" / target.name)
        print(f"Installed {installed}.")  # noqa: T201


if __name__ == "__main__":
    main()
