"""Vectorized NumPy/PIL 2000s PS2 Frutiger Aero post-processing shaders & procedural motion.

Runs 100% deterministically on CPU (macOS & GitHub Actions ubuntu-latest) with zero GPU/EGL dependencies:
1. Bolted-trunk palm frond sway (zero planter/trunk jitter)
2. Overhead glass sky-tube water flow ribbons & micro-bubbles
3. Animated underwater caustic shimmer & sunlit glass-roof sunbeams
4. Dreamy 2000s PS2 Bloom / soft highlight halation
5. Subtle radial chromatic aberration (edge-weighted, sharp center)
6. Soft specular dome lens flare
"""

import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def sway_trees_bolted(trees_rgba: Image.Image, t: float) -> Image.Image:
    """Apply top-only sinusoidal frond sway so palm trunks stay 100% bolted to their planters."""
    arr = np.array(trees_rgba)
    h, w, _ = arr.shape
    out = np.zeros_like(arr)

    # Trunks/planters sit near y >= 470 (on 840x840); fronds reach up to y ~ 140
    ys = np.arange(h, dtype=np.float32)
    weight = np.clip((470.0 - ys) / 310.0, 0.0, 1.0) ** 1.6
    shifts = np.round(weight * 5.0 * np.sin(t + ys * 0.014)).astype(np.int32)

    for y in range(h):
        s = int(shifts[y])
        if s == 0:
            out[y] = arr[y]
        elif s > 0:
            out[y, s:] = arr[y, :-s]
        else:
            out[y, :s] = arr[y, -s:]
    return Image.fromarray(out, mode="RGBA")


def draw_tunnel_flow(w: int, h: int, frac: float, y_shift: int) -> Image.Image:
    """Render subtle moving micro-bubbles & specular water glints gliding diagonally through the glass sky-tube."""
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    # Tube centerline runs roughly from (135, 252 + y_shift) to (820, -10 + y_shift)
    x0, y0 = 135.0, 252.0 + y_shift
    x1, y1 = 820.0, -10.0 + y_shift
    dx, dy = x1 - x0, y1 - y0

    # 10 tiny sparkling micro-bubbles gliding smoothly along the tube water stream
    for k in range(10):
        u = (frac + k * 0.1) % 1.0
        # Slight perpendicular wave inside tube
        perp_off = 12.0 * math.sin(u * 6.283 + k * 1.7)
        cx = int(x0 + dx * u)
        cy = int(y0 + dy * u + perp_off)
        if 120 <= cx <= w - 10 and y_shift <= cy <= 300 + y_shift:
            r = 2 + (k % 3)
            fade = math.sin(u * math.pi)
            a = int(170 * fade)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(224, 248, 255, a), outline=(255, 255, 255, min(255, a + 45)), width=1)

    return layer


class AeroPostProcessor:
    """Precomputes coordinate grids once for fast 18-frame vectorized post-processing."""

    def __init__(self, w: int, h: int, hero_h: int, y_shift: int):
        self.w = w
        self.h = h
        self.hero_h = hero_h
        self.y_shift = y_shift

        # Normalized coordinates [-1, 1] for radial chromatic aberration
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        self.xx = xx
        self.yy = yy
        nx = (xx - w * 0.5) / (w * 0.5)
        ny = (yy - hero_h * 0.5) / (hero_h * 0.5)
        self.r2 = np.clip(nx * nx + ny * ny, 0.0, 2.0)

        # Sunbeam diagonal mask streaming gently from upper-right glass roof (y=0..hero_h)
        beam_u = (xx * 0.62 + yy * 0.78) / 280.0
        beam_env = np.clip(1.0 - yy / (hero_h * 1.05), 0.0, 1.0) * np.clip(xx / (w * 0.65), 0.2, 1.0)
        self.beam_u = beam_u
        self.beam_env = beam_env

        # Water caustic region mask (focuses shimmer on the turquoise canal & lower water!)
        # Canal widens from x in [330..510] at y=460+y_shift down to full lower width at y>=hero_h
        y_rel = np.clip((yy - (460.0 + y_shift)) / 360.0, 0.0, 1.0)
        canal_half = 85.0 + y_rel * 240.0
        canal_cx = 435.0 + y_rel * 15.0
        dx_c = np.abs(xx - canal_cx)
        self.water_mask = np.clip(1.0 - (dx_c / canal_half) ** 2, 0.0, 1.0) * np.clip((yy - (440.0 + y_shift)) / 70.0, 0.0, 1.0)

        # Soft specular lens flare radial kernel centered on the bright geodesic dome reflection
        fx, fy = 556.0, 294.0 + y_shift
        dist_f = np.sqrt((xx - fx) ** 2 + (yy - fy) ** 2)
        self.flare_core = np.exp(-(dist_f ** 2) / (2.0 * 32.0 ** 2))
        self.flare_halo = np.exp(-(dist_f ** 2) / (2.0 * 110.0 ** 2))
        # Secondary subtle chromatic flare ghost across center
        gx, gy = 310.0, 445.0 + y_shift
        dist_g = np.sqrt((xx - gx) ** 2 + (yy - gy) ** 2)
        self.flare_ghost = np.exp(-(dist_g ** 2) / (2.0 * 44.0 ** 2))

    def apply_bg_fx(self, frame_rgba: Image.Image, frac: float) -> Image.Image:
        """Pass 1 (Background only): Animated caustics, sunbeams, and subtle edge chromatic aberration."""
        t = frac * 2.0 * math.pi
        rgb = np.array(frame_rgba.convert("RGB"), dtype=np.float32)

        # 1. Animated Underwater Caustics + Sunlit Glass-Roof Sunbeams
        c1 = np.sin(self.xx * 0.045 + self.yy * 0.032 + t)
        c2 = np.cos(self.xx * 0.031 - self.yy * 0.052 - t)
        caustic = np.clip((c1 * c2) * 0.5 + 0.5, 0.0, 1.0) ** 3.0
        c_strength = (caustic * self.water_mask * 26.0)[..., None]
        rgb[..., 0] += c_strength[..., 0] * 0.35
        rgb[..., 1] += c_strength[..., 0] * 0.92
        rgb[..., 2] += c_strength[..., 0] * 1.00

        beam = (np.sin(self.beam_u * 4.2 + t * 0.5) * 0.5 + 0.5) ** 4.0
        b_strength = (beam * self.beam_env * 14.0)[..., None]
        rgb[..., 0] += b_strength[..., 0] * 0.85
        rgb[..., 1] += b_strength[..., 0] * 0.96
        rgb[..., 2] += b_strength[..., 0] * 1.00

        # 2. Subtle Radial Chromatic Aberration on background edges only (keeps foreground sprites razor-sharp!)
        edge_w = np.clip((self.r2 - 0.30) / 1.20, 0.0, 1.0)
        r_shift = np.roll(rgb[..., 0], shift=2, axis=1)
        b_shift = np.roll(rgb[..., 2], shift=-2, axis=1)
        rgb[..., 0] = rgb[..., 0] * (1.0 - edge_w * 0.55) + r_shift * (edge_w * 0.55)
        rgb[..., 2] = rgb[..., 2] * (1.0 - edge_w * 0.55) + b_shift * (edge_w * 0.55)

        return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")

    def apply_bloom_flare(self, frame_rgba: Image.Image, frac: float) -> Image.Image:
        """Pass 2 (Full 3D scene after sprites): Dreamy 2000s PS2 Bloom + Soft Dome Lens Flare."""
        t = frac * 2.0 * math.pi
        rgb = np.array(frame_rgba.convert("RGB"), dtype=np.float32)

        # 1. Dreamy 2000s PS2 Bloom / Soft Highlight Halation
        lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
        mask = np.clip((lum - 200.0) / 55.0, 0.0, 1.0)[..., None]
        bright_img = Image.fromarray(np.clip(rgb * mask, 0, 255).astype(np.uint8), mode="RGB")
        small = bright_img.resize((self.w // 4, self.h // 4), Image.Resampling.BILINEAR)
        blurred = small.filter(ImageFilter.GaussianBlur(radius=4.0)).resize((self.w, self.h), Image.Resampling.BILINEAR)
        bloom = np.array(blurred, dtype=np.float32)
        rgb = rgb + bloom * 0.30 * (1.0 - rgb / 285.0)

        # 2. Soft Specular Lens Flare pulsing gently on dome reflection
        pulse = 0.78 + 0.22 * math.sin(t)
        flare_add = (self.flare_core * 46.0 + self.flare_halo * 15.0) * pulse
        rgb[..., 0] += flare_add * 0.92
        rgb[..., 1] += flare_add * 0.98
        rgb[..., 2] += flare_add * 1.00
        ghost_add = self.flare_ghost * 12.0 * pulse
        rgb[..., 0] += ghost_add * 0.45
        rgb[..., 1] += ghost_add * 0.95
        rgb[..., 2] += ghost_add * 1.00

        return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
