#!/usr/bin/env python3
"""Build a two-colour 3MF plaque from a black-and-white logo bitmap.

The result is a 50 x 50 x 5 mm rounded square containing two mating solids:

  * "Base"  - the plate, with the logo recessed into its top face
  * "Logo"  - a thin inlay that fills that recess exactly

The two solids touch but never overlap, so a slicer can assign a different
filament to each while the overall part stays exactly 5 mm thick.
"""

import argparse
import zipfile
from pathlib import Path

import cv2
import numpy as np
import trimesh
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union
from shapely.geometry.polygon import orient

# ---------------------------------------------------------------- geometry --
PLATE_SIZE = 50.0     # mm, outer square
PLATE_THICK = 5.0     # mm, total thickness
CORNER_R = 5.0        # mm, corner radius
INLAY_DEPTH = 0.6     # mm, how deep the logo is set into the top face
LOGO_FIT = 43.0       # mm, logo is scaled to fit this square
MIN_FEATURE_AREA = 0.05   # mm^2, smaller islands/holes are dropped as noise
SIMPLIFY_PX = 0.75    # contour simplification tolerance, source pixels

BASE_COLOR = "#F2F0EAFF"
LOGO_COLOR = "#1A1A1AFF"


def trace(image_path):
    """Vectorise the dark pixels of *image_path* into a shapely MultiPolygon."""
    img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise SystemExit(f"cannot read {image_path}")
    mask = (img < 128).astype(np.uint8)

    contours, hierarchy = cv2.findContours(
        mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    hierarchy = hierarchy[0]

    polys = []
    for i, node in enumerate(hierarchy):
        if node[3] != -1:          # not a top level contour -> it is a hole
            continue
        shell = contours[i][:, 0, :].astype(float)
        if len(shell) < 4:
            continue
        holes = []
        child = node[2]
        while child != -1:
            ring = contours[child][:, 0, :].astype(float)
            if len(ring) >= 4:
                holes.append(ring)
            child = hierarchy[child][0]
        poly = Polygon(shell, holes)
        if not poly.is_valid:
            poly = poly.buffer(0)
        poly = poly.simplify(SIMPLIFY_PX, preserve_topology=True)
        if not poly.is_empty:
            polys.append(poly)

    merged = unary_union(polys)
    return MultiPolygon([merged]) if isinstance(merged, Polygon) else merged


def to_millimetres(shape, fit):
    """Flip to a Y-up frame, scale so the drawing fits *fit* mm, centre on 0,0."""
    minx, miny, maxx, maxy = shape.bounds
    scale = fit / max(maxx - minx, maxy - miny)
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2

    out = []
    for poly in shape.geoms:
        def conv(coords):
            a = np.asarray(coords, dtype=float)
            return np.column_stack([(a[:, 0] - cx) * scale,
                                    (cy - a[:, 1]) * scale])   # Y flips here
        out.append(Polygon(conv(poly.exterior.coords),
                           [conv(r.coords) for r in poly.interiors]))
    return MultiPolygon(out), scale


def drop_noise(shape, min_area):
    """Remove islands and holes too small to survive a nozzle."""
    kept, dropped_parts, dropped_holes = [], 0, 0
    for poly in shape.geoms:
        if poly.area < min_area:
            dropped_parts += 1
            continue
        holes = []
        for ring in poly.interiors:
            if Polygon(ring).area < min_area:
                dropped_holes += 1
            else:
                holes.append(ring)
        kept.append(orient(Polygon(poly.exterior, holes), 1.0))
    return MultiPolygon(kept), dropped_parts, dropped_holes


def rounded_square(size, radius):
    half = size / 2 - radius
    return box(-half, -half, half, half).buffer(radius, quad_segs=32)


def extrude(shape, height, z0):
    parts = [trimesh.creation.extrude_polygon(p, height) for p in shape.geoms]
    mesh = trimesh.util.concatenate(parts) if len(parts) > 1 else parts[0]
    mesh.apply_translation([0, 0, z0])
    return mesh


# -------------------------------------------------------------- 3MF output --
MODEL_HEAD = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<model unit="millimeter" xml:lang="en-US"'
    ' xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"'
    ' xmlns:m="http://schemas.microsoft.com/3dmanufacturing/material/2015/02">\n'
)
CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels"'
    ' ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model"'
    ' ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
    '</Types>'
)
RELS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships'
    ' xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel0"'
    ' Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
    '</Relationships>'
)


def mesh_xml(mesh):
    rows = ['   <mesh>\n    <vertices>\n']
    for x, y, z in mesh.vertices:
        rows.append(f'     <vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>\n')
    rows.append('    </vertices>\n    <triangles>\n')
    for a, b, c in mesh.faces:
        rows.append(f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>\n')
    rows.append('    </triangles>\n   </mesh>\n')
    return ''.join(rows)


def write_3mf(path, parts):
    """parts: list of (name, mesh, colour). Written as one object with components."""
    xml = [MODEL_HEAD, ' <resources>\n', '  <basematerials id="1">\n']
    for name, _, colour in parts:
        xml.append(f'   <base name="{name}" displaycolor="{colour}"/>\n')
    xml.append('  </basematerials>\n')

    for index, (name, mesh, _) in enumerate(parts):
        oid = 2 + index
        xml.append(f'  <object id="{oid}" type="model" name="{name}"'
                   f' pid="1" pindex="{index}">\n')
        xml.append(mesh_xml(mesh))
        xml.append('  </object>\n')

    assembly = 2 + len(parts)
    xml.append(f'  <object id="{assembly}" type="model" name="Logo plaque">\n'
               '   <components>\n')
    for index in range(len(parts)):
        xml.append(f'    <component objectid="{2 + index}"/>\n')
    xml.append('   </components>\n  </object>\n </resources>\n')
    xml.append(f' <build>\n  <item objectid="{assembly}"/>\n </build>\n</model>\n')

    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr('[Content_Types].xml', CONTENT_TYPES)
        z.writestr('_rels/.rels', RELS)
        z.writestr('3D/3dmodel.model', ''.join(xml))


# -------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('image', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()

    traced = trace(args.image)
    logo2d, scale = to_millimetres(traced, LOGO_FIT)
    logo2d, n_parts, n_holes = drop_noise(logo2d, MIN_FEATURE_AREA)
    minx, miny, maxx, maxy = logo2d.bounds
    print(f"traced {len(logo2d.geoms)} islands, "
          f"{sum(len(p.interiors) for p in logo2d.geoms)} holes "
          f"(dropped {n_parts} specks, {n_holes} pinholes) "
          f"at {scale:.5f} mm/px")
    print(f"logo footprint {maxx - minx:.2f} x {maxy - miny:.2f} mm")

    plate2d = rounded_square(PLATE_SIZE, CORNER_R)
    logo = extrude(logo2d, INLAY_DEPTH, PLATE_THICK - INLAY_DEPTH)

    # Cut the recess with a cutter that pokes out of the top face, so the only
    # coincident surfaces in the boolean are the ones we actually want.
    cutter = extrude(logo2d, INLAY_DEPTH + 1.0, PLATE_THICK - INLAY_DEPTH)
    plate = trimesh.creation.extrude_polygon(plate2d, PLATE_THICK)
    base = trimesh.boolean.difference([plate, cutter], engine='manifold')

    for name, mesh in (('base', base), ('logo', logo)):
        mesh.merge_vertices()
        mesh.fix_normals()
        assert mesh.is_watertight, f"{name} is not watertight"
        assert mesh.volume > 0, f"{name} has non-positive volume"

    expected = plate.volume
    got = base.volume + logo.volume
    print(f"base {base.volume:8.1f} mm^3 ({len(base.faces)} tris)")
    print(f"logo {logo.volume:8.1f} mm^3 ({len(logo.faces)} tris)")
    print(f"sum vs solid plate: {got:.1f} / {expected:.1f} mm^3 "
          f"(delta {abs(got - expected):.4f})")
    assert abs(got - expected) < 1e-3, "parts overlap or leave a gap"

    # Sit the build on the origin corner, both parts by the same amount.
    shift = np.array([PLATE_SIZE / 2, PLATE_SIZE / 2, 0.0])
    base.apply_translation(shift)
    logo.apply_translation(shift)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_3mf(args.output, [('Base', base, BASE_COLOR),
                            ('Logo', logo, LOGO_COLOR)])
    print(f"wrote {args.output} ({args.output.stat().st_size / 1024:.1f} kB)")


if __name__ == '__main__':
    main()
