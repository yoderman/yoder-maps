# Yoder maps

Offline map and terrain packs for [Yoder Launcher](https://github.com/yoderman/yoder-launcher).

The packs are PMTiles files attached to this repository's releases, not committed to git.
`catalog.json` in the newest release lists them with their size, checksum and download address.
`packs.json` says which packs to build.
To avoid storing anything twice, each pack holds only the zoom levels that the wider packs don't,
so a state pack needs the North America and planet packs under it. Run the **Build packs** workflow to publish a new release.

The speed limit file is made from a [Geofabrik](https://download.geofabrik.de/) extract of OpenStreetMap by
`scripts/build_speeds.py`, which describes its format. A new release reuses the published map files unless
the workflow is run with **refresh**.

## Credits

- Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors (ODbL).
- Map layout © [OpenMapTiles](https://openmaptiles.org/), tiles from [OpenFreeMap](https://openfreemap.org/).
- Terrain from [Mapterhorn](https://mapterhorn.com/attribution), which combines open elevation
  data including USGS 3DEP and Copernicus DEM.
