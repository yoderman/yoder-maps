#!/usr/bin/env python3
"""Cuts each pack in packs.json out of a published world file and writes out/catalog.json.

Only the needed parts are downloaded (HTTP range requests), so no planet-sized disk is used.
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAP_HOST = "https://btrfs.openfreemap.com"  # OpenStreetMap data, OpenMapTiles layout
TERRAIN_URL = "https://download.mapterhorn.com/planet.pmtiles"  # Terrarium elevation tiles, z0-12
ASSET_LIMIT = 2 * 1024**3  # GitHub rejects release files of 2 GiB or more.


def latest_map_snapshot():
    """Returns (snapshot name, URL) of the newest finished OpenFreeMap planet."""
    request = urllib.request.Request(f"{MAP_HOST}/files.txt", headers={"User-Agent": "yoder-maps"})
    with urllib.request.urlopen(request, timeout=60) as response:
        files = set(response.read().decode().split())
    snapshots = sorted(
        match.group(1)
        for name in files
        if (match := re.fullmatch(r"areas/planet/([^/]+)/tiles\.pmtiles", name))
        and f"areas/planet/{match.group(1)}/done" in files
    )
    if not snapshots:
        raise SystemExit("No finished planet.pmtiles listed by OpenFreeMap")
    return snapshots[-1], f"{MAP_HOST}/areas/planet/{snapshots[-1]}/tiles.pmtiles"


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pmtiles", required=True, help="path to the go-pmtiles binary")
    parser.add_argument("--download-url", required=True, help="where the release files will be served from")
    args = parser.parse_args()

    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    snapshot, map_url = latest_map_snapshot()
    catalog = []
    for pack in json.loads((ROOT / "packs.json").read_text()):
        path = out / f"{pack['id']}.pmtiles"
        command = [args.pmtiles, "extract", map_url if pack["kind"] == "map" else TERRAIN_URL, str(path),
                   f"--minzoom={pack['minzoom']}", f"--maxzoom={pack['maxzoom']}"]
        if "bbox" in pack:
            command.append(f"--bbox={pack['bbox']}")
        subprocess.run(command, check=True)
        subprocess.run([args.pmtiles, "verify", str(path)], check=True)
        subprocess.run([args.pmtiles, "show", str(path)], check=True)
        size = path.stat().st_size
        if size >= ASSET_LIMIT:
            raise SystemExit(f"{path.name} is {size} bytes, too big for one release file")
        catalog.append(pack | {
            "file": path.name,
            "url": f"{args.download_url}/{path.name}",
            "size": size,
            "sha256": sha256(path),
            "source": snapshot if pack["kind"] == "map" else "mapterhorn",
        })
    (out / "catalog.json").write_text(json.dumps({"format": 1, "packs": catalog}, indent=2) + "\n")
    for pack in catalog:
        print(f"{pack['file']}: {pack['size'] / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
