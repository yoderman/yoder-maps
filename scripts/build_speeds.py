#!/usr/bin/env python3
"""Turns an OpenStreetMap extract into the launcher's speed limit file.

Every road is kept, with or without a limit, so that a car on a road of unknown limit is not given
the limit of the road beside it. All numbers are big-endian:

    "YSL1", number of cells
    for each cell, sorted: row, column, first record, number of records   (4 x int32)
    records: latitude 1, longitude 1, latitude 2, longitude 2 (int32, millionths of a degree),
             limit in mph going from point 1 to 2, limit the other way (uint8, 0 if unknown)

A cell is a hundredth of a degree square. A piece of road is listed in every cell its box touches.
"""
import collections
import math
import struct
import sys

import osmium

CELL = 10_000  # Millionths of a degree.
TOLERANCE = 4.0  # Metres a simplified road may stray from the mapped one.
ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
         "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}


def mph(value):
    """A maxspeed tag in miles per hour, or 0 if it gives no single number."""
    words = (value or "").split()
    if not words or not words[0].isdigit():
        return 0
    if words[1:] == ["mph"]:
        speed = int(words[0])
    elif not words[1:]:
        speed = round(int(words[0]) * 0.621371)  # A bare number is km/h.
    else:
        return 0
    return speed if 0 < speed <= 100 else 0


def simplify(points):
    """Douglas-Peucker over (latitude, longitude) pairs."""
    if len(points) < 3:
        return points
    north = 111_320.0
    east = north * math.cos(math.radians(points[0][0] / 1e6))
    flat = [(lon / 1e6 * east, lat / 1e6 * north) for lat, lon in points]
    keep = {0, len(points) - 1}
    spans = [(0, len(points) - 1)]
    while spans:
        first, last = spans.pop()
        ax, ay = flat[first]
        dx, dy = flat[last][0] - ax, flat[last][1] - ay
        length = dx * dx + dy * dy
        worst, far = 0.0, None
        for index in range(first + 1, last):
            px, py = flat[index][0] - ax, flat[index][1] - ay
            part = max(0.0, min(1.0, (px * dx + py * dy) / length)) if length else 0.0
            away = math.hypot(px - part * dx, py - part * dy)
            if away > worst:
                worst, far = away, index
        if worst > TOLERANCE:
            keep.add(far)
            spans += [(first, far), (far, last)]
    return [points[index] for index in sorted(keep)]


def main(source, target):
    cells = collections.defaultdict(bytearray)
    ways = limited = 0
    roads = osmium.FileProcessor(source).with_locations().with_filter(osmium.filter.KeyFilter("highway"))
    for way in roads:
        if not way.is_way() or way.tags.get("highway") not in ROADS:
            continue
        both = way.tags.get("maxspeed")
        forward = mph(way.tags.get("maxspeed:forward", both))
        back = mph(way.tags.get("maxspeed:backward", both))
        points = [(round(n.location.lat * 1e6), round(n.location.lon * 1e6)) for n in way.nodes if n.location.valid()]
        ways += 1
        limited += bool(forward or back)
        points = simplify(points)
        for (lat1, lon1), (lat2, lon2) in zip(points, points[1:]):
            record = struct.pack(">iiiiBB", lat1, lon1, lat2, lon2, forward, back)
            for row in range(min(lat1, lat2) // CELL, max(lat1, lat2) // CELL + 1):
                for column in range(min(lon1, lon2) // CELL, max(lon1, lon2) // CELL + 1):
                    cells[row, column] += record
    if not limited:
        raise SystemExit("No roads with a speed limit found")
    with open(target, "wb") as out:
        out.write(b"YSL1" + struct.pack(">i", len(cells)))
        first = 0
        for key in sorted(cells):
            count = len(cells[key]) // 18
            out.write(struct.pack(">iiii", *key, first, count))
            first += count
        for key in sorted(cells):
            out.write(cells[key])
    print(f"{limited} of {ways} roads have a speed limit; {first} records in {len(cells)} cells")


if __name__ == "__main__":
    main(*sys.argv[1:])
