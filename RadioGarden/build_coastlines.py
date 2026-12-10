#!/usr/bin/env python3
"""
Download Natural Earth 50m vector coastlines & country borders and compile them
into a compact GPU-ready binary vertex file (coastlines.bin) of GL_LINES pairs:
  [x, y, z, kind] float32 per vertex (kind: 1.0 = coastline, 0.35 = country border)
Subdivides any long segment (> 1.5 deg) along the sphere so lines hug the 3D globe
tightly at all altitudes down to 38 km deep zoom.
"""

import json
import math
import os
import struct
import urllib.request

APP_DIR = os.path.dirname(os.path.abspath(__file__))
HEADERS = {"User-Agent": "EarthRadio/1.0"}

SOURCES = [
    ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_coastline.geojson", 1.0),
    ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_boundary_lines_land.geojson", 0.35),
]


def latlon_to_xyz(lat_deg: float, lon_deg: float):
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    cl = math.cos(lat)
    return (cl * math.sin(lon), math.sin(lat), cl * math.cos(lon))


def emit_linestring(coords: list, kind: float, out_floats: list):
    if len(coords) < 2:
        return
    for i in range(len(coords) - 1):
        lon0, lat0 = float(coords[i][0]), float(coords[i][1])
        lon1, lat1 = float(coords[i + 1][0]), float(coords[i + 1][1])
        # Skip antimeridian wrap artifacts (> 180 deg jump)
        if abs(lon1 - lon0) > 180.0:
            continue
        p0 = latlon_to_xyz(lat0, lon0)
        p1 = latlon_to_xyz(lat1, lon1)
        # Subdivide segments longer than ~1.5 degrees so lines never cut inside the sphere
        dot = max(-1.0, min(1.0, p0[0]*p1[0] + p0[1]*p1[1] + p0[2]*p1[2]))
        ang_deg = math.degrees(math.acos(dot))
        steps = max(1, int(math.ceil(ang_deg / 1.5)))
        prev = p0
        for s in range(1, steps + 1):
            t = s / steps
            x = p0[0] + (p1[0] - p0[0]) * t
            y = p0[1] + (p1[1] - p0[1]) * t
            z = p0[2] + (p1[2] - p0[2]) * t
            inv = 1.0 / math.sqrt(x*x + y*y + z*z)
            cur = (x * inv, y * inv, z * inv)
            out_floats.extend((prev[0], prev[1], prev[2], kind, cur[0], cur[1], cur[2], kind))
            prev = cur


def main():
    floats = []
    for url, kind in SOURCES:
        name = url.rsplit("/", 1)[-1]
        print(f"Downloading {name}...")
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as resp:
            gj = json.loads(resp.read().decode("utf-8", "ignore"))
        before = len(floats) // 8
        for feat in gj.get("features", []):
            geom = feat.get("geometry") or {}
            gtype = geom.get("type")
            coords = geom.get("coordinates") or []
            if gtype == "LineString":
                emit_linestring(coords, kind, floats)
            elif gtype == "MultiLineString":
                for line in coords:
                    emit_linestring(line, kind, floats)
            elif gtype == "Polygon":
                for ring in coords:
                    emit_linestring(ring, kind, floats)
            elif gtype == "MultiPolygon":
                for poly in coords:
                    for ring in poly:
                        emit_linestring(ring, kind, floats)
        added = (len(floats) // 8) - before
        print(f"  -> {added:,} 3D line segments (kind={kind})")

    out_path = os.path.join(APP_DIR, "coastlines.bin")
    num_verts = len(floats) // 4
    with open(out_path, "wb") as f:
        f.write(struct.pack("<I", num_verts))
        f.write(struct.pack(f"<{len(floats)}f", *floats))
    print(f"Saved {out_path}: {num_verts:,} vertices ({num_verts//2:,} segments, {os.path.getsize(out_path)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
