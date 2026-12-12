#!/usr/bin/env python3
"""Fast column-major 4x4 matrix math & 2D/3D collision helpers for Mali-G31 GLES2."""

import ctypes
import math

Mat4 = ctypes.c_float * 16


def mat4_perspective(fov_deg: float, aspect: float, near: float, far: float, out: Mat4):
    f = 1.0 / math.tan(math.radians(fov_deg) * 0.5)
    nf = 1.0 / (near - far)
    out[0]  = f / aspect; out[1]  = 0.0; out[2]  = 0.0;                   out[3]  = 0.0
    out[4]  = 0.0;        out[5]  = f;   out[6]  = 0.0;                   out[7]  = 0.0
    out[8]  = 0.0;        out[9]  = 0.0; out[10] = (far + near) * nf;     out[11] = -1.0
    out[12] = 0.0;        out[13] = 0.0; out[14] = (2.0 * far * near) * nf; out[15] = 0.0


def mat4_look_at(ex: float, ey: float, ez: float,
                 tx: float, ty: float, tz: float, out: Mat4):
    fx, fy, fz = tx - ex, ty - ey, tz - ez
    fl = math.sqrt(fx * fx + fy * fy + fz * fz) or 1.0
    fx /= fl; fy /= fl; fz /= fl

    # side = normalize(forward x up(0,1,0)) = (-fz, 0, fx)
    sx, sy, sz = -fz, 0.0, fx
    sl = math.sqrt(sx * sx + sz * sz) or 1.0
    sx /= sl; sz /= sl

    # up = side x forward
    ux = sy * fz - sz * fy
    uy = sz * fx - sx * fz
    uz = sx * fy - sy * fx

    out[0]  = sx;  out[1]  = ux;  out[2]  = -fx; out[3]  = 0.0
    out[4]  = sy;  out[5]  = uy;  out[6]  = -fy; out[7]  = 0.0
    out[8]  = sz;  out[9]  = uz;  out[10] = -fz; out[11] = 0.0
    out[12] = -(sx * ex + sy * ey + sz * ez)
    out[13] = -(ux * ex + uy * ey + uz * ez)
    out[14] =  (fx * ex + fy * ey + fz * ez)
    out[15] = 1.0


def mat4_mul(a: Mat4, b: Mat4, out: Mat4):
    """Column-major out = a * b (out must not alias a or b)."""
    for col in range(4):
        c4 = col * 4
        b0, b1, b2, b3 = b[c4], b[c4 + 1], b[c4 + 2], b[c4 + 3]
        out[c4]     = a[0] * b0 + a[4] * b1 + a[8]  * b2 + a[12] * b3
        out[c4 + 1] = a[1] * b0 + a[5] * b1 + a[9]  * b2 + a[13] * b3
        out[c4 + 2] = a[2] * b0 + a[6] * b1 + a[10] * b2 + a[14] * b3
        out[c4 + 3] = a[3] * b0 + a[7] * b1 + a[11] * b2 + a[15] * b3


def mat4_trs_yaw(x: float, y: float, z: float, yaw: float,
                 sx: float, sy: float, sz: float, out: Mat4):
    """Build column-major Translation * RotY(yaw) * Scale(sx,sy,sz) directly into out."""
    c = math.cos(yaw)
    s = math.sin(yaw)
    out[0]  =  c * sx; out[1]  = 0.0; out[2]  = -s * sx; out[3]  = 0.0
    out[4]  =  0.0;    out[5]  = sy;  out[6]  =  0.0;    out[7]  = 0.0
    out[8]  =  s * sz; out[9]  = 0.0; out[10] =  c * sz; out[11] = 0.0
    out[12] =  x;      out[13] = y;   out[14] =  z;      out[15] = 1.0


def mat4_trs_yaw_pitch(x: float, y: float, z: float, yaw: float, pitch: float,
                       sx: float, sy: float, sz: float, out: Mat4):
    """Build column-major Translation * RotY(yaw) * RotX(pitch) * Scale directly into out."""
    cy, sy_ = math.cos(yaw), math.sin(yaw)
    cp, sp  = math.cos(pitch), math.sin(pitch)
    # R = Ry * Rx
    r00, r01, r02 = cy, sy_ * sp, sy_ * cp
    r10, r11, r12 = 0.0, cp, -sp
    r20, r21, r22 = -sy_, cy * sp, cy * cp
    out[0]  = r00 * sx; out[1]  = r10 * sx; out[2]  = r20 * sx; out[3]  = 0.0
    out[4]  = r01 * sy; out[5]  = r11 * sy; out[6]  = r21 * sy; out[7]  = 0.0
    out[8]  = r02 * sz; out[9]  = r12 * sz; out[10] = r22 * sz; out[11] = 0.0
    out[12] = x;        out[13] = y;        out[14] = z;        out[15] = 1.0


def mat4_identity(out: Mat4):
    for i in range(16):
        out[i] = 1.0 if i in (0, 5, 10, 15) else 0.0


def angle_diff(target: float, current: float) -> float:
    d = (target - current + math.pi) % (2.0 * math.pi) - math.pi
    return d


def circle_aabb_push(cx: float, cz: float, radius: float,
                     bx0: float, bz0: float, bx1: float, bz1: float) -> tuple[float, float, bool]:
    """Push circle (cx, cz, radius) out of 2D AABB [bx0..bx1, bz0..bz1]."""
    qx = max(bx0, min(cx, bx1))
    qz = max(bz0, min(cz, bz1))
    dx = cx - qx
    dz = cz - qz
    d2 = dx * dx + dz * dz
    if d2 >= radius * radius:
        return cx, cz, False
    if d2 > 1e-8:
        d = math.sqrt(d2)
        push = radius - d
        return cx + (dx / d) * push, cz + (dz / d) * push, True
    # Center inside box — push out nearest edge
    dl = abs(cx - bx0)
    dr = abs(bx1 - cx)
    dt = abs(cz - bz0)
    db = abs(bz1 - cz)
    m = min(dl, dr, dt, db)
    if m == dl:
        return bx0 - radius, cz, True
    if m == dr:
        return bx1 + radius, cz, True
    if m == dt:
        return cx, bz0 - radius, True
    return cx, bz1 + radius, True
