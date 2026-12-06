"""TimeCat procedural 3D forest study. No textures, reference pixels or external assets.
Run: python timecat_forest.py --output forest.png
     python timecat_forest.py --view
Dependencies: numpy, opencv-python, Pillow (viewer only), tkinter (viewer only).
Coordinates: X horizontal, Y up, Z away from the camera. A perspective camera
moves in X/Y; terrain is a continuous 3D height field; grass and trees have
world-space geometry. Distant clouds and broadleaf crowns use soft projected
ellipsoid impostors. Rendering is a CPU painter's algorithm, not a z-buffer.
"""

import argparse
import math
import time
from dataclasses import dataclass
import numpy as np
import cv2

BASE_W, BASE_H = 960, 540
F = 710.0
HORIZON = 238.0


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return np.asarray(a) + (np.asarray(b) - np.asarray(a)) * np.asarray(t)[..., None]


def rgb(a):
    return tuple(int(v) for v in np.clip(a, 0, 255))


class Noise:
    def __init__(self, seed):
        rng = np.random.default_rng(seed)
        self.maps = [rng.random((128, 128), dtype=np.float32) for _ in range(7)]

    def sample(self, x, y, scale=1.0, i=0):
        a = np.asarray(x, dtype=np.float32)
        b = np.asarray(y, dtype=np.float32)
        a, b = np.broadcast_arrays(a, b)
        shape = a.shape
        a = (a * scale + 37.0) % 128
        b = (b * scale + 53.0) % 128
        # Bilinear periodic value noise; supports arbitrary shapes.
        ix = np.floor(a).astype(np.int32)
        iy = np.floor(b).astype(np.int32)
        fx = a - ix
        fy = b - iy
        fx = fx * fx * (3 - 2 * fx)
        fy = fy * fy * (3 - 2 * fy)
        m = self.maps[i % len(self.maps)]
        return (
            m[iy, ix] * (1 - fx) * (1 - fy)
            + m[iy, (ix + 1) % 128] * fx * (1 - fy)
            + m[(iy + 1) % 128, ix] * (1 - fx) * fy
            + m[(iy + 1) % 128, (ix + 1) % 128] * fx * fy
        ).reshape(shape)

    def fbm(self, x, y, s=1):
        return sum(
            w * self.sample(x, y, s * 2**i, i)
            for i, w in enumerate((0.50, 0.26, 0.14, 0.07, 0.03))
        )


@dataclass
class Camera:
    x: float = 0.0
    y: float = 0.0

    def project(self, p):
        p = np.asarray(p)
        z = np.maximum(p[..., 2], 0.1)
        return np.stack(
            (
                480 + F * (p[..., 0] - self.x) / z,
                HORIZON - F * (p[..., 1] - self.y) / z,
            ),
            axis=-1,
        )

    @staticmethod
    def unproject(x, y, z):
        return np.array(((x - 480) * z / F, (HORIZON - y) * z / F, z), np.float32)


@dataclass
class Hill:
    zfar: float
    znear: float
    back: tuple
    front: tuple
    colors: tuple
    seed: int
    density: int
    blur: float

    def profile(self, x, z):
        # Projected authored cross-sections are converted into world-space heights.
        u = (480 + F * x / z) / 960
        b = np.interp(u, np.linspace(0, 1, len(self.back)), self.back)
        f = np.interp(u, np.linspace(0, 1, len(self.front)), self.front)
        t = np.clip((self.zfar - z) / (self.zfar - self.znear), 0, 1)
        sy = b * (1 - t) + f * t + 4 * np.sin(u * 18 + t * 3) * np.sin(t * np.pi)
        return (HORIZON - sy) * z / F


class Forest:
    def __init__(self, w=960, h=540, seed=612, style=None):
        from .style import load_style
        self.style=style or load_style()
        self.w = w
        self.h = h
        self.sx = w / 960
        self.sy = h / 540
        self.noise = Noise(seed)
        self.X, self.Y = np.meshgrid(
            np.arange(w, dtype=np.float32) / self.sx,
            np.arange(h, dtype=np.float32) / self.sy,
        )
        self.hills = [Hill(**spec) for spec in self.style['hills']]
        self.grass = []
        for hill in self.hills:
            r = np.random.default_rng(hill.seed)
            z = r.uniform(hill.znear, hill.zfar, hill.density)
            # X extends beyond the initial view for side scrolling.
            u = r.uniform(-0.43, 1.43, hill.density)
            x = (u * 960 - 480) * z / F
            y = hill.profile(x, z)
            length = r.uniform(0.10, 0.51, hill.density) * (
                1 if hill.seed == 51 else 1.12
            )
            lean = r.normal(0.045, 0.09, hill.density)
            shade = r.random(hill.density)
            order = np.argsort(-z)
            self.grass.append(tuple(a[order] for a in (x, y, z, length, lean, shade)))
        self.trees = self.style['trees']
        self.tree_meshes = [self.make_tree(*t) for t in self.trees]
        self.flowers = []
        groups = self.style['flower_groups']
        r = np.random.default_rng(self.style['flower_seed'])
        for px, py, n in groups:
            hi = 0 if py < 401 else 1
            hill = self.hills[hi]
            for j in range(n):
                xx = px + r.normal(0, 9)
                yy = py + r.normal(0, 4)
                u = np.clip(xx / 960, 0, 1)
                b = np.interp(u, np.linspace(0, 1, len(hill.back)), hill.back)
                f = np.interp(u, np.linspace(0, 1, len(hill.front)), hill.front)
                t = np.clip((yy - b) / (f - b), 0.03, 0.98)
                z = hill.zfar - (hill.zfar - hill.znear) * t
                x = (xx - 480) * z / F
                y = hill.profile(x, z)
                self.flowers.append(
                    (
                        hi,
                        x,
                        y,
                        z,
                        r.uniform(0.12, 0.23),
                        r.uniform(0.13, 0.27),
                        r.uniform(0, 6.28),
                    )
                )

    def pixel(self, p):
        return np.rint(np.asarray(p) * [self.sx, self.sy]).astype(np.int32)

    def over(self, img, color, alpha):
        a = np.clip(alpha, 0, 1)[..., None]
        img[:] = img * (1 - a) + color * a

    def blur(self, arr, s):
        if s <= 0.05:
            return arr
        return cv2.GaussianBlur(arr, (0, 0), max(0.12, s * self.sy))

    def sky(self, cam):
        X = self.X + cam.x * F / 180
        Y = self.Y - cam.y * F / 180
        t = smooth(0, 370, Y)
        img = mix([31, 56, 53], [184, 197, 178], t).astype(np.float32)
        n = self.noise.fbm(X, Y, 0.012)
        img += ((n - 0.5) * 21)[..., None]
        # A broad upper cloud shadow, painted teal, with an uneven lower edge.
        dark_edge = (
            84 - 0.13 * X + 28 * np.sin(X / 93) + 25 * self.noise.sample(X, Y, 0.015, 2)
        )
        a = (1 - smooth(dark_edge - 12, dark_edge + 27, Y)) * 0.55
        self.over(img, np.array([22, 40, 37]), a)
        # Projected cloud volumes: soft ellipsoid unions, with lighting from upper left.
        for cloud in self.style['clouds']:
            self.cloud(img,cam,cloud['lobes'],cloud['depth'],cloud['seed'])
        # Distant birds, tiny pairs of soft strokes, fixed in world coordinates.
        birds = self.style['birds']
        ov = img.copy()
        for i, (x, y) in enumerate(birds):
            p = self.pixel(cam.project(Camera.unproject(x, y, 150)))
            q = np.array(
                [p + [-5 * self.sx, 2 * self.sy], p, p + [5 * self.sx, -2 * self.sy]],
                np.int32,
            )
            cv2.polylines(
                ov, [q], False, (48, 79, 70), max(1, int(self.sy * 2)), cv2.LINE_AA
            )
        img = img * 0.65 + self.blur(ov, 1.0) * 0.35
        return img

    def cloud(self, img, cam, lobes, z, seed):
        X = self.X + cam.x * F / z
        Y = self.Y - cam.y * F / z
        d = np.full(X.shape, -10.0, np.float32)
        for cx, cy, rx, ry in lobes:
            a = 1 - np.sqrt(((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2)
            # Smooth union.
            k = 0.13
            h = np.clip(0.5 + 0.5 * (a - d) / k, 0, 1)
            d = d * (1 - h) + a * h + k * h * (1 - h)
        n = self.noise.fbm(X + seed, Y, 0.025)
        d += 0.16 * (n - 0.5)
        alpha = smooth(-0.115, 0.06, d)
        shadow = smooth(0.02, 0.73, d) * (
            0.48 + 0.40 * self.noise.sample(X, Y, 0.009, 3)
        ) + 0.16 * smooth(20, 180, Y) * self.noise.sample(X, Y, 0.014, 2)
        shade = mix([225, 229, 215], [145, 158, 143], np.clip(shadow, 0, 1))
        shade += ((n - 0.5) * 13)[..., None]
        self.over(img, shade, self.blur(alpha, 2.5))

    def crown(self, img, cam, centers, z, base, highlight, seed):
        X = self.X + cam.x * F / z
        Y = self.Y - cam.y * F / z
        d = np.full(X.shape, -10.0, np.float32)
        for cx, cy, rx, ry in centers:
            a = 1 - np.sqrt(((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2)
            k = 0.17
            h = np.clip(0.5 + 0.5 * (a - d) / k, 0, 1)
            d = d * (1 - h) + a * h + k * h * (1 - h)
        n = self.noise.fbm(X + seed, Y, 0.03)
        d += (n - 0.5) * 0.40
        a = smooth(-0.10, 0.035, d)
        # A softly illuminated upper rim and broad internal pigment patches.
        shade = np.clip(
            0.55
            + 0.55 * (1 - smooth(0.04, 0.63, d))
            + 0.55 * (n - 0.5)
            - 0.52 * smooth(240, 405, Y),
            0,
            1,
        )
        c = mix(base, highlight, shade)
        c += (n - 0.5)[..., None] * 12
        self.over(img, c, self.blur(a, 1.35))

    def make_tree(self, px, py, height, width, z, seed):
        r = np.random.default_rng(seed)
        base = Camera.unproject(px, py, z)
        h = height * z / F
        rad = width * z / F / 2
        levels = np.linspace(0, 1, 55)
        rings = []
        angles = np.linspace(0, 2 * np.pi, 16, endpoint=False)
        phase = r.uniform(0, 6.28, 16)
        for t in levels:
            envelope = (1 - t) ** 0.70 * (0.63 + 0.29 * np.sin(np.pi * min(1, t) * 1.4))
            # Trunk below an irregular succession of broad drooping branch whorls.
            whorl = (
                0.84
                + 0.13 * np.sin(t * 49 + seed)
                + 0.13 * np.sin(t * 83 + 2)
                + 0.07 * np.cos(t * 173 + seed)
            )
            if t < 0.08:
                envelope = 0.12
            if t > 0.96:
                envelope *= 0.65
            radius = max(0.008, rad * envelope * whorl * 1.38)
            rr = radius * (
                1
                + 0.24 * np.sin(angles * 3 + t * 19)
                + 0.18 * np.cos(angles * 5 + phase + t * 22)
            )
            cx = base[0] + rad * 0.10 * np.sin(t * 8 + seed) * np.sin(t * np.pi)
            yy = base[1] + t * h
            rings.append(
                np.stack(
                    (
                        cx + rr * np.cos(angles),
                        yy + radius * 0.15 * np.sin(angles * 3 + t * 12),
                        base[2] + rr * np.sin(angles) * 0.64,
                    ),
                    axis=-1,
                )
            )
        return (np.array(rings, np.float32), base, h, rad, seed)

    def draw_tree(self, img, cam, tree, foreground=False):
        rings, base, h, rad, seed = tree
        p = self.pixel(cam.project(rings))
        mask = np.zeros((self.h, self.w), np.uint8)
        # Each ring and pair of adjacent rings is a real 3D mesh band. Its
        # projected convex hull produces an uninterrupted painterly silhouette.
        for i in range(len(p) - 1):
            hull = cv2.convexHull(np.concatenate([p[i], p[i + 1]]))
            cv2.fillConvexPoly(mask, hull, 255, cv2.LINE_AA)
        a = mask.astype(np.float32) / 255
        a = self.blur(a, 2.7 if foreground else 0.8)
        center = cam.project(base)
        top = cam.project(base + [0, h, 0])
        height = max(1, center[1] - top[1])
        width = rad * F / base[2]
        X = (self.X - center[0]) / max(width, 1)
        Y = (center[1] - self.Y) / height
        n = self.noise.fbm(self.X + seed + cam.x * F / base[2], self.Y, 0.05)
        light = np.clip(0.45 + 0.3 * (-X) + 0.40 * (n - 0.5) - 0.25 * Y, 0, 1)
        if foreground:
            c = mix([3, 16, 17], [26, 52, 35], light)
            c += ((n - 0.5) * 4)[..., None]
        else:
            c = mix([25, 43, 33], [79, 101, 49], light)
            c += ((n - 0.5) * 13)[..., None]
        self.over(img, c, a)
        if not foreground:
            r = np.random.default_rng(seed + 3)
            for t in np.linspace(0.23, 0.74, 4 if h > 6 else 2):
                t += r.uniform(-0.025, 0.025)
                q = cam.project(base + [r.uniform(-0.2, 0.2) * rad, h * t, -rad * 0.30])
                pos = self.pixel(q)
                rr = max(1, int(height * 0.015 * self.sy))
                if (
                    0 <= pos[0] < self.w
                    and 0 <= pos[1] < self.h
                    and mask[pos[1], pos[0]] > 120
                ):
                    overlay = img.copy()
                    cv2.circle(overlay, tuple(pos), rr, (151, 128, 46), -1, cv2.LINE_AA)
                    img[:] = img * 0.25 + self.blur(overlay, 0.55) * 0.75

    def draw_hill(self, img, cam, hill, index, t):
        # Inverse rasterization of the height field. Each Z strip is projected,
        # and the pixel gets the corresponding world X/Z coordinates for shading.
        X = self.X
        Y = self.Y
        zgrid = np.linspace(hill.zfar, hill.znear, 170)
        cols = np.arange(self.w, dtype=np.float32) / self.sx
        wz = np.zeros((self.h, self.w), np.float32)
        wx = np.zeros_like(wz)
        prev = None
        for z in zgrid:
            xx = (cols - 480) * z / F + cam.x
            yy = HORIZON - F * (hill.profile(xx, z) - cam.y) / z
            if prev is not None:
                a = np.minimum(prev, yy)
                b = np.maximum(prev, yy)
                # Local strip rasterization, rather than allocating a full mask each row.
                low = max(0, int(np.floor(a.min() * self.sy)))
                high = min(self.h, int(np.ceil(b.max() * self.sy)) + 1)
                if high > low:
                    ys = np.arange(low, high)[:, None] / self.sy
                    m = (ys >= a) & (ys <= b + 0.8 / self.sy)
                    wz[low:high] = np.where(m, z, wz[low:high])
                    wx[low:high] = np.where(m, xx, wx[low:high])
            prev = yy
        a = (wz > 0).astype(np.float32)
        n = self.noise.fbm(wx, wz, 1.15)
        broad = self.noise.sample(wx, wz, 0.45, 4)
        patches = np.clip(
            0.43 * n + 0.57 * broad + 0.08 * np.sin(wx * 0.7 + wz * 1.6), 0, 1
        )
        lit = smooth(0.37, 0.70, patches)
        shade = mix(hill.colors[0], hill.colors[1], smooth(0.18, 0.54, patches))
        shade = mix(shade, hill.colors[2], lit * 0.86)
        # Fine pigment variation and bands of warm grazing light.
        fine = self.noise.sample(wx, wz, 8, 3)
        shade += ((fine - 0.5) * 12)[..., None]
        out = img.copy()
        self.over(out, shade, a)
        self.draw_grass(out, cam, hill, index, t)
        self.draw_flowers(out, cam, index, t)
        if hill.blur > 0.6:
            # Blur the local layer with a soft coverage mask; no screen-wide blur.
            # The additional margin includes grass rising above the hill crest.
            kernel = np.ones((max(3, int(20 * self.sy)), 3), np.uint8)
            cover = cv2.dilate(a, kernel)
            cover = self.blur(cover, hill.blur)
            self.over(img, self.blur(out, hill.blur), cover)
        else:
            img[:] = out

    def draw_grass(self, img, cam, hill, index, t):
        x, y, z, length, lean, shade = self.grass[index]
        p = cam.project(np.stack((x, y, z), axis=-1))
        vis = (p[:, 0] > -25) & (p[:, 0] < 985) & (p[:, 1] > -20) & (p[:, 1] < 565)
        x, y, z, length, lean, shade = [v[vis] for v in (x, y, z, length, lean, shade)]
        p = p[vis]
        wind = np.sin(x * 0.8 + z * 0.45 + t * 1.8) * 0.045
        p1 = cam.project(
            np.stack((x + lean * 0.45 + wind * 0.3, y + length * 0.55, z), axis=-1)
        )
        p2 = cam.project(np.stack((x + lean + wind, y + length, z), axis=-1))
        lines = self.pixel(np.stack((p, p1, p2), axis=1))
        n = self.noise.fbm(x, z, 1.15)
        b = self.noise.sample(x, z, 0.45, 4)
        light = np.clip(
            0.43 * n
            + 0.57 * b
            + 0.08 * np.sin(x * 0.7 + z * 1.6)
            + (shade - 0.5) * 0.17,
            0,
            1,
        )
        palette = np.array(
            [
                mix(
                    mix(hill.colors[0], hill.colors[1], smooth(0.15, 0.52, v)),
                    hill.colors[2],
                    smooth(0.37, 0.70, v) * 0.85,
                )
                for v in np.linspace(0, 1, 16)
            ]
        )
        bins = np.clip((light * 15).astype(int), 0, 15)
        # Depth slices maintain foreground occlusion, with batched polyline drawing.
        depth = np.clip(
            ((hill.zfar - z) / (hill.zfar - hill.znear) * 5).astype(int), 0, 4
        )
        for d in range(5):
            for b in range(16):
                a = lines[(depth == d) & (bins == b)]
                if len(a):
                    cv2.polylines(
                        img,
                        list(a),
                        False,
                        rgb(palette[b]),
                        max(1, round(self.sy * (1 if index == 0 else 1.2))),
                        cv2.LINE_AA,
                    )

    def draw_flowers(self, img, cam, index, t):
        for hi, x, y, z, h, r, phase in sorted(self.flowers, key=lambda f: -f[3]):
            if hi != index:
                continue
            sway = 0.035 * math.sin(t * 2 + x)
            base = self.pixel(cam.project([x, y, z]))
            top = self.pixel(cam.project([x + sway, y + h, z]))
            cv2.line(
                img,
                tuple(base),
                tuple(top),
                (90, 108, 47),
                max(1, int(self.sy)),
                cv2.LINE_AA,
            )
            size = r * F / z * self.sx
            c = (153, 83, 36) if index == 0 else (113, 66, 37)
            for k in range(5):
                ang = phase + 2 * np.pi * k / 5
                q = top + np.array(
                    [math.cos(ang) * size * 0.6, math.sin(ang) * size * 0.30]
                )
                cv2.ellipse(
                    img,
                    tuple(q.astype(int)),
                    (max(1, int(size * 0.52)), max(1, int(size * 0.33))),
                    math.degrees(ang) * 0.35,
                    0,
                    360,
                    c,
                    -1,
                    cv2.LINE_AA,
                )
            cv2.circle(
                img,
                tuple(top),
                max(1, int(size * 0.27)),
                (220, 166, 78) if index == 0 else (158, 105, 57),
                -1,
                cv2.LINE_AA,
            )

    def render(self, cam=None, t=0):
        cam = cam or Camera()
        img = self.sky(cam)
        # All distant crowns are 3D positioned ellipsoid impostors, not image assets.
        for crown in self.style['crowns']:
            self.crown(img,cam,crown['lobes'],crown['depth'],crown['base'],crown['highlight'],crown['seed'])
        for tree in self.tree_meshes[:4]:
            self.draw_tree(img, cam, tree)
        for i, hill in enumerate(self.hills):
            self.draw_hill(img, cam, hill, i, t)
        for tree in self.tree_meshes[4:]:
            self.draw_tree(img, cam, tree, True)
        # Soft cinematic vignette: deliberately dark lower corners, as in the brief.
        nx = (self.X - 480) / 540
        ny = (self.Y - 235) / 350
        vig = (
            np.clip((nx * nx + ny * ny - 0.52) * 0.22, 0, 0.28)
            + smooth(445, 555, self.Y) * 0.13
        )
        img *= 1 - vig[..., None]
        # Slight optical softness and very restrained fine pigment variation.
        img = self.blur(img, 0.52)
        img += ((self.noise.sample(self.X, self.Y, 0.65, 6) - 0.5) * 2.6)[..., None]
        return np.clip(img, 0, 255).astype(np.uint8)


def save_image(path, img):
    if not cv2.imwrite(path, cv2.cvtColor(img, cv2.COLOR_RGB2BGR)):
        raise OSError(f"Could not write {path}")


def viewer(width, height):
    import tkinter as tk
    from PIL import Image, ImageTk

    root = tk.Tk()
    root.title(
        "TimeCat â€” procedural 3D forest | A/D or arrows to move; R reset; P save"
    )
    scene = Forest(width, height)
    cam = Camera()
    label = tk.Label(root)
    label.pack()
    status = tk.Label(root)
    status.pack(fill="x")
    keys = set()
    start = time.perf_counter()
    last = [start]
    dirty = [True]
    paused = [True]

    def press(e):
        key = e.keysym.lower()
        keys.add(key)
        if key == "r":
            cam.x = cam.y = 0
            dirty[0] = True
        if key == "space":
            paused[0] = not paused[0]
            dirty[0] = True
        if key == "p":
            save_image(
                "forest_capture.png", scene.render(cam, time.perf_counter() - start)
            )
        if key == "escape":
            root.destroy()

    def release(e):
        keys.discard(e.keysym.lower())

    root.bind("<KeyPress>", press)
    root.bind("<KeyRelease>", release)

    def frame():
        now = time.perf_counter()
        dt = min(0.25, now - last[0])
        last[0] = now
        dx = (
            (int(bool(keys & {"d", "right"})) - int(bool(keys & {"a", "left"})))
            * dt
            * 3
        )
        dy = (
            (int(bool(keys & {"w", "up"})) - int(bool(keys & {"s", "down"}))) * dt * 1.3
        )
        cam.x = float(np.clip(cam.x + dx, -8, 8))
        cam.y = float(np.clip(cam.y + dy, -2, 2))
        if dx or dy or not paused[0] or dirty[0]:
            image = scene.render(cam, 0 if paused[0] else now - start)
            photo = ImageTk.PhotoImage(Image.fromarray(image))
            label.configure(image=photo)
            label.image = photo
            dirty[0] = False
            status.configure(
                text=f"Camera X={cam.x:.2f} Y={cam.y:.2f} | CPU preview {1/max(.001,time.perf_counter()-now):.1f} render FPS | Space pauses wind"
            )
        root.after(15, frame)

    root.after(10, frame)
    root.mainloop()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", default="forest.png")
    p.add_argument("--width", type=int, default=None)
    p.add_argument("--height", type=int, default=None)
    p.add_argument("--camera-x", type=float, default=0)
    p.add_argument("--camera-y", type=float, default=0)
    p.add_argument("--time", type=float, default=0)
    p.add_argument("--view", action="store_true")
    a = p.parse_args()
    w = a.width or (640 if a.view else 960)
    h = a.height or round(w * 9 / 16)
    if a.view:
        viewer(w, h)
        return
    start = time.perf_counter()
    img = Forest(w, h).render(Camera(a.camera_x, a.camera_y), a.time)
    save_image(a.output, img)
    print(f"{a.output}: {w}x{h}, {time.perf_counter()-start:.2f}s")


if __name__ == "__main__":
    main()
