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
import urllib.error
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


def previous_packs(download_url):
    """The newest release's catalog, by pack id; empty if there is none."""
    repository = download_url.rsplit("/download/", 1)[0]
    try:
        with urllib.request.urlopen(f"{repository}/latest/download/catalog.json", timeout=60) as response:
            return {pack["id"]: pack for pack in json.load(response)["packs"]}
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return {}
        raise


def reuse(pack, old, path):
    """Fetches the published file again if this pack is still cut the same way. It keeps its checksum,
    so devices that have it don't download it again."""
    if old is None or any(old.get(key) != pack.get(key) for key in ("kind", "minzoom", "maxzoom", "bbox")):
        return False
    urllib.request.urlretrieve(old["url"], path)
    if sha256(path) != old["sha256"]:
        raise SystemExit(f"{path.name} did not download whole")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pmtiles", required=True, help="path to the go-pmtiles binary")
    parser.add_argument("--download-url", required=True, help="where the release files will be served from")
    parser.add_argument("--refresh", action="store_true", help="cut every pack afresh from the newest data")
    args = parser.parse_args()

    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    snapshot, map_url = latest_map_snapshot()
    published = {} if args.refresh else previous_packs(args.download_url)
    catalog = []
    for pack in json.loads((ROOT / "packs.json").read_text()):
        speed = pack["kind"] == "speed"
        path = out / f"{pack['id']}.{'bin' if speed else 'pmtiles'}"
        old = published.get(pack["id"])
        if reuse(pack, old, path):
            source = old["source"]
        elif speed:
            extract = out / f"{pack['id']}.osm.pbf"
            urllib.request.urlretrieve(pack["extract"], extract)
            subprocess.run([ROOT / "scripts" / "build_speeds.py", extract, path], check=True)
            extract.unlink()
            source = pack["extract"]
        else:
            source = snapshot if pack["kind"] == "map" else "mapterhorn"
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
            "source": source,
        })
    (out / "catalog.json").write_text(json.dumps({"format": 1, "packs": catalog}, indent=2) + "\n")
    for pack in catalog:
        print(f"{pack['file']}: {pack['size'] / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
