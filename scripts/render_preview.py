#!/usr/bin/env python3
"""Render a flat top view and a shaded 3/4 view of the plaque 3MF."""
import sys
import numpy as np
import trimesh
import cv2

BASE_RGB = (242, 240, 234)
LOGO_RGB = (26, 26, 26)


def zbuffer(meshes, size, eye, up=(0, 0, 1), pad=1.06):
    """Tiny painter/z-buffer renderer with one headlight, orthographic."""
    eye = np.asarray(eye, float)
    fwd = -eye / np.linalg.norm(eye)
    right = np.cross(fwd, up); right /= np.linalg.norm(right)
    upv = np.cross(right, fwd)
    R = np.vstack([right, upv, -fwd])

    centre = np.mean([m.bounds for m in meshes], axis=0).mean(axis=0)
    cam = [ (m.vertices - centre) @ R.T for m in meshes ]
    allpts = np.vstack(cam)
    span = max(np.ptp(allpts[:, 0]), np.ptp(allpts[:, 1])) * pad
    s = size / span

    img = np.full((size, size, 3), 255, np.uint8)
    depth = np.full((size, size), -np.inf)

    for pts, mesh, rgb in zip(cam, meshes, (BASE_RGB, LOGO_RGB)):
        scr = np.empty_like(pts)
        scr[:, 0] = pts[:, 0] * s + size / 2
        scr[:, 1] = size / 2 - pts[:, 1] * s
        scr[:, 2] = pts[:, 2]
        tris = scr[mesh.faces]
        normals = mesh.face_normals @ R.T
        for i in np.flatnonzero(normals[:, 2] > 0):           # front facing only
            t = tris[i]
            x0, y0 = np.floor(t[:, :2].min(axis=0)).astype(int)
            x1, y1 = np.ceil(t[:, :2].max(axis=0)).astype(int) + 1
            x0, y0 = max(x0, 0), max(y0, 0)
            x1, y1 = min(x1, size), min(y1, size)
            if x1 <= x0 or y1 <= y0:
                continue
            ys, xs = np.mgrid[y0:y1, x0:x1]
            px, py = xs + 0.5, ys + 0.5
            (ax, ay), (bx, by), (cx_, cy_) = t[0, :2], t[1, :2], t[2, :2]
            det = (by - cy_) * (ax - cx_) + (cx_ - bx) * (ay - cy_)
            if abs(det) < 1e-12:
                continue
            # barycentric weights give a true per-pixel depth
            w0 = ((by - cy_) * (px - cx_) + (cx_ - bx) * (py - cy_)) / det
            w1 = ((cy_ - ay) * (px - cx_) + (ax - cx_) * (py - cy_)) / det
            w2 = 1.0 - w0 - w1
            inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
            if not inside.any():
                continue
            z = w0 * t[0, 2] + w1 * t[1, 2] + w2 * t[2, 2]
            win = depth[y0:y1, x0:x1]
            hit = inside & (z > win)
            if not hit.any():
                continue
            lam = 0.32 + 0.68 * float(normals[i][2])          # headlight shading
            img[y0:y1, x0:x1][hit] = [int(c * lam) for c in rgb[::-1]]
            win[hit] = z[hit]
    return img


def flat_top(meshes, size):
    img = np.full((size, size, 3), 255, np.uint8)
    sc = size / 50.0
    for mesh, rgb in zip(meshes, (BASE_RGB, LOGO_RGB)):
        v, f = mesh.vertices, mesh.faces
        top = f[np.all(np.abs(v[f][:, :, 2] - 5.0) < 1e-6, axis=1)]
        tri = v[top][:, :, :2].copy()
        tri[:, :, 0] *= sc
        tri[:, :, 1] = (50 - tri[:, :, 1]) * sc
        cv2.fillPoly(img, [t.astype(np.int32) for t in tri], rgb[::-1],
                     lineType=cv2.LINE_AA)
    return img


if __name__ == '__main__':
    src, out = sys.argv[1], sys.argv[2]
    scene = trimesh.load(src)
    meshes = [scene.geometry['Base'], scene.geometry['Logo']]
    top = flat_top(meshes, 900)
    iso = zbuffer(meshes, 900, eye=(38, -52, 46))
    cv2.imwrite(out, np.hstack([top, np.full((900, 16, 3), 255, np.uint8), iso]))
    print('wrote', out)
