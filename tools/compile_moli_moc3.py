"""Compile 「墨璃星夜 · 黑长直少女」 53-Layer Pro Rig directly into a native Live2D Cubism v3.03 .moc3 model
for direct drop-in loading inside VTube Studio (StreamingAssets/Live2DModels/) — ZERO Cubism Editor required!
Also builds:
  - exports/moli_xingye_vts_package/ (moli_xingye.moc3, texture_00.png, model3/cdi3/physics3/vtube, 10 exp3, icon.png, PSD, guide)
  - exports/moli_xingye_live2d_pro_standalone.html (zero-server file:// direct-open HTML)
  - exports/moli_xingye_vts_model_ready.zip (lean VTS-ready archive)
  - exports/moli_xingye_vts_full_with_psd.zip (full archive with 53-layer PSD)
  - debug/_moc3_binary_verify.png (round-trip Moc3.from_file() visual render across 6 poses!)
"""
from __future__ import annotations
import base64
import itertools
import json
import math
import os
import shutil
import sys
import uuid
import zipfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR / "vendor" / "py-moc3" / "src"))
from moc3 import Moc3, SECTION_LAYOUT  # noqa: E402
from moc3._core import ElemType, ADDITIONAL_V303  # noqa: E402

if SECTION_LAYOUT[41].name == "art_mesh.position_index_counts":
    SECTION_LAYOUT[41], SECTION_LAYOUT[44] = SECTION_LAYOUT[44], SECTION_LAYOUT[41]
    SECTION_LAYOUT[82], SECTION_LAYOUT[83] = SECTION_LAYOUT[83], SECTION_LAYOUT[82]

BASE = Path(r"./workspace\06_live2d_rig")
STUDIO_DIR = BASE / "studio"
STUDIO_MODEL = STUDIO_DIR / "model"
EXPORTS_DIR = BASE / "exports"
VTS_OUT = EXPORTS_DIR / "moli_xingye_vts_package"
DEBUG_DIR = BASE / "debug"

ATLAS_SIZE = 4096
ATLAS_PAD = 6
PPU = 1000.0


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def dilate_color(rgba: np.ndarray) -> np.ndarray:
    a = rgba[:, :, 3]
    peak = int(a.max())
    if peak == 0:
        return rgba
    thr = 245 if peak >= 245 else max(1, int(peak * 0.72))
    solid = a >= thr
    if solid.all():
        return rgba
    _, labels = cv2.distanceTransformWithLabels(
        (~solid).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    ys, xs = np.nonzero(solid)
    out = rgba.copy()
    mask = a < thr
    out[mask, :3] = rgba[ys[labels[mask] - 1], xs[labels[mask] - 1], :3]
    return out


def create_procedural_blush(face_bounds: dict, lm: dict, W: int, H: int) -> np.ndarray:
    tw, th = 256, 320
    u = np.linspace(0, 1, tw, dtype=np.float32)[None, :]
    v = np.linspace(0, 1, th, dtype=np.float32)[:, None]
    Bx, By, Bw, Bh = face_bounds["x"], face_bounds["y"], face_bounds["w"], face_bounds["h"]
    cL = ((lm["cheekVL"]["x"] * W - Bx) / Bw, (lm["cheekVL"]["y"] * H + 3.0 - By) / Bh)
    cR = ((lm["cheekVR"]["x"] * W - Bx) / Bw, (lm["cheekVR"]["y"] * H + 3.0 - By) / Bh)
    dL = np.hypot((u - cL[0]) * 0.88, (v - cL[1]) * 1.50)
    dR = np.hypot((u - cR[0]) * 0.88, (v - cR[1]) * 1.50)

    def smoothstep(e0, e1, x):
        t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    a = np.clip((smoothstep(0.28, 0.03, dL) + smoothstep(0.28, 0.03, dR)) * 0.42, 0.0, 0.44)
    out = np.zeros((th, tw, 4), dtype=np.uint8)
    out[:, :, 0] = 255
    out[:, :, 1] = 122
    out[:, :, 2] = 146
    out[:, :, 3] = np.clip(a * 255.0, 0, 255).astype(np.uint8)
    return out


def pack_atlas(entries):
    atlas = np.zeros((ATLAS_SIZE, ATLAS_SIZE, 4), dtype=np.uint8)
    x = y = shelf = 0
    placed = {}
    unique = [e for e in entries if not e.get("copy_of")]
    for e in sorted(unique, key=lambda it: -it["rgba"].shape[0]):
        img = dilate_color(e["rgba"])
        h, w = img.shape[:2]
        if x + w + 2 * ATLAS_PAD > ATLAS_SIZE:
            x = 0
            y += shelf + 2 * ATLAS_PAD
            shelf = 0
        if y + h + 2 * ATLAS_PAD > ATLAS_SIZE:
            raise RuntimeError(f"Atlas overflow at {e['id']} ({w}x{h})")
        padded = np.pad(img, ((ATLAS_PAD, ATLAS_PAD), (ATLAS_PAD, ATLAS_PAD), (0, 0)), mode="edge")
        atlas[y:y + h + 2 * ATLAS_PAD, x:x + w + 2 * ATLAS_PAD] = padded
        placed[e["id"]] = (x + ATLAS_PAD, y + ATLAS_PAD, w, h)
        x += w + 2 * ATLAS_PAD
        shelf = max(shelf, h)
    return atlas, placed


def make_grid_mesh(bounds: dict, cols: int, rows: int, atlas_rect: tuple[int, int, int, int]):
    ax, ay, aw, ah = atlas_rect
    us = np.linspace(0.0, 1.0, cols + 1)
    vs = np.linspace(0.0, 1.0, rows + 1)
    uu, vv = np.meshgrid(us, vs)
    xs = bounds["x"] + uu * bounds["w"]
    ys = bounds["y"] + vv * bounds["h"]
    verts = np.stack([xs.ravel(), ys.ravel()], axis=1)
    u_tex = (ax + 0.5 + uu * max(1.0, aw - 1.0)) / ATLAS_SIZE
    v_tex = (ay + 0.5 + vv * max(1.0, ah - 1.0)) / ATLAS_SIZE
    uvs = np.stack([u_tex.ravel(), v_tex.ravel()], axis=1)
    tris = []
    for r in range(rows):
        for c in range(cols):
            tl = r * (cols + 1) + c
            tr = tl + 1
            bl = tl + (cols + 1)
            br = bl + 1
            tris.append([tl, tr, bl])
            tris.append([tr, br, bl])
    return verts, uvs, np.array(tris, dtype=np.int32), np.stack([uu.ravel(), vv.ravel()], axis=1)


def cubic_basis(t):
    mt = 1.0 - t
    return (mt * mt * mt, 3.0 * mt * mt * t, 3.0 * mt * t * t, t * t * t)


def eval_bezier_1d(t, p0, p1, p2, p3):
    b0, b1, b2, b3 = cubic_basis(t)
    return b0 * p0 + b1 * p1 + b2 * p2 + b3 * p3


def eval_bezier_4x4(u, v, dx, dy):
    bu = cubic_basis(u)
    bv = cubic_basis(v)
    ox = np.zeros_like(u)
    oy = np.zeros_like(u)
    for r in range(4):
        for c in range(4):
            w = bv[r] * bu[c]
            ox = ox + w * dx[r * 4 + c]
            oy = oy + w * dy[r * 4 + c]
    return ox, oy


def rotate_2d(x, y, px, py, rad):
    c, s = math.cos(rad), math.sin(rad)
    dx, dy = x - px, y - py
    return px + dx * c - dy * s, py + dx * s + dy * c


def uv_of_grid(pts: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    u = np.interp(pts[:, 0], xs, np.linspace(0.0, 1.0, len(xs)))
    v = np.interp(pts[:, 1], ys, np.linspace(0.0, 1.0, len(ys)))
    return np.stack([u, v], axis=1)


def warp_apply_quad(grid_pts: np.ndarray, rows: int, cols: int, uv: np.ndarray) -> np.ndarray:
    x = uv[:, 0] * cols
    y = uv[:, 1] * rows
    c0 = np.clip(np.floor(x).astype(int), 0, cols - 1)
    r0 = np.clip(np.floor(y).astype(int), 0, rows - 1)
    fx = x - c0
    fy = y - r0
    i00 = r0 * (cols + 1) + c0
    idx = np.stack([i00, i00 + 1, i00 + cols + 1, i00 + cols + 2], axis=1)
    w = np.stack([(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy], axis=1)
    return (grid_pts[idx] * w[:, :, None]).sum(axis=1)


class MoliMocRig:
    """Exact Python port of our QA-verified 53-layer Moli Xingye (黑长直少女) 3D head/eye/mouth/physics math."""

    def __init__(self, rig_data: dict):
        self.W = int(rig_data["width"])   # 832
        self.H = int(rig_data["height"])  # 1248
        self.lm = rig_data["landmarks"]
        self.scale = self.W / 832.0       # 1.0 in native 832x1248 space
        self.rel = self.W / 960.0         # ~0.8667 relative to 960-wide tuning constants
        # Exact fitted eyeBlink parameters from 06_live2d_rig/studio/engine/webgl2_renderer.js lines 734-765!
        self.eb = {
            "exVL": 381.5,
            "exVR": 450.0,
            "hw": 17.5,
            "yUpOpenCenter": 163.6,
            "yUpOpenArch": 8.9,
            "yLoOpenCenter": 187.4,
            "yLoOpenArch": 6.8,
            "yClosedNeutralCenter": 183.8,
            "yClosedNeutralDip": 3.6,
            "yClosedSmileCenter": 173.0,
            "yClosedSmileArch": 7.6,
            "sideTop": 172.0,
            "sideBot": 183.2,
        }
        self.spineX = self.lm["headPivot"]["x"] * self.W
        self.spineY = self.H * 0.90
        self.neckX = self.lm["neckPivot"]["x"] * self.W
        self.neckY = self.lm["neckPivot"]["y"] * self.H
        self.headPivotX = self.lm["headPivot"]["x"] * self.W
        self.headPivotY = self.lm["headPivot"]["y"] * self.H
        self.faceRx = max(40.0, self.lm["faceRadius"]["rx"] * self.W)
        self.eyeCenterY = self.lm["eyeVL"]["y"] * self.H
        self.face_bounds = next(p["bounds"] for p in rig_data["parts"] if p["role"] == "head_base")
        self.front_hair_bounds = next(p["bounds"] for p in rig_data["parts"] if p["role"] == "front_hair")
        self.back_hair_bounds = next(p["bounds"] for p in rig_data["parts"] if p["role"] == "back_hair")
        self.side_l_bounds = next(p["bounds"] for p in rig_data["parts"] if p["role"] == "hair_side_vl")
        self.side_r_bounds = next(p["bounds"] for p in rig_data["parts"] if p["role"] == "hair_side_vr")
        self.chest_l_bounds = next(p["bounds"] for p in rig_data["parts"] if p["role"] == "hair_chest_vl")
        self.chest_r_bounds = next(p["bounds"] for p in rig_data["parts"] if p["role"] == "hair_chest_vr")
        self.ear_l_piv = next(p["pivot"] for p in rig_data["parts"] if p["role"] == "ear_vl")
        self.ear_r_piv = next(p["pivot"] for p in rig_data["parts"] if p["role"] == "ear_vr")
        self.side_l_piv = next(p["pivot"] for p in rig_data["parts"] if p["role"] == "hair_side_vl")
        self.side_r_piv = next(p["pivot"] for p in rig_data["parts"] if p["role"] == "hair_side_vr")
        self.acc_l_piv = next(p["pivot"] for p in rig_data["parts"] if p["role"] == "hair_acc_vl")
        self.acc_r_piv = next(p["pivot"] for p in rig_data["parts"] if p["role"] == "hair_acc_vr")

    def transform_body(self, pts: np.ndarray, bodyX_deg: float, bodyY_deg: float, bodyZ_deg: float, breath: float) -> np.ndarray:
        x = pts[:, 0].copy()
        y = pts[:, 1].copy()
        bx = clamp(bodyX_deg / 15.0, -1.05, 1.05)
        by = clamp(bodyY_deg / 10.0, -1.05, 1.05)
        bz_rad = math.radians(clamp(bodyZ_deg, -15.0, 15.0))
        tw = np.clip((self.spineY - y) / max(60.0, self.spineY - self.neckY), 0.0, 1.06)
        nx = x + bx * 16.0 * self.rel * tw
        ny = y - by * 9.0 * self.rel * tw - breath * 7.8 * self.rel * tw
        nx = self.spineX + (nx - self.spineX) * (1.0 - abs(bx) * 0.052 * tw)
        rot_w = np.minimum(1.0, 0.25 + 0.75 * tw)
        rot = bz_rad * 0.48 * rot_w
        c, s = np.cos(rot), np.sin(rot)
        dx, dy = nx - self.spineX, ny - self.spineY
        rx = self.spineX + dx * c - dy * s
        ry = self.spineY + dx * s + dy * c
        return np.stack([rx, ry], axis=1)

    def _head_fk(self, ax_deg: float, ay_deg: float, az_deg: float):
        ax = clamp(ax_deg / 30.0, -1.05, 1.05)
        ay = clamp(ay_deg / 30.0, -1.05, 1.05)
        az_rad = math.radians(clamp(az_deg, -30.0, 30.0))
        neck_head_rot = az_rad * 0.28
        head_shift_x = ax * 5.2 * self.rel
        head_scale_y = 1.0 + ay * 0.055
        hx, hy = rotate_2d(
            self.neckX + (self.headPivotX - self.neckX) + head_shift_x,
            self.neckY + (self.headPivotY - self.neckY) * head_scale_y - ay * 1.8 * self.rel,
            self.neckX,
            self.neckY,
            neck_head_rot,
        )
        total_rot = az_rad * 0.78
        return ax, ay, az_rad, neck_head_rot, head_shift_x, hx, hy, total_rot

    def _project_head(self, x, y, depthX, depthY, ax, ay, hx, hy, total_rot, foreshorten=0.06):
        lx = x - self.headPivotX + ax * 14.5 * self.rel * depthX
        ly = y - self.headPivotY - ay * 9.8 * self.rel * depthY
        fx = 1.0 - abs(ax) * foreshorten
        fy = 1.0 - abs(ay) * 0.042
        normX = lx / max(50.0, self.faceRx * 1.15)
        curveY = (normX ** 2) * ay * 3.6 * self.rel * np.maximum(0.25, np.abs(depthX))
        crossY = normX * ax * ay * 2.2 * self.rel * np.maximum(0.25, depthX)
        lx = lx * fx
        ly = ly * fy + curveY - crossY
        rx, ry = rotate_2d(lx, ly, 0.0, 0.0, total_rot)
        return hx + rx, hy + ry

    def eval_head_group(self, group: str, pts: np.ndarray, ax_deg: float, ay_deg: float, az_deg: float) -> np.ndarray:
        x = pts[:, 0].copy()
        y = pts[:, 1].copy()
        ax, ay, az_rad, neck_head_rot, head_shift_x, hx, hy, total_rot = self._head_fk(ax_deg, ay_deg, az_deg)

        if group == "HeadFace":
            B = self.face_bounds
            u = np.clip((x - B["x"]) / max(1.0, B["w"]), 0.0, 1.0)
            v = np.clip((y - B["y"]) / max(1.0, B["h"]), 0.0, 1.0)
            dx_c = np.zeros(16)
            dy_c = np.zeros(16)
            farVL, farVR = max(0.0, -ax), max(0.0, ax)
            dx_c[4], dx_c[5], dx_c[6], dx_c[7] = farVL * 1.8 * self.rel, ax * 1.6 * self.rel, ax * 1.6 * self.rel, -farVR * 1.8 * self.rel
            dx_c[8] = farVL * 2.1 * self.rel - farVR * 1.4 * self.rel
            dx_c[9] = ax * 2.5 * self.rel
            dx_c[10] = ax * 2.5 * self.rel
            dx_c[11] = -farVR * 2.1 * self.rel + farVL * 1.4 * self.rel
            dx_c[12] = farVL * 1.6 * self.rel - farVR * 1.04 * self.rel
            dx_c[13] = ax * 3.0 * self.rel * (0.85 if ax < 0 else 1.05)
            dx_c[14] = ax * 3.0 * self.rel * (0.85 if ax > 0 else 1.05)
            dx_c[15] = -farVR * 1.6 * self.rel + farVL * 1.04 * self.rel

            chinPY = (-ay * 4.4 if ay > 0 else -ay * 3.6) * self.rel
            cheekPY = -ay * 1.8 * self.rel
            browPY = (ay * 2.6 if ay > 0 else ay * 1.0) * self.rel
            dy_c[0:4] = [browPY, browPY * 1.1, browPY * 1.1, browPY]
            dy_c[8:12] = cheekPY
            dy_c[12:16] = [chinPY * 0.65, chinPY, chinPY, chinPY * 0.65]
            wx, wy = eval_bezier_4x4(u, v, dx_c, dy_c)
            x, y = x + wx, y + wy
            depth_taper = 1.0 - np.power(np.maximum(0.0, (v - 0.55) / 0.45), 1.4) * 0.20
            x, y = self._project_head(x, y, 0.50 * depth_taper, 0.46 * depth_taper, ax, ay, hx, hy, total_rot, 0.065)

        elif group in ("EyeSocketL", "EyeSocketR"):
            isVL = group == "EyeSocketL"
            ex = (self.eb["exVL"] if isVL else self.eb["exVR"]) * self.scale
            farF = max(0.0, -ax) if isVL else max(0.0, ax)
            nearF = max(0.0, ax) if isVL else max(0.0, -ax)
            sx = 1.0 - farF * 0.19 + nearF * 0.03
            sy = 1.0 - (ay * 0.032 if ay > 0 else abs(ay) * 0.068)
            far_tuck = (1.0 if isVL else -1.0) * farF * 2.2 * self.rel
            x = ex + (x - ex) * sx + far_tuck
            y = self.eyeCenterY + (y - self.eyeCenterY) * sy
            x, y = self._project_head(x, y, 0.685, 0.625, ax, ay, hx, hy, total_rot, 0.06)

        elif group == "Nose":
            nx0 = self.lm["mouth"]["x"] * self.W
            x = nx0 + (x - nx0) * (1.0 - abs(ax) * 0.14)
            x, y = self._project_head(x, y, 0.80, 0.67, ax, ay, hx, hy, total_rot, 0.055)

        elif group == "Mouth":
            mcx = self.lm["mouth"]["x"] * self.W
            mcy = self.lm["mouth"]["y"] * self.H
            u_off = np.clip((x - mcx) / (23.0 * self.rel), -0.6, 0.6)
            yaw_sx = 1.0 - abs(ax) * 0.21
            persp_u = 1.0 - ax * u_off * 0.44
            pitch_sy = 1.0 - abs(ay) * 0.11
            x = mcx + (x - mcx) * yaw_sx * persp_u
            y = mcy + (y - mcy) * pitch_sy - abs(ax) * (u_off ** 2) * 2.1 * self.rel
            x, y = self._project_head(x, y, 0.73, 0.65, ax, ay, hx, hy, total_rot, 0.06)

        elif group == "FrontHair":
            B = self.front_hair_bounds
            v = np.clip((y - B["y"]) / max(1.0, B["h"]), 0.0, 1.0)
            bn = np.clip((v - 0.22) / 0.56, 0.0, 1.0)
            bt = bn * bn * (3.0 - 2.0 * bn)
            x, y = self._project_head(x, y, 0.46 + bt * 0.28, 0.42 + bt * 0.24, ax, ay, hx, hy, total_rot, 0.055)

        elif group in ("HairAccL", "HairAccR"):
            isVL = group == "HairAccL"
            pivX = (self.acc_l_piv["x"] if isVL else self.acc_r_piv["x"]) * self.W
            farF = max(0.0, -ax) if isVL else max(0.0, ax)
            nearF = max(0.0, ax) if isVL else max(0.0, -ax)
            x = pivX + (x - pivX) * (1.0 - farF * 0.24 + nearF * 0.05)
            x, y = self._project_head(x, y, 0.58 + nearF * 0.12 - farF * 0.14, 0.50, ax, ay, hx, hy, total_rot, 0.055)

        elif group in ("SideHairL", "SideHairR"):
            isVL = group == "SideHairL"
            B = self.side_l_bounds if isVL else self.side_r_bounds
            pivX = (self.side_l_piv["x"] if isVL else self.side_r_piv["x"]) * self.W
            v = np.clip((y - B["y"]) / max(1.0, B["h"]), 0.0, 1.0)
            farF = max(0.0, -ax) if isVL else max(0.0, ax)
            nearF = max(0.0, ax) if isVL else max(0.0, -ax)
            lock_sx = 1.0 - farF * 0.22 + nearF * 0.04
            x = pivX + (x - pivX) * lock_sx + (1.0 if isVL else -1.0) * farF * 3.4 * self.rel * np.clip(v, 0.15, 1.0)
            dt = np.clip((v - 0.16) / 0.55, 0.0, 1.0)
            x, y = self._project_head(x, y, 0.46 + dt * (0.20 + nearF * 0.10 - farF * 0.14), 0.42 + dt * 0.22, ax, ay, hx, hy, total_rot, 0.055)

        elif group in ("ChestHairL", "ChestHairR"):
            isVL = group == "ChestHairL"
            B = self.chest_l_bounds if isVL else self.chest_r_bounds
            v = np.clip((y - B["y"]) / max(1.0, B["h"]), 0.0, 1.0)
            hx2, hy2 = self._project_head(x, y, 0.46 + v * 0.18, 0.42 + v * 0.16, ax, ay, hx, hy, total_rot, 0.055)
            bx2, by2 = x + ax * 8.0 * self.rel, y - ay * 3.0 * self.rel
            blend = np.power(np.clip((v - 0.28) / 0.72, 0.0, 1.0), 1.25) * 0.72
            x = hx2 * (1.0 - blend) + bx2 * blend
            y = hy2 * (1.0 - blend) + by2 * blend

        elif group == "BackHair":
            B = self.back_hair_bounds
            v = np.clip((y - B["y"]) / max(1.0, B["h"]), 0.0, 1.0)
            gravT = np.power(np.clip((v - 0.14) / 0.86, 0.0, 1.0), 1.15)
            lx = (x - self.headPivotX + ax * 14.5 * self.rel * (-0.36 * (1.0 - gravT * 0.55))) * (1.0 - abs(ax) * 0.04)
            ly = y - self.headPivotY - ay * 9.8 * self.rel * (-0.24 * (1.0 - gravT * 0.60))
            eff_rot = total_rot * (1.0 - gravT * 0.90)
            c, s = np.cos(eff_rot), np.sin(eff_rot)
            rx = lx * c - ly * s
            ry = lx * s + ly * c
            grav_slide = math.sin(total_rot) * 12.0 * self.rel * gravT
            x = hx + rx + grav_slide
            y = hy + ry

        elif group in ("EarL", "EarR"):
            isVL = group == "EarL"
            pivX = (self.ear_l_piv["x"] if isVL else self.ear_r_piv["x"]) * self.W
            nearF = max(0.0, ax) if isVL else max(0.0, -ax)
            farF = max(0.0, -ax) if isVL else max(0.0, ax)
            ear_dx = 0.18 * nearF - 0.26 * farF - 0.08 * (1.0 - nearF - farF)
            ear_sc = clamp(1.0 - farF * 0.38 + nearF * 0.08, 0.56, 1.12)
            x = pivX + (x - pivX) * ear_sc
            x, y = self._project_head(x, y, ear_dx, -0.06, ax, ay, hx, hy, total_rot, 0.05)

        elif group == "Neck":
            nzb = self.neckY + 46.0 * self.rel
            t = np.clip((nzb - y) / max(30.0, nzb - self.headPivotY), 0.0, 1.32)
            t01 = np.minimum(1.0, t)
            sm = t01 * t01 * (3.0 - 2.0 * t01)
            over = np.maximum(0.0, t - 1.0)
            lx = (x - self.neckX) * (1.0 - over * (0.12 + abs(ax) * 0.14)) + head_shift_x * sm
            ly = (y - self.neckY) * (1.0 + ay * 0.055 * t01) - ay * 1.8 * self.rel * sm
            rot = neck_head_rot * sm + az_rad * 0.34 * over
            c, s = np.cos(rot), np.sin(rot)
            x = self.neckX + lx * c - ly * s
            y = self.neckY + lx * s + ly * c

        return np.stack([x, y], axis=1)

    def eval_eye_lids(self, isVL: bool, bx: np.ndarray, open_val: float, smile_val: float):
        eb = self.eb
        ex = (eb["exVL"] if isVL else eb["exVR"]) * self.scale
        inSign = 1.0 if isVL else -1.0
        hw = eb["hw"] * self.scale
        s = np.clip(((bx - ex) / hw) * inSign, -1.45, 1.25)
        sAbs = np.minimum(1.18, np.abs(s))
        sCl = np.clip(s, -1.0, 1.0)
        wingLift = np.where(s < -0.85, np.minimum(3.4, (-0.85 - s) * 6.2) * self.scale, 0.0)
        yUpOpen = (eb["yUpOpenCenter"] + eb["yUpOpenArch"] * (1.0 - np.cos(sAbs * math.pi * 0.5))) * self.scale - wingLift
        yLoOpen = (eb["yLoOpenCenter"] - (eb["yLoOpenArch"] - 0.9 * sCl) * sCl * sCl) * self.scale
        yClosedNeutral = (eb["yClosedNeutralCenter"] - eb["yClosedNeutralDip"] * np.minimum(1.15, s * s) + 0.6 * sCl) * self.scale - wingLift * 0.62
        yClosedSmile = (eb["yClosedSmileCenter"] + eb["yClosedSmileArch"] * np.minimum(1.15, np.power(np.abs(s), 1.60))) * self.scale - wingLift * 0.85
        yClosed = yClosedNeutral * (1.0 - smile_val) + yClosedSmile * smile_val
        openT = clamp(open_val, 0.0, 1.0)
        wideT = max(0.0, open_val - 1.0)
        cornerT = min(1.0, math.pow(openT, 0.84 + smile_val * 0.28)) if openT > 0 else 0.0
        edgeMix = np.minimum(1.0, s * s) * (0.35 + smile_val * 0.15)
        blendT = openT * (1.0 - edgeMix) + cornerT * edgeMix
        wideArch = np.maximum(0.0, 1.0 - 0.72 * s * s)
        yUpper = yClosed + blendT * (yUpOpen - yClosed) - wideT * 5.2 * self.scale * wideArch
        lowerExp = 0.65 + smile_val * 0.23
        smileLiftOpen = smile_val * openT * 2.4 * self.scale * np.maximum(0.0, 1.0 - 0.75 * s * s)
        yLower = yClosed + (math.pow(openT, lowerExp) if openT > 0 else 0.0) * (yLoOpen - yClosed) - smileLiftOpen
        return yUpOpen, yLoOpen, yUpper, yLower, openT

    def eval_own_part(self, role: str, bounds: dict, pivot: dict, base_pts: np.ndarray, uv_local: np.ndarray, p: dict):
        bx = base_pts[:, 0]
        by = base_pts[:, 1]
        u = uv_local[:, 0]
        v = uv_local[:, 1]
        x = bx.copy()
        y = by.copy()
        op = 1.0

        if role in ("eye_vl_sclera", "eye_vr_sclera"):
            isVL = role == "eye_vl_sclera"
            ov = p["ParamEyeLOpen"] if isVL else p["ParamEyeROpen"]
            sv = p["ParamEyeLSmile"] if isVL else p["ParamEyeRSmile"]
            yUO, yLO, yUp, yLo, oT = self.eval_eye_lids(isVL, bx, ov, sv)
            span = np.maximum(2.0 * self.scale, yLO - yUO)
            f = np.clip((by - yUO) / span, -0.05, 1.05)
            yTopS = yUp + (1.0 - oT) * 1.1 * self.scale
            yBotS = np.maximum(yTopS, yLo - (1.0 - oT) * 0.6 * self.scale)
            y = yTopS + f * (yBotS - yTopS)
            op = clamp((oT - 0.012) / 0.032, 0.0, 1.0)

        elif role in ("eye_vl_iris", "eye_vr_iris", "eye_vl_hi_main", "eye_vr_hi_main", "eye_vl_hi_sub", "eye_vr_hi_sub", "eye_vl_starry", "eye_vr_starry"):
            isVL = "_vl_" in role
            ov = p["ParamEyeLOpen"] if isVL else p["ParamEyeROpen"]
            sv = p["ParamEyeLSmile"] if isVL else p["ParamEyeRSmile"]
            oT = clamp(ov, 0.0, 1.0)
            gx_in, gy_in = clamp(p["ParamEyeBallX"], -1.0, 1.0), clamp(p["ParamEyeBallY"], -1.0, 1.0)
            mag = math.hypot(gx_in, gy_in)
            if mag > 1.0:
                gx_in, gy_in = gx_in / mag, gy_in / mag
            toward_in = (gx_in > 0) if isVL else (gx_in < 0)
            gx = gx_in * (2.60 if toward_in else 3.20) * self.rel
            gy = -gy_in * (1.35 if gy_in > 0 else 1.70) * self.rel
            lid_settle = (1.0 - oT) * (1.0 - sv) * 2.2 * self.rel - sv * (0.8 + (1.0 - oT) * 2.4) * self.rel
            cx = bounds["x"] + bounds["w"] * 0.5
            cy = bounds["y"] + bounds["h"] * 0.5
            sc = (1.0 - (ov - 1.02) * 0.16) if (ov > 1.02 and ("iris" in role or "starry" in role)) else 1.0
            if "starry" in role:
                sc *= 0.88
            x = cx + (x - cx) * sc + gx
            y = cy + (y - cy) * sc + gy + lid_settle
            op = clamp((oT - 0.012) / 0.032, 0.0, 1.0)
            if "starry" in role:
                op *= clamp(p["ParamEyeStarry"], 0.0, 1.0) * 0.78

        elif role in ("eye_vl_lashes_upper", "eye_vr_lashes_upper"):
            isVL = role == "eye_vl_lashes_upper"
            ov = p["ParamEyeLOpen"] if isVL else p["ParamEyeROpen"]
            sv = p["ParamEyeLSmile"] if isVL else p["ParamEyeRSmile"]
            yUO, yLO, yUp, yLo, oT = self.eval_eye_lids(isVL, bx, ov, sv)
            y = yUp + (by - yUO) * (0.84 + 0.16 * oT)

        elif role in ("eye_vl_lashes_side", "eye_vr_lashes_side"):
            isVL = role == "eye_vl_lashes_side"
            ov = p["ParamEyeLOpen"] if isVL else p["ParamEyeROpen"]
            sv = p["ParamEyeLSmile"] if isVL else p["ParamEyeRSmile"]
            yUO, yLO, yUp, yLo, oT = self.eval_eye_lids(isVL, bx, ov, sv)
            topO, botO = self.eb["sideTop"] * self.scale, self.eb["sideBot"] * self.scale
            f = np.clip((by - topO) / max(1.0, botO - topO), 0.0, 1.0)
            yTop = yUp + 0.6 * self.scale
            yBot = np.maximum(yTop, yLo - 0.4 * self.scale)
            y = yTop + f * (yBot - yTop)
            op = clamp((oT - 0.05) / 0.18, 0.0, 1.0)

        elif role in ("eye_vl_lashes_lower", "eye_vr_lashes_lower"):
            isVL = role == "eye_vl_lashes_lower"
            ov = p["ParamEyeLOpen"] if isVL else p["ParamEyeROpen"]
            sv = p["ParamEyeLSmile"] if isVL else p["ParamEyeRSmile"]
            yUO, yLO, yUp, yLo, oT = self.eval_eye_lids(isVL, bx, ov, sv)
            y = by + (yLo - yLO)
            op = clamp((oT - 0.02) / 0.12, 0.0, 1.0)

        elif role in ("eye_vl_crease", "eye_vr_crease"):
            isVL = role == "eye_vl_crease"
            ov = p["ParamEyeLOpen"] if isVL else p["ParamEyeROpen"]
            sv = p["ParamEyeLSmile"] if isVL else p["ParamEyeRSmile"]
            yUO, yLO, yUp, yLo, oT = self.eval_eye_lids(isVL, bx, ov, sv)
            y = by + (yUp - yUO) * 0.78
            op = 0.28 + 0.72 * oT

        elif role in ("eye_vl_tears", "eye_vr_tears"):
            isVL = role == "eye_vl_tears"
            ov = p["ParamEyeLOpen"] if isVL else p["ParamEyeROpen"]
            sv = p["ParamEyeLSmile"] if isVL else p["ParamEyeRSmile"]
            yUO, yLO, yUp, yLo, oT = self.eval_eye_lids(isVL, bx, ov, sv)
            y = by + (yLo - yLO) * 0.75
            op = clamp(p["ParamEyeTears"], 0.0, 1.0) * (0.28 + 0.72 * oT) * 0.78

        elif role in ("brow_vl", "brow_vr", "brow_vl_through", "brow_vr_through"):
            isVL = "vl" in role
            by_val = p["ParamBrowLY"] if isVL else p["ParamBrowRY"]
            ba_val = p["ParamBrowLAngle"] if isVL else p["ParamBrowRAngle"]
            cx = bounds["x"] + bounds["w"] * 0.5
            cy = bounds["y"] + bounds["h"] * 0.5
            tilt_rad = -ba_val * 0.17 * (1.0 if isVL else -1.0)
            x, y = rotate_2d(x, y, cx, cy, tilt_rad)
            outerT = (1.0 - u) if isVL else u
            if ba_val > 0.2:
                y = y - (ba_val - 0.2) * 2.2 * self.rel * outerT
            y = y - by_val * 7.8 * self.rel
            if role.endswith("_through"):
                op = 0.48

        elif role.startswith("mouth_"):
            m_open = clamp(p["ParamMouthOpenY"], 0.0, 1.0)
            m_form = clamp(p["ParamMouthForm"], -1.0, 1.0)
            m_var = int(round(p["ParamMouthVariant"]))
            active = "mouth_closed_smile"
            cross_e = cross_a = 0.0
            if m_var == 4:
                active = "mouth_open_wavy"
            elif m_var == 3:
                active = "mouth_closed_cat"
            elif m_var == 2:
                active = "mouth_open_u"
            elif m_var == 1:
                active = "mouth_open_o"
            else:
                if m_open < 0.08:
                    active = "mouth_closed_pout" if m_form <= -0.45 else "mouth_closed_smile"
                elif m_form >= 0.72 and m_open < 0.48:
                    active = "mouth_open_i"
                elif m_open < 0.58:
                    active = "mouth_open_e"
                elif m_open < 0.63:
                    active = "__ea__"
                    t_ea = (m_open - 0.58) / 0.05
                    cross_e, cross_a = 1.0 - t_ea, t_ea
                else:
                    active = "mouth_open_a"

            if active == "__ea__":
                op = cross_e if role == "mouth_open_e" else (cross_a if role == "mouth_open_a" else 0.0)
            else:
                op = 1.0 if role == active else 0.0

            cx = bounds["x"] + bounds["w"] * 0.5
            if role in ("mouth_closed_smile", "mouth_closed_cat", "mouth_closed_pout"):
                cy = bounds["y"] + bounds["h"] * 0.46
                refF = -0.75 if role == "mouth_closed_pout" else (0.60 if role == "mouth_closed_cat" else 0.30)
                dF = clamp(m_form - refF, -0.8, 0.8)
                sx = clamp((0.98 if role == "mouth_closed_pout" else 1.0) + dF * 0.09, 0.82, 1.10)
                cc = eval_bezier_1d(u, 1.0, -0.35, -0.35, 1.0)
                x = cx + (x - cx) * sx
                y = cy + (y - cy) * (1.0 + min(0.08, m_open) * 1.5) - dF * (2.2 if role == "mouth_closed_smile" else 1.0) * self.rel * cc
            else:
                cy = bounds["y"] + bounds["h"] * 0.14
                if role == "mouth_open_e":
                    t = clamp((m_open - 0.08) / 0.50, 0.0, 1.0)
                    sy = 0.16 + math.pow(t, 0.85) * 0.84
                    sx = 0.82 + 0.16 * math.pow(t, 0.65)
                elif role == "mouth_open_a":
                    sy = clamp(0.86 + (m_open - 0.58) * 0.52, 0.80, 1.08)
                    sx = 0.975 + clamp((m_open - 0.58) * 0.13, 0.0, 0.055)
                elif role == "mouth_open_i":
                    t = clamp((m_open - 0.08) / 0.30, 0.0, 1.0)
                    sy = 0.46 + math.pow(t, 0.85) * 0.58
                    sx = 0.96
                elif role == "mouth_open_o":
                    t = clamp((m_open - 0.08) / 0.66, 0.0, 1.0)
                    sy = 0.48 + math.pow(t, 0.82) * 0.54
                    sx = 0.90 + 0.10 * t
                elif role == "mouth_open_u":
                    sy, sx, cy = 0.84, 0.90, bounds["y"] + bounds["h"] * 0.22
                else:
                    sy, sx, cy = 0.86, 0.86, bounds["y"] + bounds["h"] * 0.22
                x = cx + (x - cx) * sx
                y = cy + (y - cy) * sy

        elif role == "head_base":
            puff = clamp(p["ParamCheekPuff"], 0.0, 1.0) * 6.0 * self.rel
            qX = clamp(p["ParamCheekSwayX"], -1.0, 1.0) * 2.5 * self.rel
            qY = clamp(p["ParamCheekSwayY"], -1.0, 1.0) * 2.0 * self.rel
            jaw = clamp(p["ParamMouthOpenY"], 0.0, 1.0) * 4.8 * self.rel
            dx_c = np.zeros(16)
            dy_c = np.zeros(16)
            dx_c[8] = -puff + qX
            dx_c[9] = -puff * 0.22
            dx_c[10] = puff * 0.22
            dx_c[11] = puff + qX
            dy_c[8] = puff * 0.22 + qY
            dy_c[11] = puff * 0.22 + qY
            dy_c[13] = jaw
            dy_c[14] = jaw
            wx, wy = eval_bezier_4x4(u, v, dx_c, dy_c)
            x, y = x + wx, y + wy

        elif role == "cheek_blush":
            op = clamp(p["ParamCheek"], 0.0, 1.0)

        elif role == "front_hair":
            bend = np.power(np.maximum(0.0, (v - 0.22) / 0.78), 1.65)
            hf = p["ParamHairFront"]
            hp = p["ParamHairPitch"]
            x = x + hf * 14.0 * self.rel * bend
            y = y - abs(hf) * 2.5 * self.rel * bend + hp * 2.6 * self.rel * bend

        elif role in ("hair_side_vl", "hair_side_vr"):
            sw = p["ParamHairSideL"] if role == "hair_side_vl" else p["ParamHairSideR"]
            hp = p["ParamHairPitch"]
            rp = np.power(np.clip((v - 0.14) / 0.86, 0.0, 1.0), 1.05)
            tip = np.power(v, 1.70) * rp
            x = x + sw * 28.0 * self.rel * tip
            y = y - abs(sw) * 4.5 * self.rel * tip + hp * 3.0 * self.rel * rp

        elif role in ("hair_chest_vl", "hair_chest_vr"):
            sw = p["ParamHairSideL"] if role == "hair_chest_vl" else p["ParamHairSideR"]
            hp = p["ParamHairPitch"]
            rp = np.power(np.clip((v - 0.12) / 0.88, 0.0, 1.0), 1.15)
            tip = np.power(v, 1.65) * rp
            x = x + sw * 34.0 * self.rel * tip
            y = y - abs(sw) * 5.8 * self.rel * tip + hp * 3.2 * self.rel * rp

        elif role == "back_hair":
            sw = p["ParamHairBack"]
            hp = p["ParamHairPitch"]
            dx_c = np.zeros(16)
            dy_c = np.zeros(16)
            s1, s2 = sw * 20.0 * self.rel, sw * 38.0 * self.rel
            dx_c[4:8] = s1 * 0.45
            dx_c[8:12] = s1 * 0.92
            dx_c[12:16] = s2
            dy_c[8:12] = -abs(s1) * 0.12 + hp * 2.5 * self.rel
            dy_c[12:16] = -abs(s2) * 0.18 + hp * 4.0 * self.rel
            wx, wy = eval_bezier_4x4(u, v, dx_c, dy_c)
            x, y = x + wx, y + wy

        elif role == "hair_acc_vl":
            # Camellia + crimson ribbon swings gracefully at lower tail
            sw = p["ParamHairSideL"]
            bend = np.power(np.clip((v - 0.25) / 0.75, 0.0, 1.0), 1.55)
            x = x + sw * 16.0 * self.rel * bend
            y = y - abs(sw) * 2.8 * self.rel * bend

        elif role == "chest_bow":
            sw = p["ParamSkirt"]
            bend = np.power(np.clip((v - 0.25) / 0.75, 0.0, 1.0), 1.5)
            x = x + sw * 10.0 * self.rel * bend

        elif role == "skirt":
            sw = p["ParamSkirt"]
            dx_c = np.zeros(16)
            dy_c = np.zeros(16)
            k1, k2 = sw * 16.0 * self.rel, sw * 32.0 * self.rel
            dx_c[4:8] = k1 * 0.45
            dx_c[8:12] = k1 * 0.90
            dx_c[12:16] = k2
            dy_c[12:16] = -abs(k2) * 0.15
            wx, wy = eval_bezier_4x4(u, v, dx_c, dy_c)
            x, y = x + wx, y + wy

        elif role in ("arm_vl", "arm_vr"):
            isVL = role == "arm_vl"
            outSign = 1.0 if isVL else -1.0
            armV = clamp(p["ParamArmL"] if isVL else p["ParamArmR"], -0.4, 1.0)
            px = (self.lm["shoulderVL"]["x"] if isVL else self.lm["shoulderVR"]["x"]) * self.W
            py = (self.lm["shoulderVL"]["y"] if isVL else self.lm["shoulderVR"]["y"]) * self.H
            forearmT = np.power(np.clip((v - 0.46) / 0.54, 0.0, 1.0), 1.5)
            x = x + max(0.0, armV) * 14.0 * self.rel * forearmT * (-1.0 if isVL else 1.0)
            y = y - max(0.0, armV) * 12.0 * self.rel * forearmT
            x, y = rotate_2d(x, y, px, py, armV * 0.36 * outSign)

        return np.stack([x, y], axis=1), float(op)


def role_to_head_group(role: str) -> str | None:
    if role in ("head_base", "cheek_blush"):
        return "HeadFace"
    if role.startswith("eye_vl_") or role in ("brow_vl", "brow_vl_through"):
        return "EyeSocketL"
    if role.startswith("eye_vr_") or role in ("brow_vr", "brow_vr_through"):
        return "EyeSocketR"
    if role == "nose":
        return "Nose"
    if role.startswith("mouth_"):
        return "Mouth"
    if role == "front_hair":
        return "FrontHair"
    if role == "hair_acc_vl":
        return "HairAccL"
    if role == "hair_acc_vr":
        return "HairAccR"
    if role == "hair_side_vl":
        return "SideHairL"
    if role == "hair_side_vr":
        return "SideHairR"
    if role == "hair_chest_vl":
        return "ChestHairL"
    if role == "hair_chest_vr":
        return "ChestHairR"
    if role == "back_hair":
        return "BackHair"
    if role == "ear_vl":
        return "EarL"
    if role == "ear_vr":
        return "EarR"
    if role in ("neck", "neck_shadow", "choker"):
        return "Neck"
    return None


def role_to_own_axes(role: str) -> list[str]:
    if role in ("eye_vl_sclera", "eye_vl_lashes_upper", "eye_vl_lashes_side", "eye_vl_lashes_lower", "eye_vl_crease"):
        return ["ParamEyeLOpen", "ParamEyeLSmile"]
    if role in ("eye_vr_sclera", "eye_vr_lashes_upper", "eye_vr_lashes_side", "eye_vr_lashes_lower", "eye_vr_crease"):
        return ["ParamEyeROpen", "ParamEyeRSmile"]
    if role in ("eye_vl_iris", "eye_vl_hi_main", "eye_vl_hi_sub"):
        return ["ParamEyeLOpen", "ParamEyeLSmile", "ParamEyeBallX", "ParamEyeBallY"]
    if role in ("eye_vr_iris", "eye_vr_hi_main", "eye_vr_hi_sub"):
        return ["ParamEyeROpen", "ParamEyeRSmile", "ParamEyeBallX", "ParamEyeBallY"]
    if role == "eye_vl_starry":
        return ["ParamEyeLOpen", "ParamEyeBallX", "ParamEyeBallY", "ParamEyeStarry"]
    if role == "eye_vr_starry":
        return ["ParamEyeROpen", "ParamEyeBallX", "ParamEyeBallY", "ParamEyeStarry"]
    if role == "eye_vl_tears":
        return ["ParamEyeLOpen", "ParamEyeTears"]
    if role == "eye_vr_tears":
        return ["ParamEyeROpen", "ParamEyeTears"]
    if role in ("brow_vl", "brow_vl_through"):
        return ["ParamBrowLY", "ParamBrowLAngle"]
    if role in ("brow_vr", "brow_vr_through"):
        return ["ParamBrowRY", "ParamBrowRAngle"]
    if role.startswith("mouth_"):
        return ["ParamMouthOpenY", "ParamMouthForm", "ParamMouthVariant"]
    if role == "head_base":
        return ["ParamCheekPuff", "ParamCheekSwayX", "ParamCheekSwayY", "ParamMouthOpenY"]
    if role == "cheek_blush":
        return ["ParamCheek"]
    if role == "front_hair":
        return ["ParamHairFront", "ParamHairPitch"]
    if role in ("hair_side_vl", "hair_chest_vl"):
        return ["ParamHairSideL", "ParamHairPitch"]
    if role in ("hair_side_vr", "hair_chest_vr"):
        return ["ParamHairSideR", "ParamHairPitch"]
    if role == "hair_acc_vl":
        return ["ParamHairSideL"]
    if role == "back_hair":
        return ["ParamHairBack", "ParamHairPitch"]
    if role in ("skirt", "chest_bow"):
        return ["ParamSkirt"]
    if role == "arm_vl":
        return ["ParamArmL"]
    if role == "arm_vr":
        return ["ParamArmR"]
    return []


PARAMS_DEF = [
    ("ParamAngleX", [-30.0, 0.0, 30.0], 0.0, "头部左右转 AngleX"),
    ("ParamAngleY", [-30.0, 0.0, 30.0], 0.0, "头部抬头低头 AngleY"),
    ("ParamAngleZ", [-30.0, 0.0, 30.0], 0.0, "头部可爱歪头 AngleZ"),
    ("ParamBodyAngleX", [-15.0, 0.0, 15.0], 0.0, "身体左右转 BodyX"),
    ("ParamBodyAngleY", [-10.0, 0.0, 10.0], 0.0, "身体俯仰 BodyY"),
    ("ParamBodyAngleZ", [-15.0, 0.0, 15.0], 0.0, "身体摇摆 BodyZ"),
    ("ParamBreath", [0.0, 1.0], 0.35, "呼吸起伏 Breath"),
    ("ParamEyeLOpen", [0.0, 0.08, 0.25, 0.50, 0.75, 1.0, 1.25], 1.0, "左眼开合（零跳变）"),
    ("ParamEyeROpen", [0.0, 0.08, 0.25, 0.50, 0.75, 1.0, 1.25], 1.0, "右眼开合（零跳变）"),
    ("ParamEyeLSmile", [0.0, 1.0], 0.0, "左眼笑眼 SmileL"),
    ("ParamEyeRSmile", [0.0, 1.0], 0.0, "右眼笑眼 SmileR"),
    ("ParamEyeBallX", [-1.0, 0.0, 1.0], 0.0, "眼球左右（防斜视校准）"),
    ("ParamEyeBallY", [-1.0, 0.0, 1.0], 0.0, "眼球上下（防三白眼校准）"),
    ("ParamBrowLY", [-1.0, 0.0, 1.0], 0.0, "左眉高低"),
    ("ParamBrowRY", [-1.0, 0.0, 1.0], 0.0, "右眉高低"),
    ("ParamBrowLAngle", [-1.0, 0.0, 1.0], 0.0, "左眉情绪角"),
    ("ParamBrowRAngle", [-1.0, 0.0, 1.0], 0.0, "右眉情绪角"),
    ("ParamMouthOpenY", [0.0, 0.08, 0.25, 0.58, 0.63, 1.0], 0.0, "张嘴幅度（上唇锚定）"),
    ("ParamMouthForm", [-1.0, 0.0, 1.0], 0.30, "嘴角情绪 Form"),
    ("ParamMouthVariant", [0.0, 1.0, 2.0, 3.0, 4.0], 0.0, "萌系口型切换 (0常规/1O/2U/3猫/4委屈)"),
    ("ParamCheek", [0.0, 1.0], 0.12, "樱花粉腮红 Blush"),
    ("ParamCheekPuff", [0.0, 1.0], 0.0, "傲娇圆润鼓腮"),
    ("ParamCheekSwayX", [-1.0, 0.0, 1.0], 0.0, "脸颊Q弹物理 X"),
    ("ParamCheekSwayY", [-1.0, 0.0, 1.0], 0.0, "脸颊Q弹物理 Y"),
    ("ParamEyeStarry", [0.0, 1.0], 0.0, "星芒星星眼特效"),
    ("ParamEyeTears", [0.0, 1.0], 0.0, "晶莹泪光特效"),
    ("ParamHairFront", [-1.0, 0.0, 1.0], 0.0, "前刘海物理摆动"),
    ("ParamHairSideL", [-1.0, 0.0, 1.0], 0.0, "左侧发与山茶花发饰物理"),
    ("ParamHairSideR", [-1.0, 0.0, 1.0], 0.0, "右侧发与胸发物理"),
    ("ParamHairBack", [-1.0, 0.0, 1.0], 0.0, "黑长直大后发物理"),
    ("ParamHairPitch", [-1.0, 0.0, 1.0], 0.0, "点头头发上下弹跳"),
    ("ParamSkirt", [-1.0, 0.0, 1.0], 0.0, "百褶星空纱裙与胸结物理"),
    ("ParamArmL", [-0.4, 0.0, 1.0], 0.0, "左臂优雅挥动"),
    ("ParamArmR", [-0.4, 0.0, 1.0], 0.0, "右臂优雅挥动"),
]

PARAM_KEYS = {pid: vals for pid, vals, _, _ in PARAMS_DEF}
PARAM_DEFAULTS = {pid: dft for pid, _, dft, _ in PARAMS_DEF}


def combos_of(axes: list[str]) -> list[dict]:
    if not axes:
        return [{}]
    return [dict(zip(axes, reversed(vals))) for vals in itertools.product(*[PARAM_KEYS[a] for a in reversed(axes)])]


def _eval_nd_interp(vals_table, keys_list, pvals):
    if not keys_list:
        return vals_table[0]
    n_axes = len(keys_list)
    strides = []
    st = 1
    for ks in keys_list:
        strides.append(st)
        st *= len(ks)
    brackets = []
    for ks, pv in zip(keys_list, pvals):
        if pv <= ks[0]:
            brackets.append((0, 0, 0.0))
        elif pv >= ks[-1]:
            brackets.append((len(ks) - 1, len(ks) - 1, 0.0))
        else:
            j = int(np.searchsorted(ks, pv, side="right")) - 1
            j = max(0, min(len(ks) - 2, j))
            t = (pv - ks[j]) / max(1e-9, ks[j + 1] - ks[j])
            brackets.append((j, j + 1, float(t)))
    acc = None
    for bits in range(1 << n_axes):
        w = 1.0
        idx = 0
        for a in range(n_axes):
            i0, i1, t = brackets[a]
            if (bits >> a) & 1:
                w *= t
                idx += i1 * strides[a]
            else:
                w *= (1.0 - t)
                idx += i0 * strides[a]
        if w <= 1e-12:
            continue
        term = vals_table[idx] * w
        acc = term if acc is None else (acc + term)
    return acc


def build_moli_moc3_and_packages():
    VTS_OUT.mkdir(parents=True, exist_ok=True)
    (VTS_OUT / "expressions").mkdir(parents=True, exist_ok=True)
    DEBUG_DIR.mkdir(parents=True, exist_ok=True)

    with open(STUDIO_MODEL / "rig.json", encoding="utf-8") as f:
        rig_data = json.load(f)

    W, H = int(rig_data["width"]), int(rig_data["height"])
    origin = np.array([W / 2.0, H / 2.0], dtype=float)
    rig = MoliMocRig(rig_data)

    entries = []
    for part in rig_data["parts"]:
        png_path = STUDIO_MODEL / "parts" / f"{part['id']}.png"
        rgba = np.array(Image.open(png_path).convert("RGBA"))
        cols = min(14, max(2, int(part["meshCols"])))
        rows = min(14, max(2, int(part["meshRows"])))
        if part["role"] in ("eye_vl_lashes_upper", "eye_vr_lashes_upper", "eye_vl_sclera", "eye_vr_sclera"):
            cols, rows = 14, 5
        elif part["role"] in ("eye_vl_iris", "eye_vr_iris", "eye_vl_hi_main", "eye_vr_hi_main", "eye_vl_hi_sub", "eye_vr_hi_sub"):
            cols, rows = 4, 4
        elif part["role"].startswith("mouth_"):
            cols, rows = 6, 4
        entries.append({
            "id": part["id"],
            "name": part["name"],
            "role": part["role"],
            "bounds": part["bounds"],
            "pivot": part["pivot"],
            "cols": cols,
            "rows": rows,
            "clipBy": part.get("clipBy"),
            "rgba": rgba,
        })
        if part["role"] == "head_base":
            blush_rgba = create_procedural_blush(part["bounds"], rig_data["landmarks"], W, H)
            entries.append({
                "id": "18g_cheek_blush",
                "name": "白瓷樱花粉动态腮红",
                "role": "cheek_blush",
                "bounds": part["bounds"],
                "pivot": part["pivot"],
                "cols": 8,
                "rows": 8,
                "clipBy": "18_face_base",
                "rgba": blush_rgba,
            })
        if part["role"] == "front_hair":
            for src_id, new_id, new_role, cn in [
                ("09_eyebrow_R", "09b_eyebrow_R_through", "brow_vr_through", "右眉透刘海层"),
                ("08_eyebrow_L", "08b_eyebrow_L_through", "brow_vl_through", "左眉透刘海层"),
            ]:
                src_p = next(x for x in rig_data["parts"] if x["id"] == src_id)
                entries.append({
                    "id": new_id,
                    "name": cn,
                    "role": new_role,
                    "bounds": src_p["bounds"],
                    "pivot": src_p["pivot"],
                    "cols": 6,
                    "rows": 2,
                    "clipBy": "03_hair_bangs",
                    "copy_of": src_id,
                    "rgba": None,
                })

    atlas, placed = pack_atlas(entries)
    tex_path = VTS_OUT / "texture_00.png"
    Image.fromarray(atlas, "RGBA").save(tex_path, optimize=True)
    print(f"Packed 4096x4096 dilated atlas ({len(placed)} sprites -> {len(entries)} drawables): {tex_path}")

    meshes = []
    group_members = {}
    for idx, e in enumerate(entries):
        rect = placed[e.get("copy_of") or e["id"]]
        verts, uvs, tris, uv_local = make_grid_mesh(e["bounds"], e["cols"], e["rows"], rect)
        hg = role_to_head_group(e["role"])
        if hg:
            group_members.setdefault(hg, []).append(idx)
        meshes.append({
            **e,
            "draw_order": idx,
            "verts": verts,
            "uvs": uvs,
            "tris": tris,
            "uv_local": uv_local,
            "head_group": hg,
            "own_axes": role_to_own_axes(e["role"]),
        })

    body_xs = np.linspace(-220.0, W + 220.0, 11)
    body_ys = np.linspace(-220.0, H + 220.0, 15)
    bgx, bgy = np.meshgrid(body_xs, body_ys)
    body_grid_pts = np.stack([bgx.ravel(), bgy.ravel()], axis=1)
    body_axes = ["ParamBodyAngleX", "ParamBodyAngleY", "ParamBodyAngleZ", "ParamBreath"]
    to_model = lambda pts: (pts - origin) / PPU

    body_forms = [
        to_model(rig.transform_body(body_grid_pts, p["ParamBodyAngleX"], p["ParamBodyAngleY"], p["ParamBodyAngleZ"], p["ParamBreath"]))
        for p in combos_of(body_axes)
    ]

    defs = [{
        "id": "Body",
        "parent": -1,
        "axes": body_axes,
        "rows": len(body_ys) - 1,
        "cols": len(body_xs) - 1,
        "quad": True,
        "forms": body_forms,
        "xs": body_xs,
        "ys": body_ys,
    }]

    GROUP_GRID_RES = {
        "HeadFace": (8, 10),
        "EyeSocketL": (4, 4),
        "EyeSocketR": (4, 4),
        "Nose": (2, 2),
        "Mouth": (4, 4),
        "FrontHair": (6, 6),
        "HairAccL": (4, 4),
        "HairAccR": (2, 2),
        "SideHairL": (4, 6),
        "SideHairR": (4, 6),
        "ChestHairL": (4, 6),
        "ChestHairR": (4, 6),
        "BackHair": (8, 10),
        "EarL": (2, 2),
        "EarR": (2, 2),
        "Neck": (4, 6),
    }
    head_axes = ["ParamAngleX", "ParamAngleY", "ParamAngleZ"]
    head_combos = combos_of(head_axes)
    group_def_idx = {}

    for gname, member_idxs in group_members.items():
        all_v = np.vstack([meshes[i]["verts"] for i in member_idxs])
        pad = 64.0 if "Hair" in gname else 42.0
        x0, y0 = all_v.min(axis=0) - pad
        x1, y1 = all_v.max(axis=0) + pad
        gc, gr = GROUP_GRID_RES.get(gname, (4, 4))
        gxs = np.linspace(x0, x1, gc + 1)
        gys = np.linspace(y0, y1, gr + 1)
        gx, gy = np.meshgrid(gxs, gys)
        gpts = np.stack([gx.ravel(), gy.ravel()], axis=1)
        forms = [uv_of_grid(rig.eval_head_group(gname, gpts, hp["ParamAngleX"], hp["ParamAngleY"], hp["ParamAngleZ"]), body_xs, body_ys) for hp in head_combos]
        group_def_idx[gname] = len(defs)
        defs.append({
            "id": f"Warp_{gname}",
            "parent": 0,
            "axes": head_axes,
            "rows": gr,
            "cols": gc,
            "quad": True,
            "forms": forms,
            "xs": gxs,
            "ys": gys,
        })

    pids = [pid for pid, _, _, _ in PARAMS_DEF]
    band_axes = [[]]

    def get_band(axes):
        idxs = [pids.index(a) for a in axes]
        if idxs not in band_axes:
            band_axes.append(idxs)
        return band_axes.index(idxs)

    pos_all: list[float] = []

    def align_pos():
        while len(pos_all) % 16:
            pos_all.append(0.0)
        return len(pos_all)

    wkop, wkpos = [], []
    for d in defs:
        d["band"] = get_band(d["axes"])
        d["begin"] = len(wkop)
        for form in d["forms"]:
            wkpos.append(align_pos())
            pos_all.extend(np.asarray(form, dtype=np.float64).reshape(-1).tolist())
            wkop.append(1.0)

    uv_all, idx_all, uv_begin, idx_begin, vcounts, icounts = [], [], [], [], [], []
    bands, kf_begin, kf_counts, kf_op, kf_do, kf_pos, parents = [], [], [], [], [], [], []
    flipped_count = 0

    for mm in meshes:
        uv_begin.append(len(uv_all))
        idx_begin.append(len(idx_all))
        uv_all.extend(mm["uvs"].reshape(-1).tolist())
        idx_all.extend(mm["tris"].reshape(-1).tolist())
        vcounts.append(len(mm["verts"]))
        icounts.append(int(mm["tris"].size))

        hg = mm["head_group"]
        p_def_idx = group_def_idx[hg] if hg else 0
        p_def = defs[p_def_idx]
        parents.append(p_def_idx)

        axes = mm["own_axes"]
        bands.append(get_band(axes))
        kf_begin.append(len(kf_op))
        kf_list = combos_of(axes)

        for kp in kf_list:
            full_p = {**PARAM_DEFAULTS, **kp}
            pts_px, op = rig.eval_own_part(mm["role"], mm["bounds"], mm["pivot"], mm["verts"], mm["uv_local"], full_p)
            if op > 0.05:
                t = mm["tris"]
                a, b, c = pts_px[t[:, 0]], pts_px[t[:, 1]], pts_px[t[:, 2]]
                area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
                if (area < -1e-3).any():
                    flipped_count += int((area < -1e-3).sum())
            pts_uv = uv_of_grid(pts_px, p_def["xs"], p_def["ys"])
            kf_pos.append(align_pos())
            pos_all.extend(pts_uv.reshape(-1).tolist())
            kf_op.append(float(op))
            kf_do.append(float(mm["draw_order"]))
        kf_counts.append(len(kf_list))

    id_to_idx = {m["id"]: i for i, m in enumerate(meshes)}
    mask_idx, mask_begin, mask_count = [], [], []
    for mm in meshes:
        mask_begin.append(len(mask_idx))
        cb = mm.get("clipBy")
        if cb and cb in id_to_idx:
            mask_idx.append(id_to_idx[cb])
            mask_count.append(1)
        else:
            mask_count.append(0)

    n = len(meshes)
    nd = len(defs)
    np_count = len(PARAMS_DEF)
    slot, bb = [], []
    for ax in band_axes:
        bb.append(len(slot))
        slot.extend(ax)
    keys, key_off = [], []
    for _, vals, _, _ in PARAMS_DEF:
        key_off.append(len(keys))
        keys.extend(vals)

    m = Moc3()
    m.header.version = 2
    m.canvas.pixels_per_unit = PPU
    m.canvas.origin_x, m.canvas.origin_y = float(origin[0]), float(origin[1])
    m.canvas.canvas_width, m.canvas.canvas_height = float(W), float(H)

    counts = [
        0, nd, nd, 0, n, np_count, 0, len(wkop), 0, len(kf_op), len(pos_all),
        len(slot), len(band_axes), np_count, len(keys), len(uv_all), len(idx_all),
        len(mask_idx), 1, n, 0, 0, 0,
    ]
    for k, val in enumerate(counts):
        m.counts[k] = val
    for e in SECTION_LAYOUT:
        if e.elem_type != ElemType.RUNTIME:
            m[e.name] = [("" if e.elem_type == ElemType.STR64 else 0)] * m.counts[e.count_idx]

    m["deformer.ids"] = [d["id"] for d in defs]
    m["deformer.keyform_binding_band_indices"] = [d["band"] for d in defs]
    m["deformer.visibles"] = [True] * nd
    m["deformer.enables"] = [True] * nd
    m["deformer.parent_part_indices"] = [-1] * nd
    m["deformer.parent_deformer_indices"] = [d["parent"] for d in defs]
    m["deformer.types"] = [0] * nd
    m["deformer.specific_indices"] = list(range(nd))
    m["warp_deformer.keyform_binding_band_indices"] = [d["band"] for d in defs]
    m["warp_deformer.keyform_begin_indices"] = [d["begin"] for d in defs]
    m["warp_deformer.keyform_counts"] = [len(d["forms"]) for d in defs]
    m["warp_deformer.vertex_counts"] = [(d["rows"] + 1) * (d["cols"] + 1) for d in defs]
    m["warp_deformer.rows"] = [d["rows"] for d in defs]
    m["warp_deformer.cols"] = [d["cols"] for d in defs]
    m["warp_deformer_keyform.opacities"] = wkop
    m["warp_deformer_keyform.keyform_position_begin_indices"] = wkpos

    m["art_mesh.ids"] = [mm["id"] for mm in meshes]
    m["art_mesh.keyform_binding_band_indices"] = bands
    m["art_mesh.keyform_begin_indices"] = kf_begin
    m["art_mesh.keyform_counts"] = kf_counts
    m["art_mesh.visibles"] = [True] * n
    m["art_mesh.enables"] = [True] * n
    m["art_mesh.parent_part_indices"] = [-1] * n
    m["art_mesh.parent_deformer_indices"] = parents
    m["art_mesh.texture_indices"] = [0] * n
    m["art_mesh.drawable_flags"] = [4] * n
    m["art_mesh.vertex_counts"] = vcounts
    m["art_mesh.position_index_counts"] = icounts
    m["art_mesh.uv_begin_indices"] = uv_begin
    m["art_mesh.position_index_begin_indices"] = idx_begin
    m["art_mesh.mask_begin_indices"] = mask_begin
    m["art_mesh.mask_counts"] = mask_count
    m["drawable_mask.art_mesh_indices"] = mask_idx
    m["art_mesh_keyform.opacities"] = kf_op
    m["art_mesh_keyform.draw_orders"] = kf_do
    m["art_mesh_keyform.keyform_position_begin_indices"] = kf_pos
    m["keyform_position.xys"] = pos_all
    m["uv.xys"] = uv_all
    m["position_index.indices"] = idx_all

    m["parameter.ids"] = pids
    m["parameter.min_values"] = [vals[0] for _, vals, _, _ in PARAMS_DEF]
    m["parameter.max_values"] = [vals[-1] for _, vals, _, _ in PARAMS_DEF]
    m["parameter.default_values"] = [dft for _, _, dft, _ in PARAMS_DEF]
    m["parameter.repeats"] = [False] * np_count
    m["parameter.decimal_places"] = [3] * np_count
    m["parameter.keyform_binding_begin_indices"] = list(range(np_count))
    m["parameter.keyform_binding_counts"] = [1] * np_count
    m["keyform_binding.keys_begin_indices"] = key_off
    m["keyform_binding.keys_counts"] = [len(vals) for _, vals, _, _ in PARAMS_DEF]
    m["keys.values"] = keys
    m["keyform_binding_index.indices"] = slot
    m["keyform_binding_band.begin_indices"] = bb
    m["keyform_binding_band.counts"] = [len(a) for a in band_axes]

    m["draw_order_group.object_begin_indices"] = [0]
    m["draw_order_group.object_counts"] = [n]
    m["draw_order_group.object_total_counts"] = [n]
    m["draw_order_group.min_draw_orders"] = [0]
    m["draw_order_group.max_draw_orders"] = [n - 1]
    m["draw_order_group_object.types"] = [0] * n
    m["draw_order_group_object.indices"] = list(range(n))
    m["draw_order_group_object.group_indices"] = [-1] * n
    m[ADDITIONAL_V303.name] = [bool(d["quad"]) for d in defs]

    nb = len(band_axes)
    assert len(bb) == nb and max(bands + [d["band"] for d in defs]) < nb
    kc = {pid: len(vals) for pid, vals, _, _ in PARAMS_DEF}
    for ax, cnt in zip([band_axes[b] for b in bands] + [band_axes[d["band"]] for d in defs],
                       kf_counts + [len(d["forms"]) for d in defs]):
        assert int(np.prod([kc[pids[a]] for a in ax])) == cnt
    ends = [kf_pos[b + k] + 2 * vcounts[j] for j, (b, cnt) in enumerate(zip(kf_begin, kf_counts)) for k in range(cnt)]
    ends += [wkpos[d["begin"] + k] + 2 * (d["rows"] + 1) * (d["cols"] + 1) for d in defs for k in range(len(d["forms"]))]
    assert max(ends) <= len(pos_all)
    assert max(kf_do) <= n - 1 and min(kf_do) >= 0

    moc_path = VTS_OUT / "moli_xingye.moc3"
    m.to_file(moc_path)
    moc_mb = moc_path.stat().st_size / 1e6
    print(f"Compiled NATIVE Cubism v3.03 MOC3: {moc_path} ({moc_mb:.2f} MB) | {nd} warps, {n} meshes, {len(kf_op)} keyforms, flipped_tris={flipped_count}")
    assert flipped_count == 0, f"Flipped triangles detected: {flipped_count}"

    # Write icon.png (512x512 face portrait crop)
    master_im = Image.open(STUDIO_MODEL / "master.png").convert("RGBA")
    bg_icon = Image.new("RGBA", (512, 512), (18, 16, 36, 255))
    face_crop = master_im.crop((236, 26, 596, 386)).resize((512, 512), Image.LANCZOS)
    bg_icon.alpha_composite(face_crop)
    bg_icon.convert("RGB").save(VTS_OUT / "icon.png", optimize=True)

    # Copy 53-layer PSD into package too
    psd_src = EXPORTS_DIR / "moli_xingye_live2d_pro_53layers.psd"
    if psd_src.exists():
        shutil.copy2(psd_src, VTS_OUT / "moli_xingye_live2d_cubism_pro.psd")

    write_moli_manifests(VTS_OUT, meshes)
    verify_moli_roundtrip(moc_path, tex_path, DEBUG_DIR / "_moc3_binary_verify.png")
    build_moli_standalone_and_zips()


def write_moli_manifests(out_dir: Path, meshes: list[dict]):
    exp_defs = [
        ("neutral", "默认微笑", "F1", [
            ("ParamEyeLOpen", 1.0), ("ParamEyeROpen", 1.0), ("ParamEyeLSmile", 0.0), ("ParamEyeRSmile", 0.0),
            ("ParamMouthOpenY", 0.0), ("ParamMouthForm", 0.30), ("ParamMouthVariant", 0.0),
            ("ParamCheek", 0.12), ("ParamCheekPuff", 0.0), ("ParamEyeStarry", 0.0), ("ParamEyeTears", 0.0),
        ]),
        ("happy", "开心眯眼笑", "F2", [
            ("ParamEyeLOpen", 0.0), ("ParamEyeROpen", 0.0), ("ParamEyeLSmile", 1.0), ("ParamEyeRSmile", 1.0),
            ("ParamBrowLY", 0.42), ("ParamBrowRY", 0.42), ("ParamMouthOpenY", 0.80), ("ParamMouthForm", 0.85),
            ("ParamMouthVariant", 0.0), ("ParamCheek", 0.60),
        ]),
        ("wink", "俏皮 Wink", "F3", [
            ("ParamEyeLOpen", 0.0), ("ParamEyeROpen", 1.05), ("ParamEyeLSmile", 1.0), ("ParamEyeRSmile", 0.25),
            ("ParamMouthOpenY", 0.34), ("ParamMouthForm", 0.90), ("ParamMouthVariant", 0.0), ("ParamCheek", 0.48),
        ]),
        ("starry", "闪耀星星眼", "F4", [
            ("ParamEyeLOpen", 1.12), ("ParamEyeROpen", 1.12), ("ParamEyeStarry", 0.90),
            ("ParamBrowLY", 0.45), ("ParamBrowRY", 0.45), ("ParamMouthOpenY", 0.80), ("ParamMouthForm", 0.80),
            ("ParamMouthVariant", 0.0), ("ParamCheek", 0.48),
        ]),
        ("shy", "害羞樱桃嘴", "F5", [
            ("ParamEyeLOpen", 0.85), ("ParamEyeROpen", 0.85), ("ParamBrowLAngle", 0.42), ("ParamBrowRAngle", 0.42),
            ("ParamMouthVariant", 2.0), ("ParamCheek", 0.85), ("ParamCheekPuff", 0.14),
        ]),
        ("surprised", "惊讶呆萌 O嘴", "F6", [
            ("ParamEyeLOpen", 1.20), ("ParamEyeROpen", 1.20), ("ParamBrowLY", 0.65), ("ParamBrowRY", 0.65),
            ("ParamMouthOpenY", 0.74), ("ParamMouthVariant", 1.0), ("ParamCheek", 0.24),
        ]),
        ("pout", "傲娇鼓腮", "F7", [
            ("ParamEyeLOpen", 0.88), ("ParamEyeROpen", 0.88), ("ParamBrowLY", -0.24), ("ParamBrowRY", -0.24),
            ("ParamBrowLAngle", -0.58), ("ParamBrowRAngle", -0.58), ("ParamMouthOpenY", 0.0), ("ParamMouthForm", -0.82),
            ("ParamMouthVariant", 0.0), ("ParamCheekPuff", 0.86), ("ParamCheek", 0.55),
        ]),
        ("teary", "委屈泪眼", "F8", [
            ("ParamEyeLOpen", 0.94), ("ParamEyeROpen", 0.94), ("ParamBrowLY", 0.24), ("ParamBrowRY", 0.24),
            ("ParamBrowLAngle", 0.56), ("ParamBrowRAngle", 0.56), ("ParamMouthVariant", 4.0),
            ("ParamEyeTears", 0.92), ("ParamCheek", 0.48),
        ]),
        ("tilt_cute", "歪头喵喵 :3", "F9", [
            ("ParamEyeLOpen", 1.02), ("ParamEyeROpen", 1.02), ("ParamEyeLSmile", 0.30), ("ParamEyeRSmile", 0.30),
            ("ParamMouthVariant", 3.0), ("ParamCheek", 0.42),
        ]),
        ("cool", "冷艳御姐", "F10", [
            ("ParamEyeLOpen", 0.78), ("ParamEyeROpen", 0.78), ("ParamBrowLY", -0.15), ("ParamBrowRY", -0.15),
            ("ParamBrowLAngle", -0.20), ("ParamBrowRAngle", -0.20), ("ParamMouthOpenY", 0.0), ("ParamMouthForm", 0.05),
            ("ParamMouthVariant", 0.0), ("ParamCheek", 0.06),
        ]),
    ]
    exp_dir = out_dir / "expressions"
    if exp_dir.exists():
        shutil.rmtree(exp_dir)
    for eid, _, _, pairs in exp_defs:
        (out_dir / f"{eid}.exp3.json").write_text(json.dumps({
            "Type": "Live2D Expression",
            "FadeInTime": 0.22,
            "FadeOutTime": 0.22,
            "Parameters": [{"Id": k, "Value": float(v), "Blend": "Overwrite"} for k, v in pairs],
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    cdi = {
        "Version": 3,
        "Parameters": [{"Id": pid, "GroupId": "", "Name": cn} for pid, _, _, cn in PARAMS_DEF],
        "ParameterGroups": [],
        "Parts": [{"Id": m["id"], "Name": m["name"]} for m in meshes],
    }
    (out_dir / "moli_xingye.cdi3.json").write_text(json.dumps(cdi, ensure_ascii=False, indent=2), encoding="utf-8")

    def phys_setting(pid, out_param, length, mobility, delay, accel, scale, inputs):
        return {
            "Id": pid,
            "Input": [{"Source": {"Target": "Parameter", "Id": i[0]}, "Weight": i[1], "Type": i[2], "Reflect": i[3] if len(i) > 3 else False} for i in inputs],
            "Output": [{"Destination": {"Target": "Parameter", "Id": out_param}, "VertexIndex": 1, "Scale": scale, "Weight": 100, "Type": "Angle", "Reflect": False}],
            "Vertices": [
                {"Position": {"X": 0.0, "Y": 0.0}, "Mobility": 1.0, "Delay": 1.0, "Acceleration": 1.0, "Radius": 0.0},
                {"Position": {"X": 0.0, "Y": float(length)}, "Mobility": mobility, "Delay": delay, "Acceleration": accel, "Radius": float(length)},
            ],
            "Normalization": {
                "Position": {"Minimum": -10.0, "Default": 0.0, "Maximum": 10.0},
                "Angle": {"Minimum": -10.0, "Default": 0.0, "Maximum": 10.0},
            },
        }

    head_in = [("ParamAngleX", 60, "X"), ("ParamAngleZ", 100, "Angle"), ("ParamBodyAngleZ", 35, "Angle")]
    body_in = [("ParamBodyAngleX", 90, "X"), ("ParamBodyAngleZ", 100, "Angle")]
    pitch_in = [("ParamAngleY", 70, "X", True)]
    cheek_x_in = [("ParamAngleX", 75, "X"), ("ParamAngleZ", 45, "Angle")]
    cheek_y_in = [("ParamAngleY", 75, "X", True)]

    sets = [
        phys_setting("HairFront", "ParamHairFront", 6.5, 0.93, 0.88, 1.2, 2.8, head_in),
        phys_setting("HairSideL", "ParamHairSideL", 7.8, 0.92, 0.85, 1.15, 3.0, head_in),
        phys_setting("HairSideR", "ParamHairSideR", 8.0, 0.92, 0.84, 1.15, 3.0, head_in),
        phys_setting("HairBack", "ParamHairBack", 9.5, 0.90, 0.82, 1.10, 3.2, head_in + [("ParamBodyAngleX", 30, "X")]),
        phys_setting("HairPitch", "ParamHairPitch", 6.0, 0.90, 0.90, 1.20, 2.8, pitch_in),
        phys_setting("Skirt", "ParamSkirt", 9.0, 0.90, 0.84, 1.15, 3.0, body_in),
        phys_setting("CheekSwayX", "ParamCheekSwayX", 5.2, 0.94, 0.90, 1.35, 2.6, cheek_x_in),
        phys_setting("CheekSwayY", "ParamCheekSwayY", 5.2, 0.94, 0.90, 1.35, 2.6, cheek_y_in),
    ]
    physics3 = {
        "Version": 3,
        "Meta": {
            "PhysicsSettingCount": len(sets),
            "TotalInputCount": sum(len(s["Input"]) for s in sets),
            "TotalOutputCount": sum(len(s["Output"]) for s in sets),
            "VertexCount": sum(len(s["Vertices"]) for s in sets),
            "Fps": 30,
            "EffectiveForces": {"Gravity": {"X": 0.0, "Y": -1.0}, "Wind": {"X": 0.0, "Y": 0.0}},
            "PhysicsDictionary": [{"Id": s["Id"], "Name": s["Id"]} for s in sets],
        },
        "PhysicsSettings": sets,
    }
    (out_dir / "moli_xingye.physics3.json").write_text(json.dumps(physics3, ensure_ascii=False, indent=2), encoding="utf-8")

    model3 = {
        "Version": 3,
        "FileReferences": {
            "Moc": "moli_xingye.moc3",
            "Textures": ["texture_00.png"],
            "Physics": "moli_xingye.physics3.json",
            "DisplayInfo": "moli_xingye.cdi3.json",
            "Expressions": [{"Name": eid, "File": f"{eid}.exp3.json"} for eid, _, _, _ in exp_defs],
        },
        "Groups": [
            {"Target": "Parameter", "Name": "EyeBlink", "Ids": ["ParamEyeLOpen", "ParamEyeROpen"]},
            {"Target": "Parameter", "Name": "LipSync", "Ids": ["ParamMouthOpenY"]},
        ],
    }
    (out_dir / "moli_xingye.model3.json").write_text(json.dumps(model3, ensure_ascii=False, indent=2), encoding="utf-8")

    vts_mappings = [
        ("FaceAngleX", -30, 30, "ParamAngleX", -30, 30, 14, False, False),
        ("FaceAngleY", -22, 22, "ParamAngleY", -30, 30, 14, False, False),
        ("FaceAngleZ", -30, 30, "ParamAngleZ", -30, 30, 22, False, False),
        ("FaceAngleX", -30, 30, "ParamBodyAngleX", -13, 13, 25, False, False),
        ("FaceAngleY", -22, 22, "ParamBodyAngleY", -8, 8, 25, False, False),
        ("FaceAngleZ", -30, 30, "ParamBodyAngleZ", -11, 11, 22, False, False),
        ("", 0, 1, "ParamBreath", 0, 1, 0, False, True),
        ("EyeOpenLeft", 0, 1, "ParamEyeROpen", 0, 1.35, 8, False, False),
        ("EyeOpenRight", 0, 1, "ParamEyeLOpen", 0, 1.35, 8, False, False),
        ("MouthSmile", 0.55, 1.0, "ParamEyeLSmile", 0, 1, 14, False, False),
        ("MouthSmile", 0.55, 1.0, "ParamEyeRSmile", 0, 1, 14, False, False),
        ("EyeRightX", -1, 1, "ParamEyeBallX", 1, -1, 12, False, False),
        ("EyeRightY", -1, 1, "ParamEyeBallY", -1, 1, 12, False, False),
        ("Brows", 0, 1, "ParamBrowLY", -0.6, 0.8, 14, False, False),
        ("Brows", 0, 1, "ParamBrowRY", -0.6, 0.8, 14, False, False),
        ("MouthOpen", 0, 1, "ParamMouthOpenY", 0, 1, 4, False, False),
        ("MouthSmile", 0, 1, "ParamMouthForm", -1, 1, 10, False, False),
        ("CheekPuff", 0, 1, "ParamCheekPuff", 0, 1, 10, False, False),
    ]
    param_settings = [{
        "Folder": "",
        "Name": out_p,
        "Input": inp,
        "InputRangeLower": float(a),
        "InputRangeUpper": float(b),
        "OutputRangeLower": float(c),
        "OutputRangeUpper": float(d),
        "ClampInput": False,
        "ClampOutput": True,
        "UseBlinking": blink,
        "UseBreathing": breath,
        "OutputLive2D": out_p,
        "Smoothing": sm,
        "Minimized": False,
    } for inp, a, b, out_p, c, d, sm, blink, breath in vts_mappings]

    hotkeys = []
    for idx, (eid, label, key, _) in enumerate(exp_defs, 1):
        hotkeys.append({
            "HotkeyID": uuid.uuid4().hex,
            "Name": label,
            "Action": "ToggleExpression",
            "File": f"{eid}.exp3.json",
            "Folder": "",
            "Position": {"X": 0.0, "Y": 0.0, "Z": 0.0, "Rotation": 0.0},
            "ColorOverlay": {"On": False, "IsStaticColor": False, "Display": -1, "WindowName": "", "IncludeLeft": False, "IncludeMid": False, "IncludeRight": False, "BaseValue": 0, "OverlayValue": 0, "Smoothing": 0, "IncludeItems": False, "StaticColor": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0}},
            "ColorScreenMultiplyPreset": {"ArtMeshMultiplyAndScreenColors": []},
            "HandGestureSettings": {"OnlyLoadIfHandInView": False, "AllowMirroredGesture": False, "DeactivateExpWhenGestureNotDetected": False, "SecondsUntilDetection": 0.5, "SecondsDetected": 0.0, "PercentDetected": 0.0},
            "LoadModelSettings": {"LoadAtCurrentPosition": True},
            "TwitchTriggers": {"Active": False, "CooldownActive": False, "CooldownSeconds": 30.0, "ResetActive": False, "HideModelSeconds": 0.0, "RestrictAllowedUsers": False, "AllowedUsers": [], "AllowSubs": False, "AllowMods": False, "AllowVIPs": False, "AllowAll": True},
            "Triggers": {"Trigger1": key, "Trigger2": "", "Trigger3": "", "ScreenButton": idx},
            "IsGlobal": True,
            "IsActive": True,
            "Minimized": False,
            "StopsOnLastFrame": False,
            "DeactivateAfterKeyUp": False,
            "OnlyResetRotation": False,
            "DeactivateAfterSeconds": False,
            "DeactivateAfterSecondsAmount": 10.0,
            "FadeSecondsAmount": 0.25,
            "OnScreenHotkeyColor": {"r": 0.85, "g": 0.32, "b": 0.48, "a": 1.0},
        })
    hotkeys.append({
        "HotkeyID": uuid.uuid4().hex,
        "Name": "清除全部表情",
        "Action": "RemoveAllExpressions",
        "File": "",
        "Folder": "",
        "Position": {"X": 0.0, "Y": 0.0, "Z": 0.0, "Rotation": 0.0},
        "ColorOverlay": {"On": False, "IsStaticColor": False, "Display": -1, "WindowName": "", "IncludeLeft": False, "IncludeMid": False, "IncludeRight": False, "BaseValue": 0, "OverlayValue": 0, "Smoothing": 0, "IncludeItems": False, "StaticColor": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0}},
        "ColorScreenMultiplyPreset": {"ArtMeshMultiplyAndScreenColors": []},
        "HandGestureSettings": {"OnlyLoadIfHandInView": False, "AllowMirroredGesture": False, "DeactivateExpWhenGestureNotDetected": False, "SecondsUntilDetection": 0.5, "SecondsDetected": 0.0, "PercentDetected": 0.0},
        "LoadModelSettings": {"LoadAtCurrentPosition": True},
        "TwitchTriggers": {"Active": False, "CooldownActive": False, "CooldownSeconds": 30.0, "ResetActive": False, "HideModelSeconds": 0.0, "RestrictAllowedUsers": False, "AllowedUsers": [], "AllowSubs": False, "AllowMods": False, "AllowVIPs": False, "AllowAll": True},
        "Triggers": {"Trigger1": "N0", "Trigger2": "", "Trigger3": "", "ScreenButton": len(exp_defs) + 1},
        "IsGlobal": True,
        "IsActive": True,
        "Minimized": False,
        "StopsOnLastFrame": False,
        "DeactivateAfterKeyUp": False,
        "OnlyResetRotation": False,
        "DeactivateAfterSeconds": False,
        "DeactivateAfterSecondsAmount": 10.0,
        "FadeSecondsAmount": 0.25,
        "OnScreenHotkeyColor": {"r": 0.85, "g": 0.32, "b": 0.48, "a": 1.0},
    })

    vtube = {
        "Version": 1,
        "Name": "墨璃星夜 · 黑长直少女 (53层Pro)",
        "ModelID": uuid.uuid4().hex,
        "FileReferences": {
            "Icon": "icon.png",
            "Model": "moli_xingye.model3.json",
            "IdleAnimation": "",
            "IdleAnimationWhenTrackingLost": "",
        },
        "SavedActiveExpressions": [],
        "ModelSaveMetadata": {"LastSavedVTubeStudioVersion": "1.29.0", "LastSavedPlatform": "Windows"},
        "SavedModelPosition": {"Position": {"x": 0.0, "y": -0.35, "z": 0.0}, "Rotation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}, "Scale": {"x": 1.0, "y": 1.0, "z": 1.0}},
        "ModelPositionMovement": {"Use": True, "X": 6, "Y": 8, "Z": 11, "SmoothingX": 10, "SmoothingY": 10, "SmoothingZ": 10},
        "ItemSettings": {"OnlyMoveWhenPinned": False, "AllowNormalHotkeyTriggers": True, "Multiplier_HeadAngleX": 1.0, "Multiplier_HeadAngleY": 1.0, "Multiplier_HeadAngleZ": 1.0, "Shift_HeadAngleX": 0.0, "Shift_HeadAngleY": 0.0, "Smoothing_HeadAngleX": 15.0, "Smoothing_HeadAngleY": 15.0, "Smoothing_HeadAngleZ": 15.0},
        "PhysicsSettings": {"Use": True, "UseLegacyPhysics": False, "Live2DPhysicsFPS": 3, "PhysicsStrength": 50, "WindStrength": 15, "DraggingPhysicsStrength": 1.0},
        "GeneralSettings": {"TimeUntilTrackingLostIdleAnimation": 0.0, "WorkshopSharingForbidden": False, "EnableExpressionSaving": False},
        "ParameterSettings": param_settings,
        "Hotkeys": hotkeys,
        "HotkeySettings": {"UseOnScreenHotkeys": True, "UseKeyboardHotkeys": True, "SendOnScreenHotkeysToPC": True, "OnScreenHotkeyAlpha": 75},
        "ArtMeshDetails": {"ArtMeshesExcludedFromPinning": [], "ArtMeshesThatDeleteItemsOnDrop": [], "ArtMeshSceneLightingMultipliers": [], "ArtMeshMultiplyAndScreenColors": []},
        "ParameterCustomization": {"ParametersExcludedFromVNetStreaming": []},
        "PhysicsCustomization": {"PhysicsExcludedFromVNetStreaming": []},
    }
    (out_dir / "moli_xingye.vtube.json").write_text(json.dumps(vtube, ensure_ascii=False, indent=2), encoding="utf-8")

    guide = """# 「墨璃星夜 · 黑长直少女」VTube Studio (VTS) 完整接入指南

本目录包含**免开 Cubism Editor 直接编译的原生 Live2D Cubism v3.03 `.moc3` 模型**（53 层精拆 + 动态腮红 + 透刘海眉 = 56 个原生渲染网格）以及 53 层 Cubism 分层源 PSD！

## 方式一：原生直导 VTube Studio（30 秒直接开播）
1. 将整个 `moli_xingye_vts_package` 文件夹复制到 VTube Studio 模型目录：
   - 在 VTS 点击左侧人物图标 → **「导入你自己的模型」** → **「打开文件夹」**，粘贴整个文件夹即可。
2. 回到 VTS 刷新，选择 **「墨璃星夜 · 黑长直少女 (53层Pro)」** 加载即可使用，内置 18 组面捕映射、物理链与 `F1–F10` 全部表情热键（`N0` 清除表情）。

## 方式二：双击离线单文件 HTML
直接双击 `moli_xingye_live2d_pro_standalone.html`（无需服务器与 VTS，Chrome/Edge 离线可玩）。

## 方式三：Cubism Editor 二次精修
将 `moli_xingye_live2d_cubism_pro.psd`（`832×1248` RGBA 53 层）拖入 Live2D Cubism Editor 即可深度编辑。
"""
    (out_dir / "VTS接入指南.md").write_text(guide, encoding="utf-8")


def verify_moli_roundtrip(moc_path: Path, tex_path: Path, out_png: Path):
    m = Moc3.from_file(moc_path)
    pids = list(m["parameter.ids"])
    W, H = int(round(m.canvas.canvas_width)), int(round(m.canvas.canvas_height))
    origin = np.array([m.canvas.origin_x, m.canvas.origin_y], dtype=float)
    ppu = float(m.canvas.pixels_per_unit)

    keys_all = list(m["keys.values"])
    kb_off = list(m["keyform_binding.keys_begin_indices"])
    kb_cnt = list(m["keyform_binding.keys_counts"])
    param_keys = [keys_all[kb_off[i]:kb_off[i] + kb_cnt[i]] for i in range(len(pids))]
    param_dfts = list(m["parameter.default_values"])

    band_bb = list(m["keyform_binding_band.begin_indices"])
    band_cnt = list(m["keyform_binding_band.counts"])
    slot = list(m["keyform_binding_index.indices"])
    bands = [slot[band_bb[i]:band_bb[i] + band_cnt[i]] for i in range(len(band_bb))]

    pos_all = np.asarray(m["keyform_position.xys"], dtype=np.float64)
    uv_all = np.asarray(m["uv.xys"], dtype=np.float64)
    idx_all = np.asarray(m["position_index.indices"], dtype=np.int32)
    mask_idx = list(m["drawable_mask.art_mesh_indices"])
    nd = len(m["deformer.ids"])
    nm = len(m["art_mesh.ids"])
    print(f"Round-trip Moc3.from_file() OK: version={m.header.version}, canvas={W}x{H}, params={len(pids)}, deformers={nd}, meshes={nm}")

    tex = np.asarray(Image.open(tex_path).convert("RGBA"), dtype=np.float32) / 255.0

    def eval_scene(overrides: dict):
        pvals = {pids[i]: param_dfts[i] for i in range(len(pids))}
        pvals.update(overrides)
        warp_grids = [None] * nd
        for di in range(nd):
            b_idxs = bands[m["warp_deformer.keyform_binding_band_indices"][di]]
            ks_list = [param_keys[a] for a in b_idxs]
            pv_list = [pvals[pids[a]] for a in b_idxs]
            beg = m["warp_deformer.keyform_begin_indices"][di]
            cnt = m["warp_deformer.keyform_counts"][di]
            vc = m["warp_deformer.vertex_counts"][di]
            forms = [pos_all[m["warp_deformer_keyform.keyform_position_begin_indices"][beg + k]:m["warp_deformer_keyform.keyform_position_begin_indices"][beg + k] + 2 * vc].reshape(vc, 2) for k in range(cnt)]
            g = _eval_nd_interp(forms, ks_list, pv_list)
            parent = m["deformer.parent_deformer_indices"][di]
            if parent >= 0:
                g = warp_apply_quad(warp_grids[parent], m["warp_deformer.rows"][parent], m["warp_deformer.cols"][parent], g)
            else:
                g = g * ppu + origin
            warp_grids[di] = g

        draw_list = []
        for mi in range(nm):
            b_idxs = bands[m["art_mesh.keyform_binding_band_indices"][mi]]
            ks_list = [param_keys[a] for a in b_idxs]
            pv_list = [pvals[pids[a]] for a in b_idxs]
            beg = m["art_mesh.keyform_begin_indices"][mi]
            cnt = m["art_mesh.keyform_counts"][mi]
            vc = m["art_mesh.vertex_counts"][mi]
            forms_p = [pos_all[m["art_mesh_keyform.keyform_position_begin_indices"][beg + k]:m["art_mesh_keyform.keyform_position_begin_indices"][beg + k] + 2 * vc].reshape(vc, 2) for k in range(cnt)]
            forms_o = [float(m["art_mesh_keyform.opacities"][beg + k]) for k in range(cnt)]
            op = float(_eval_nd_interp(forms_o, ks_list, pv_list))
            pts_uv = _eval_nd_interp(forms_p, ks_list, pv_list)
            parent = m["art_mesh.parent_deformer_indices"][mi]
            pts_px = warp_apply_quad(warp_grids[parent], m["warp_deformer.rows"][parent], m["warp_deformer.cols"][parent], pts_uv)
            ub = m["art_mesh.uv_begin_indices"][mi]
            uvs = uv_all[ub:ub + 2 * vc].reshape(vc, 2)
            ib = m["art_mesh.position_index_begin_indices"][mi]
            ic = m["art_mesh.position_index_counts"][mi]
            tris = idx_all[ib:ib + ic].reshape(-1, 3)
            mb = m["art_mesh.mask_begin_indices"][mi]
            mc = m["art_mesh.mask_counts"][mi]
            masks = mask_idx[mb:mb + mc]
            draw_list.append((mi, float(m["art_mesh_keyform.draw_orders"][beg]), op, pts_px, uvs, tris, masks))
        return draw_list

    def raster_face_crop(overrides: dict, crop_box=(205, 25, 625, 470), out_sz=(360, 384)):
        draw_list = eval_scene(overrides)
        by_mi = {it[0]: it for it in draw_list}
        cx0, cy0, cx1, cy1 = crop_box
        scale = out_sz[0] / (cx1 - cx0)
        ow, oh = out_sz
        canvas = np.zeros((oh, ow, 4), dtype=np.float32)
        canvas[:, :, :3] = np.array([22 / 255.0, 18 / 255.0, 36 / 255.0], dtype=np.float32)
        canvas[:, :, 3] = 1.0
        th, tw = tex.shape[:2]

        def draw_tris(target, pts_s, uvs, tris, alpha_only=False):
            covered = np.zeros((oh, ow), dtype=bool)
            for tri in tris:
                a, b, c = pts_s[tri]
                ua, ub, uc = uvs[tri]
                x0 = max(0, int(math.floor(min(a[0], b[0], c[0]))))
                x1 = min(ow, int(math.ceil(max(a[0], b[0], c[0]))) + 1)
                y0 = max(0, int(math.floor(min(a[1], b[1], c[1]))))
                y1 = min(oh, int(math.ceil(max(a[1], b[1], c[1]))) + 1)
                if x1 <= x0 or y1 <= y0:
                    continue
                v0, v1 = b - a, c - a
                den = v0[0] * v1[1] - v1[0] * v0[1]
                if abs(den) < 1e-9:
                    continue
                xs, ys = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
                dx, dy = xs - a[0], ys - a[1]
                w1 = (dx * v1[1] - v1[0] * dy) / den
                w2 = (v0[0] * dy - dx * v0[1]) / den
                w0 = 1.0 - w1 - w2
                inside = (w0 >= -1e-5) & (w1 >= -1e-5) & (w2 >= -1e-5) & (~covered[y0:y1, x0:x1])
                if not inside.any():
                    continue
                covered[y0:y1, x0:x1] |= inside
                u_px = np.clip((w0 * ua[0] + w1 * ub[0] + w2 * uc[0]) * tw - 0.5, 0, tw - 1.001)
                v_px = np.clip((w0 * ua[1] + w1 * ub[1] + w2 * uc[1]) * th - 0.5, 0, th - 1.001)
                u0i, v0i = u_px.astype(np.int32), v_px.astype(np.int32)
                fu, fv = (u_px - u0i)[..., None], (v_px - v0i)[..., None]
                src = (tex[v0i, u0i] * (1 - fu) * (1 - fv) + tex[v0i, u0i + 1] * fu * (1 - fv)
                       + tex[v0i + 1, u0i] * (1 - fu) * fv + tex[v0i + 1, u0i + 1] * fu * fv)
                sa = src[..., 3] * inside
                if alpha_only:
                    target[y0:y1, x0:x1] = np.maximum(target[y0:y1, x0:x1], sa)
                else:
                    target[y0:y1, x0:x1, :3] = np.where(inside[..., None], src[..., :3], target[y0:y1, x0:x1, :3])
                    target[y0:y1, x0:x1, 3] = np.where(inside, sa, target[y0:y1, x0:x1, 3])

        for mi, _, op, pts_px, uvs, tris, masks in sorted(draw_list, key=lambda x: x[1]):
            if op <= 0.005:
                continue
            pts_s = (pts_px - np.array([cx0, cy0])) * scale
            if pts_s[:, 0].max() < 0 or pts_s[:, 0].min() > ow or pts_s[:, 1].max() < 0 or pts_s[:, 1].min() > oh:
                continue
            layer = np.zeros((oh, ow, 4), dtype=np.float32)
            draw_tris(layer, pts_s, uvs, tris, alpha_only=False)
            if masks:
                mask_a = np.zeros((oh, ow), dtype=np.float32)
                for m_idx in masks:
                    _, _, mop, mpts, muvs, mtris, _ = by_mi[m_idx]
                    if mop > 0.01:
                        draw_tris(mask_a, (mpts - np.array([cx0, cy0])) * scale, muvs, mtris, alpha_only=True)
                layer[:, :, 3] *= mask_a
            al = (layer[:, :, 3] * op)[..., None]
            canvas[:, :, :3] = layer[:, :, :3] * al + canvas[:, :, :3] * (1.0 - al)
        return Image.fromarray(np.clip(canvas[:, :, :3] * 255.0, 0, 255).astype(np.uint8), "RGB")

    poses = [
        ("1. MOC3 Binary: Neutral Rest", {}),
        ("2. MOC3 Binary: Turn Left (-30X)", {"ParamAngleX": -30.0, "ParamBodyAngleX": -10.0, "ParamEyeBallX": -0.7}),
        ("3. MOC3 Binary: Turn Right (+30X)", {"ParamAngleX": 30.0, "ParamBodyAngleX": 10.0, "ParamEyeBallX": 0.7}),
        ("4. MOC3 Binary: Zero-Pop Closed Blink", {"ParamEyeLOpen": 0.0, "ParamEyeROpen": 0.0}),
        ("5. MOC3 Binary: Happy Smile + Open A + Blush", {"ParamEyeLOpen": 0.0, "ParamEyeROpen": 0.0, "ParamEyeLSmile": 1.0, "ParamEyeRSmile": 1.0, "ParamMouthOpenY": 0.85, "ParamMouthForm": 0.85, "ParamCheek": 0.8}),
        ("6. MOC3 Binary: Tilt +24Z + Hair Physics + Cat :3", {"ParamAngleZ": 24.0, "ParamAngleX": 12.0, "ParamMouthVariant": 3.0, "ParamHairSideL": -0.75, "ParamHairSideR": -0.75, "ParamHairBack": -0.7, "ParamCheek": 0.5}),
    ]
    tw, th = 360, 384
    pad = 8
    grid = Image.new("RGB", (3 * (tw + pad) + pad, 2 * (th + 24 + pad) + 34), (16, 12, 28))
    draw = ImageDraw.Draw(grid)
    draw.text((12, 10), "NATIVE CUBISM v3.03 moli_xingye.moc3 BINARY ROUND-TRIP RENDER VERIFICATION (56 DRAWABLES)", fill=(255, 195, 225))
    for i, (label, ov) in enumerate(poses):
        im = raster_face_crop(ov, (205, 25, 625, 470), (tw, th))
        r, c = divmod(i, 3)
        x0 = pad + c * (tw + pad)
        y0 = 34 + r * (th + 24 + pad)
        grid.paste(im, (x0, y0 + 22))
        draw.text((x0 + 4, y0 + 4), label, fill=(245, 235, 255))
    grid.save(out_png)
    print(f"Saved MOC3 round-trip binary render sheet: {out_png}")


def build_moli_standalone_and_zips():
    # Build standalone file:// HTML for Moli Xingye too
    html = (STUDIO_DIR / "index.html").read_text(encoding="utf-8")
    assets = {}
    for p in sorted((STUDIO_MODEL / "parts").glob("*.png")):
        rel = f"./model/parts/{p.name}"
        assets[rel] = "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
    master_p = STUDIO_MODEL / "master.png"
    if master_p.exists():
        assets["./model/master.png"] = "data:image/png;base64," + base64.b64encode(master_p.read_bytes()).decode("ascii")

    inline_assets_js = (
        f"<script>window.__INLINE_ASSETS__ = {json.dumps(assets, ensure_ascii=False)};</script>"
    )
    rig_js = (STUDIO_MODEL / "rig_data.js").read_text(encoding="utf-8")
    patch_rig_js = (
        "\n;(function(){ if(!window.__INLINE_ASSETS__||!window.LIVE2D_RIG_DATA) return; "
        "for (const p of window.LIVE2D_RIG_DATA.parts){ if (window.__INLINE_ASSETS__[p.imageUrl]) p.imageUrl = window.__INLINE_ASSETS__[p.imageUrl]; } "
        "})();"
    )
    phys_js = (STUDIO_DIR / "engine" / "physics.js").read_text(encoding="utf-8")
    rend_js = (STUDIO_DIR / "engine" / "webgl2_renderer.js").read_text(encoding="utf-8")
    rend_js = rend_js.replace(
        "img.src = attempt === 0 ? part.imageUrl : `${part.imageUrl}?r=${attempt}`;",
        "img.src = (part.imageUrl.startsWith('data:') || attempt === 0) ? part.imageUrl : `${part.imageUrl}?r=${attempt}`;",
    )
    exp_js = (STUDIO_DIR / "engine" / "expressions.js").read_text(encoding="utf-8")
    app_js = (STUDIO_DIR / "engine" / "app.js").read_text(encoding="utf-8")

    # Also inline master.png download button link
    if "./model/master.png" in assets:
        html = html.replace('href="model/master.png"', f'href="{assets["./model/master.png"]}"')
        html = html.replace('data-src="model/master.png"', f'data-src="{assets["./model/master.png"]}"')

    repls = [
        ('<script src="./model/rig_data.js"></script>', inline_assets_js + "\n<script>\n" + rig_js + patch_rig_js + "\n</script>"),
        ('<script src="./engine/physics.js"></script>', "<script>\n" + phys_js + "\n</script>"),
        ('<script src="./engine/webgl2_renderer.js"></script>', "<script>\n" + rend_js + "\n</script>"),
        ('<script src="./engine/expressions.js"></script>', "<script>\n" + exp_js + "\n</script>"),
        ('<script src="./engine/app.js"></script>', "<script>\n" + app_js + "\n</script>"),
    ]
    for old, new in repls:
        if old in html:
            html = html.replace(old, new)
    standalone_path = EXPORTS_DIR / "moli_xingye_live2d_pro_standalone.html"
    standalone_path.write_text(html, encoding="utf-8")
    print(f"Saved standalone HTML: {standalone_path} ({standalone_path.stat().st_size / 1e6:.2f} MB)")

    # Build lean VTS-ready zip (no PSD) and full zip (with PSD)
    ready_zip = EXPORTS_DIR / "moli_xingye_vts_model_ready.zip"
    full_zip = EXPORTS_DIR / "moli_xingye_vts_full_with_psd.zip"
    with zipfile.ZipFile(ready_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zr, \
         zipfile.ZipFile(full_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(VTS_OUT.rglob("*")):
            if p.is_dir():
                continue
            arc = Path("moli_xingye_vts_package") / p.relative_to(VTS_OUT)
            zf.write(p, arc.as_posix())
            if p.suffix.lower() != ".psd":
                zr.write(p, arc.as_posix())
    print(f"Zipped: {ready_zip.name} ({ready_zip.stat().st_size / 1e6:.2f} MB), {full_zip.name} ({full_zip.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    build_moli_moc3_and_packages()
