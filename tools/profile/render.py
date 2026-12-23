"""Render data/stats.json into a full-bleed 3D-perspective animated 2000s PS2 Frutiger Aero GIF stack.

Features:
- Nano Banana unstacked RGBA layers (clean atrium background, individual PS2 cats, overhead goldfish)
- Independent repeating character animation cycles (tabby alert tilt/breath, calico sleep breath,
  kitten paw-dip + synced water ripples, goldfish diagonal tube swim)
- True 3D perspective homography (PIL Image.Transform.PERSPECTIVE) projecting live stats onto the
  left/right curved glass balcony walls and projecting the 52-week heatmap onto the turquoise canal
- Clickable 3D-rotated floating Aqua icon buttons & 3D-tilted translucent glass project plaques
"""

import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from shaders import AeroPostProcessor, draw_tunnel_flow, sway_trees_bolted

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
FONTS = Path(__file__).parent / "fonts"
DATA = Path(__file__).parent / "data"
LAYERS = ASSETS / "layers"
STATS = DATA / "stats.json"

W = 840
Y_SHIFT = 40
HERO_H = 776
LINK_H = 68
CITY_H = 178
OP_H = 98
STACK_H = 186
TOTAL_H = HERO_H + LINK_H + CITY_H + OP_H * 2 + STACK_H  # 1404

N_FRAMES = 18
FRAME_MS = 95

INK = (8, 51, 68, 255)
INK_SOFT = (28, 78, 100, 255)
AQUA = (2, 132, 199, 255)
LEAF = (21, 128, 61, 255)
WHITE = (255, 255, 255, 255)

LINKS = [
    ("link-portfolio", "01", "PORTFOLIO", "https://www.sadmanyasar.site"),
    ("link-github", "02", "GITHUB", "https://github.com/SadmanYasar"),
    ("link-linkedin", "03", "LINKEDIN", "https://www.linkedin.com/in/sadman-yasar-sayem"),
    ("link-blog", "04", "BLOG", "https://www.sadmanyasar.site"),
    ("link-email", "05", "EMAIL", "mailto:sadmanyasarsayem@gmail.com"),
]

OPS_BRIEFS = {
    "arch-review-agent": "Multi-agent PR security & AST guardrail.",
    "3d-spritesheet-studio": "3D & webcam tracker to 2D spritesheets.",
    "agent-in-go": "Autonomous AI agent with tool calling in Go.",
    "3D-cat-art-museum": "Interactive 3D virtual gallery in Three.js.",
}

STACK = [
    ("LANGUAGES", "TypeScript, JavaScript, Python, Go, SQL (PostgreSQL)"),
    ("FRONTEND/3D", "React, Next.js, React Native, Flutter, Three.js, WebGL"),
    ("BACKEND", "Node.js, Express, REST APIs, GraphQL, PostgreSQL, MongoDB, Redis"),
    ("DEVOPS/CLOUD", "Docker, Kubernetes (GKE), AWS, GCP, Terraform, Linux, GH Actions"),
    ("AI & ML", "LLM APIs, AI Agents, RAG, Evals, Guardrails, Machine Learning, ADK"),
]


def load_font(fname, size):
    return ImageFont.truetype(str(FONTS / fname), size)


def find_perspective_coeffs(dst_pts, src_pts):
    """Compute 8 perspective transform coefficients mapping dst_pts -> src_pts (pure Python Gaussian elimination)."""
    matrix = []
    rhs = []
    for (x, y), (u, v) in zip(dst_pts, src_pts):
        matrix.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rhs.append(u)
        matrix.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        rhs.append(v)

    n = 8
    aug = [row[:] + [val] for row, val in zip(matrix, rhs)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        aug[col], aug[piv] = aug[piv], aug[col]
        div = aug[col][col]
        aug[col] = [v / div for v in aug[col]]
        for r in range(n):
            if r != col:
                fac = aug[r][col]
                aug[r] = [aug[r][c] - fac * aug[col][c] for c in range(n + 1)]
    return [aug[r][n] for r in range(n)]


def warp_into_quad(src_img, canvas_size, dst_quad):
    """Perspective-warp src_img (RGBA) onto dst_quad [(TL),(TR),(BR),(BL)] inside canvas_size."""
    sw, sh = src_img.size
    src_quad = [(0, 0), (sw, 0), (sw, sh), (0, sh)]
    coeffs = find_perspective_coeffs(dst_quad, src_quad)
    return src_img.transform(canvas_size, Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC)


def draw_gloss_rect(overlay, box, radius, fill_rgba, border_rgba=(255, 255, 255, 225), gloss_alpha=75):
    """Draw a translucent Frutiger Aero frosted glass panel with true alpha-composited specular gloss."""
    x0, y0, x1, y1 = box
    tmp = Image.new("RGBA", overlay.size, (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(tmp)
    tdraw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill_rgba, outline=border_rgba, width=2)
    overlay.alpha_composite(tmp)

    gloss_h = max(8, int((y1 - y0) * 0.42))
    g_tmp = Image.new("RGBA", overlay.size, (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(g_tmp)
    gdraw.rounded_rectangle(
        [x0 + 2, y0 + 2, x1 - 2, y0 + gloss_h],
        radius=max(4, radius - 2),
        fill=(255, 255, 255, gloss_alpha),
    )
    overlay.alpha_composite(g_tmp)


def draw_orb(draw, cx, cy, r, main_rgb, label=None, font=None):
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*main_rgb, 245), outline=(255, 255, 255, 240), width=2)
    sr = max(2, int(r * 0.35))
    draw.ellipse([cx - r // 2, cy - r // 2, cx - r // 2 + sr, cy - r // 2 + sr], fill=(255, 255, 255, 220))
    if label and font:
        bbox = draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((cx - tw // 2, cy - th // 2 - 1), label, font=font, fill=WHITE)


def build_continuous_bg():
    ext_path = LAYERS / "layer_bg_extended.jpg"
    if ext_path.exists():
        ext = Image.open(ext_path).convert("RGBA").resize((W, 1260), Image.Resampling.LANCZOS)
        # Top HERO_H (0..776): 100% unstretched pixel-perfect atrium starting at y = 180 - Y_SHIFT (140)
        y_start = 180 - Y_SHIFT
        hero_part = ext.crop((0, y_start, W, y_start + HERO_H))
        # Bottom canal continuation (y = y_start + HERO_H .. 1260): smoothly extend real turquoise canal all the way to TOTAL_H!
        canal_tail = ext.crop((0, y_start + HERO_H, W, 1260))
        canal_stretched = canal_tail.resize((W, TOTAL_H - HERO_H), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (W, TOTAL_H), (196, 238, 250, 255))
        canvas.paste(hero_part, (0, 0))
        canvas.paste(canal_stretched, (0, HERO_H))
        return canvas

    bg_raw = Image.open(LAYERS / "layer_bg.jpg").convert("RGBA").resize((W, W), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (W, TOTAL_H), (218, 245, 255, 255))
    canvas.paste(bg_raw.crop((0, 0, W, HERO_H)), (0, 0))
    return canvas


def data_end(stats):
    days = stats.get("contributions", {})
    return date.fromisoformat(max(days)) if days else date.today()


def ops(stats):
    by_name = {r["name"]: r for r in stats.get("repos", [])}
    out = []
    for r in stats.get("ops", []):
        live = by_name.get(r["name"], r)
        langs = " · ".join(live.get("languages", [])[:2]) or "Code"
        stars = live.get("stars", 0)
        desc = OPS_BRIEFS.get(r["name"], r["description"])
        out.append((r["name"], desc, f"{stars} stars · {langs}", r["url"]))
    return out


def build_diegetic_3d_overlay(stats):
    """Build 3D-perspective-warped stats on balcony walls + 52-week heatmap projected into canal."""
    layer = Image.new("RGBA", (W, TOTAL_H), (0, 0, 0, 0))

    f_big = load_font("PlusJakartaSans-Bold.ttf", 40)
    f_lbl = load_font("JetBrainsMono-Regular.ttf", 14)

    # Left Curved Balcony Wall Sign (Followers + Stars)
    left_sign = Image.new("RGBA", (320, 140), (0, 0, 0, 0))
    draw_gloss_rect(left_sign, (4, 4, 316, 136), radius=18, fill_rgba=(6, 95, 148, 175), border_rgba=(186, 230, 253, 220), gloss_alpha=50)
    ld = ImageDraw.Draw(left_sign)
    ld.text((22, 18), "FOLLOWERS", font=f_lbl, fill=(224, 247, 255, 245))
    ld.text((22, 42), f"{stats.get('followers', 0):,}", font=f_big, fill=WHITE)
    ld.line([(160, 18), (160, 122)], fill=(255, 255, 255, 110), width=2)
    ld.text((178, 18), "REPO STARS", font=f_lbl, fill=(224, 247, 255, 245))
    ld.text((178, 42), f"{stats.get('stars', 0):,}", font=f_big, fill=(186, 230, 253, 255))
    ld.text((22, 102), "LIVE GITHUB TELEMETRY", font=f_lbl, fill=(134, 239, 172, 245))

    left_warped = warp_into_quad(left_sign, (W, TOTAL_H), [(18, 286 + Y_SHIFT), (222, 336 + Y_SHIFT), (222, 424 + Y_SHIFT), (18, 396 + Y_SHIFT)])
    layer = Image.alpha_composite(layer, left_warped)

    # Right Curved Balcony Wall Sign (PRs Merged + Commits)
    right_sign = Image.new("RGBA", (340, 140), (0, 0, 0, 0))
    draw_gloss_rect(right_sign, (4, 4, 336, 136), radius=18, fill_rgba=(15, 118, 110, 180), border_rgba=(167, 243, 208, 225), gloss_alpha=50)
    rd = ImageDraw.Draw(right_sign)
    rd.text((20, 18), "PRS MERGED", font=f_lbl, fill=(220, 252, 231, 245))
    rd.text((20, 42), f"{stats.get('prs_merged', 0):,}", font=f_big, fill=(187, 247, 208, 255))
    rd.line([(170, 18), (170, 122)], fill=(255, 255, 255, 110), width=2)
    rd.text((186, 18), "COMMITS", font=f_lbl, fill=(220, 252, 231, 245))
    rd.text((186, 42), f"{stats.get('contributions_all_time', 0):,}", font=f_big, fill=WHITE)
    rd.text((20, 102), "INCL. PRIVATE REPOS", font=f_lbl, fill=(186, 230, 253, 245))

    right_warped = warp_into_quad(right_sign, (W, TOTAL_H), [(624, 344 + Y_SHIFT), (826, 294 + Y_SHIFT), (826, 394 + Y_SHIFT), (624, 426 + Y_SHIFT)])
    layer = Image.alpha_composite(layer, right_warped)

    return layer


def build_floating_3d_link_sprite(btn, label, orb_rgb, tilt_deg):
    """Build a 3D-rotated floating Aqua Crystal/Disc button sprite (168 x 72)."""
    card = Image.new("RGBA", (156, 48), (0, 0, 0, 0))
    draw_gloss_rect(card, (2, 2, 154, 46), radius=22, fill_rgba=(255, 255, 255, 220), border_rgba=(255, 255, 255, 250), gloss_alpha=105)
    cd = ImageDraw.Draw(card)
    f_tiny = load_font("JetBrainsMono-Regular.ttf", 9)
    f_h3 = load_font("PlusJakartaSans-Bold.ttf", 12)
    draw_orb(cd, 22, 24, 11, orb_rgb, label=btn, font=f_tiny)
    bbox = cd.textbbox((0, 0), label, font=f_h3)
    tw = bbox[2] - bbox[0]
    cd.text((38 + (148 - 38 - tw) // 2, 16), label, font=f_h3, fill=INK)

    # Apply subtle 3D perspective yaw/tilt so buttons float organically in 3D space
    out = Image.new("RGBA", (168, LINK_H), (0, 0, 0, 0))
    # Soft floating shadow beneath button
    sd = ImageDraw.Draw(out)
    sd.ellipse([20, 56, 148, 66], fill=(6, 78, 115, 75))

    if tilt_deg > 0:
        quad = [(8, 8), (158, 14), (160, 56), (6, 52)]
    elif tilt_deg < 0:
        quad = [(10, 14), (160, 8), (162, 52), (8, 56)]
    else:
        quad = [(6, 10), (162, 10), (162, 54), (6, 54)]

    warped = warp_into_quad(card, (168, LINK_H), quad)
    return Image.alpha_composite(out, warped)


def build_static_chrome(stats):
    """Top header + 4 3D-tilted clickable project plaques + 2027 toolkit & footer."""
    ui = Image.new("RGBA", (W, TOTAL_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ui)

    f_h1 = load_font("PlusJakartaSans-Bold.ttf", 19)
    f_h2 = load_font("PlusJakartaSans-Bold.ttf", 14)
    f_h3 = load_font("PlusJakartaSans-Bold.ttf", 12)
    f_sans = load_font("PlusJakartaSans-Regular.ttf", 12)
    f_mono_b = load_font("JetBrainsMono-Regular.ttf", 11)
    f_mono = load_font("JetBrainsMono-Regular.ttf", 10)
    f_tiny = load_font("JetBrainsMono-Regular.ttf", 9)

    # Top Glossy Aqua Header
    draw_gloss_rect(ui, (24, 14, 816, 68), radius=16, fill_rgba=(3, 105, 161, 215), border_rgba=(255, 255, 255, 230), gloss_alpha=40)
    draw_orb(draw, 54, 41, 11, (34, 197, 94))
    draw.text((76, 21), "SADMAN YASAR SAYEM", font=f_h1, fill=WHITE)
    draw.text((76, 44), "ONLINE // AQUATIC LOUNGE • FULL STACK, AI & 3D", font=f_mono, fill=(224, 247, 255, 255))
    draw_gloss_rect(ui, (674, 23, 802, 59), radius=16, fill_rgba=(255, 255, 255, 55), border_rgba=(255, 255, 255, 200), gloss_alpha=35)
    draw.text((703, 33), "AERO 2000s", font=f_h3, fill=WHITE)

    # Clean Frosted Glass 52-Week Contribution Matrix Card (y = HERO_H + LINK_H .. + CITY_H)
    cy0 = HERO_H + LINK_H
    draw_gloss_rect(ui, (24, cy0 + 6, 816, cy0 + CITY_H - 6), radius=16, fill_rgba=(255, 255, 255, 225), border_rgba=(255, 255, 255, 245), gloss_alpha=55)
    draw_gloss_rect(ui, (25, cy0 + 7, 815, cy0 + 38), radius=14, fill_rgba=(3, 105, 161, 235), border_rgba=(186, 230, 253, 225), gloss_alpha=40)

    days = stats.get("contributions", {})
    end = data_end(stats)
    first = end - timedelta(days=(end.weekday() + 1) % 7) - timedelta(weeks=52)
    grid = [[0] * 53 for _ in range(7)]
    total = 0
    counts = []
    for w in range(53):
        for d in range(7):
            day = first + timedelta(weeks=w, days=d)
            if day <= end:
                c = days.get(day.isoformat(), 0)
                grid[d][w] = c
                total += c
                if c:
                    counts.append(c)
    counts.sort()
    q1 = counts[int(len(counts) * 0.25)] if counts else 1
    q2 = counts[int(len(counts) * 0.50)] if counts else 2
    q3 = counts[int(len(counts) * 0.85)] if counts else 4

    draw.text((40, cy0 + 14), "AQUA TILE MATRIX // 52-WEEK ACTIVITY", font=f_h3, fill=WHITE)
    tot_str = f"{total:,} CONTRIBUTIONS"
    tb = draw.textbbox((0, 0), tot_str, font=f_mono)
    draw.text((800 - (tb[2] - tb[0]), cy0 + 16), tot_str, font=f_mono, fill=(220, 252, 231, 255))

    ox, oy = 68, cy0 + 48
    for d, name in enumerate(["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]):
        draw.text((38, oy + d * 15 + 1), name, font=f_tiny, fill=INK_SOFT)
        for w in range(1, 53):
            c = grid[d][w]
            x = ox + (w - 1) * 14
            y = oy + d * 15
            if c == 0:
                fill = (224, 244, 252, 225)
            elif c <= q1:
                fill = (125, 211, 252, 245)
            elif c <= q2:
                fill = (34, 211, 238, 250)
            elif c <= q3:
                fill = (2, 132, 199, 255)
            else:
                fill = (34, 197, 94, 255)
            draw.rounded_rectangle([x, y, x + 11, y + 11], radius=2, fill=fill, outline=(255, 255, 255, 190), width=1)
    draw.text((40, cy0 + 157), "RIPPLE: LOW -> MED -> HIGH -> PEAK", font=f_tiny, fill=INK_SOFT)

    # 4 3D-Tilted Frosted Glass Project Plaques (y = cy0 + CITY_H .. + 2*OP_H)
    oy0 = cy0 + CITY_H
    for i, (title, desc, meta, _) in enumerate(ops(stats)[:4]):
        col = i % 2
        row = i // 2
        card = Image.new("RGBA", (386, 86), (0, 0, 0, 0))
        draw_gloss_rect(card, (2, 2, 384, 84), radius=14, fill_rgba=(255, 255, 255, 224), border_rgba=(255, 255, 255, 245), gloss_alpha=55)
        cd = ImageDraw.Draw(card)
        accent = (3, 105, 161, 245) if i in (0, 3) else (21, 128, 61, 245)
        cd.rounded_rectangle([4, 4, 11, 82], radius=4, fill=accent)
        cd.text((20, 12), title.upper(), font=f_h2, fill=INK)
        mb = cd.textbbox((0, 0), meta, font=f_mono)
        cd.text((372 - (mb[2] - mb[0]), 14), meta, font=f_mono, fill=accent)
        cd.text((20, 38), desc, font=f_sans, fill=INK_SOFT)
        cd.text((294, 62), "OPEN REPO ->", font=f_tiny, fill=AQUA)

        bx = col * 420
        by = oy0 + row * OP_H
        # Subtle inward 3D perspective angle toward the center canal!
        if col == 0:
            quad = [(bx + 22, by + 6), (bx + 410, by + 10), (bx + 410, by + 94), (bx + 22, by + 98)]
        else:
            quad = [(bx + 10, by + 10), (bx + 398, by + 6), (bx + 398, by + 98), (bx + 10, by + 94)]
        warped = warp_into_quad(card, (W, TOTAL_H), quad)
        ui = Image.alpha_composite(ui, warped)

    # 2027 Toolkit + Footer (y = oy0 + 2*OP_H .. TOTAL_H)
    sy0 = oy0 + OP_H * 2
    draw = ImageDraw.Draw(ui)
    draw_gloss_rect(ui, (24, sy0 + 6, 816, sy0 + 148), radius=16, fill_rgba=(255, 255, 255, 222), border_rgba=(255, 255, 255, 245), gloss_alpha=50)
    draw_gloss_rect(ui, (25, sy0 + 7, 815, sy0 + 36), radius=14, fill_rgba=(21, 128, 61, 235), border_rgba=(187, 247, 208, 225), gloss_alpha=40)
    draw.text((40, sy0 + 14), "TOOLKIT // 2027 STACK & EXPLORATIONS", font=f_h3, fill=WHITE)
    for i, (cat, items) in enumerate(STACK):
        yy = sy0 + 46 + i * 19
        draw.text((40, yy), cat, font=f_mono_b, fill=AQUA)
        draw.text((152, yy), items, font=f_mono_b, fill=INK)

    draw_gloss_rect(ui, (24, sy0 + 156, 816, sy0 + 184), radius=14, fill_rgba=(255, 255, 255, 218), border_rgba=(255, 255, 255, 240), gloss_alpha=60)
    fmsg = "FRUTIGER AERO AQUATIC LOUNGE // AUTO-SYNCED DAILY BY GITHUB ACTIONS"
    fb = draw.textbbox((0, 0), fmsg, font=f_tiny)
    draw.text(((W - (fb[2] - fb[0])) // 2, sy0 + 165), fmsg, font=f_tiny, fill=INK_SOFT)

    return ui


def save_gif(frames, out_path, colors=128):
    qframes = [fr.convert("RGB").quantize(colors=colors, method=Image.Quantize.MEDIANCUT) for fr in frames]
    qframes[0].save(
        out_path,
        save_all=True,
        append_images=qframes[1:],
        duration=FRAME_MS,
        loop=0,
        optimize=True,
    )


def sharpen_rgba(img: Image.Image, radius=0.8, percent=65, threshold=2) -> Image.Image:
    """Apply crisp unsharp mask to RGB channels while preserving exact alpha."""
    r, g, b, a = img.split()
    rgb = Image.merge("RGB", (r, g, b)).filter(ImageFilter.UnsharpMask(radius=radius, percent=percent, threshold=threshold))
    sr, sg, sb = rgb.split()
    return Image.merge("RGBA", (sr, sg, sb, a))


def slice_3x3_magenta(path, target_size):
    """Vectorized full-resolution (2048x2048) chroma-key + despill BEFORE LANCZOS downscaling & sharpening."""
    sheet = np.array(Image.open(path).convert("RGBA"), dtype=np.int16)
    r, g, b = sheet[..., 0], sheet[..., 1], sheet[..., 2]
    m = np.minimum(r, b) - g

    alpha = np.where(m > 60, 0, np.where(m > 18, np.clip(255.0 * (1.0 - (m - 18) / 42.0), 0, 255), 255)).astype(np.uint8)
    fringe = (m > 18) & (m <= 60)
    r_out = np.where(fringe, np.minimum(r, g + 16), r).astype(np.uint8)
    g_out = g.astype(np.uint8)
    b_out = np.where(fringe, np.minimum(b, g + 16), b).astype(np.uint8)

    keyed = Image.fromarray(np.stack([r_out, g_out, b_out, alpha], axis=-1), mode="RGBA")
    sw, sh = keyed.size
    cw, ch = sw // 3, sh // 3
    frames = []
    for row in range(3):
        for col in range(3):
            cell = keyed.crop((col * cw, row * ch, (col + 1) * cw, (row + 1) * ch))
            cell = cell.resize(target_size, Image.Resampling.LANCZOS)
            frames.append(sharpen_rgba(cell, radius=0.8, percent=70, threshold=2))
    return frames


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    stats = json.loads(STATS.read_text()) if STATS.exists() else {}

    base_bg = sharpen_rgba(build_continuous_bg(), radius=0.7, percent=45, threshold=3)
    layer_trees = sharpen_rgba(Image.open(LAYERS / "layer_trees.png").convert("RGBA").resize((W, W), Image.Resampling.LANCZOS), radius=0.8, percent=60, threshold=2)
    layer_bubbles = Image.open(LAYERS / "layer_bubbles.png").convert("RGBA").resize((W, W), Image.Resampling.LANCZOS)
    empty_tube_bg = Image.open(DATA / "layers" / "layer_bg.png").convert("RGBA").resize((W, W), Image.Resampling.LANCZOS)
    # Composite the empty glass sky-tube (top 0..330) onto base_bg at Y_SHIFT so goldfish glide cleanly inside it
    base_bg.paste(empty_tube_bg.crop((0, 0, W, 330)), (0, Y_SHIFT))

    # Load all four 3x3 (9-frame) despilled RGBA spritesheets!
    tabby_frames = slice_3x3_magenta(LAYERS / "sprite_tabby.jpeg", (210, 210))
    calico_frames = slice_3x3_magenta(LAYERS / "sprite_calico.jpeg", (156, 156))
    kitten_frames = slice_3x3_magenta(LAYERS / "sprite_kitten.jpeg", (158, 158))
    fish_base_frames = slice_3x3_magenta(LAYERS / "sprite_goldfish.jpeg", (128, 128))

    # 4 goldfish centered squarely inside the diagonal glass sky-tube at staggered sizes & phases
    fish_specs = [
        (44, 174, 212, 0),
        (64, 298, 166, 3),
        (88, 468, 96, 6),
        (98, 654, 16, 2),
    ]
    fish_scaled = [
        [fr.resize((sz, sz), Image.Resampling.LANCZOS) for fr in fish_base_frames]
        for sz, _, _, _ in fish_specs
    ]

    diegetic_3d = build_diegetic_3d_overlay(stats)
    static_chrome = build_static_chrome(stats)

    # Pre-render 5 3D-rotated floating Aqua button sprites
    tilts = [10, -8, 0, 8, -10]
    link_sprites = [
        build_floating_3d_link_sprite(btn, label, (14, 165, 233) if idx % 2 == 0 else (34, 197, 94), tilts[idx])
        for idx, (_, btn, label, _) in enumerate(LINKS)
    ]

    # (x, y_start, rise_dist, max_radius, phase_01, sway_phase) — strictly periodic endless form-rise-fade cycles!
    bubbles = [
        (78, 300, 190, 12, 0.00, 0.0), (168, 560, 210, 9, 0.22, 1.3), (310, 270, 170, 14, 0.44, 2.4),
        (540, 360, 200, 10, 0.61, 3.7), (748, 520, 220, 13, 0.78, 4.9), (640, 680, 180, 8, 0.89, 5.6),
        (110, 960, 180, 11, 0.12, 0.8), (430, 1100, 200, 13, 0.35, 2.1), (720, 1210, 190, 10, 0.56, 4.1),
        (260, 1320, 180, 9, 0.72, 5.2), (610, 940, 170, 11, 0.86, 1.9),
    ]

    f_zzz = load_font("PlusJakartaSans-Bold.ttf", 14)
    post = AeroPostProcessor(W, TOTAL_H, HERO_H, Y_SHIFT)

    full_frames = []
    for i in range(N_FRAMES):
        frac = i / N_FRAMES
        t = frac * 2 * math.pi

        # 1. Background with sunlit caustic shimmer + Pass 1 Shader (Caustics, Sunbeams, Edge Chromatic Aberration)
        # Running Chromatic Aberration BEFORE trees/fish/cats keeps every foreground sprite 100% razor-sharp!
        frame = ImageEnhance.Brightness(base_bg.convert("RGB")).enhance(1.0 + 0.025 * math.sin(t)).convert("RGBA")
        frame = post.apply_bg_fx(frame, frac)

        # 1b. Trees/palms with bolted-trunk top frond sway (zero trunk jitter!)
        frame.alpha_composite(sway_trees_bolted(layer_trees, t), dest=(0, Y_SHIFT))

        # 2. Diegetic 3D-warped Balcony Stats (part of the architecture!)
        frame = Image.alpha_composite(frame, diegetic_3d)

        # 3. 4 Goldfish with true 9-frame tail-swish spritesheet + moving glass-tube water micro-bubbles!
        for fi, (sz, bx, by, phase) in enumerate(fish_specs):
            f_fr = fish_scaled[fi][(i + phase) % 9]
            dx = int(round(7 * math.sin(t + phase * 0.7)))
            dy = int(round(-3 * math.sin(t + phase * 0.7) + 1.5 * math.cos(2 * t + phase)))
            frame.alpha_composite(f_fr, dest=(bx + dx, by + dy + Y_SHIFT))
        frame = Image.alpha_composite(frame, draw_tunnel_flow(W, TOTAL_H, frac, Y_SHIFT))

        # 4. True 9-frame repeating spritesheet animations for all 3 cats!
        s_idx = i % 9
        # 4a. Sleeping Calico (real breathing, ear twitch, tail curl)
        frame.alpha_composite(calico_frames[s_idx], dest=(54, 480 + Y_SHIFT))

        # 4b. Sitting Orange Tabby (real slow blink, ear twitch, tail swish)
        frame.alpha_composite(tabby_frames[s_idx], dest=(136, 536 + Y_SHIFT))

        # 4c. Playing White Kitten (real paw-dipping cycle) + synced canal water ripples & sleep z Z!
        fx_layer = Image.new("RGBA", (W, TOTAL_H), (0, 0, 0, 0))
        rdraw = ImageDraw.Draw(fx_layer)
        for zi, ztxt in enumerate(["z", "Z"]):
            zf = (frac + zi * 0.5) % 1.0
            zx = int(162 + zi * 12 + 6 * math.sin(t + zi))
            zy = int(516 + Y_SHIFT - zf * 36)
            za = int(220 * (1.0 - zf))
            rdraw.text((zx, zy), ztxt, font=f_zzz, fill=(255, 255, 255, za))
        # Ripples peak right after frame 4 (cell 5) paw tap!
        rip_phase = ((s_idx - 4) % 9) / 9.0
        for ring in range(2):
            rf = (rip_phase + ring * 0.45) % 1.0
            rx = int(10 + rf * 44)
            ry = int(4 + rf * 15)
            alpha = int(235 * (1.0 - rf))
            rdraw.ellipse([696 - rx, 696 + Y_SHIFT - ry, 696 + rx, 696 + Y_SHIFT + ry], outline=(255, 255, 255, alpha), width=2)
        frame = Image.alpha_composite(frame, fx_layer)
        frame.alpha_composite(kitten_frames[s_idx], dest=(664, 560 + Y_SHIFT))

        # 5. Seamless 2-phase cross-fading iridescent soap bubbles (ZERO gap, ZERO snap on wrap!)
        for b_phase in (0.0, 0.5):
            u_b = (frac + b_phase) % 1.0
            fade_b = math.sin(u_b * math.pi) ** 1.15
            bub_y = int(round(Y_SHIFT + 40 - u_b * 180))
            bub_x = int(round(8 * math.sin((u_b + b_phase) * 2 * math.pi)))
            b_alpha = ImageEnhance.Brightness(layer_bubbles.getchannel("A")).enhance(fade_b)
            bub_fade = layer_bubbles.copy()
            bub_fade.putalpha(b_alpha)
            frame.alpha_composite(bub_fade, dest=(bub_x, bub_y))

        # 5a. Periodic forming -> rising -> disappearing bubbles (exact period = 1.0 across N_FRAMES)
        bub_layer = Image.new("RGBA", (W, TOTAL_H), (0, 0, 0, 0))
        bdraw = ImageDraw.Draw(bub_layer)
        for bx, y_start, rise_dist, r_max, ph01, sway_ph in bubbles:
            u = (frac + ph01) % 1.0
            fade = math.sin(u * math.pi) ** 1.1
            if fade < 0.04:
                continue
            r = max(2, int(round(r_max * (0.25 + 0.75 * math.sqrt(math.sin(u * math.pi))))))
            y = int(round(y_start - u * rise_dist))
            x = int(round(bx + 10 * math.sin(2 * math.pi * u + sway_ph)))
            bdraw.ellipse(
                [x - r, y - r, x + r, y + r],
                fill=(186, 238, 255, int(85 * fade)),
                outline=(255, 255, 255, int(230 * fade)),
                width=2 if r >= 7 else 1,
            )
            sr = max(1, r // 3)
            bdraw.ellipse(
                [x - r // 2, y - r // 2, x - r // 2 + sr, y - r // 2 + sr],
                fill=(255, 255, 255, int(245 * fade)),
            )
        frame = Image.alpha_composite(frame, bub_layer)

        # 5b. Pass 2 Shader (Dreamy PS2 Bloom + Soft Dome Lens Flare) applied after sprites, before foreground UI!
        frame = post.apply_bloom_flare(frame, frac)

        # 6. 5 Clearly Wave-Bobbing 3D-Rotated Clickable Floating Aqua Link Buttons
        for idx, sp_btn in enumerate(link_sprites):
            by_off = int(round(5.0 * math.sin(t + idx * 1.15)))
            frame.alpha_composite(sp_btn, dest=(idx * 168, HERO_H + by_off))

        # 7. Top header + 3D-tilted project plaques + 2027 toolkit & footer
        frame = Image.alpha_composite(frame, static_chrome)
        full_frames.append(frame)

    # Split hero into two seamless 256-color slices (~2.7 MB each, well under GitHub's 5 MB cap, with dedicated 256 colors for the cats!)
    mid_y = HERO_H // 2
    save_gif([f.crop((0, 0, W, mid_y)) for f in full_frames], ASSETS / "hero_top.gif", colors=256)
    save_gif([f.crop((0, mid_y, W, HERO_H)) for f in full_frames], ASSETS / "hero_bot.gif", colors=256)

    ly0 = HERO_H
    for idx, (fname, _, _, _) in enumerate(LINKS):
        x0, x1 = idx * 168, (idx + 1) * 168
        save_gif([f.crop((x0, ly0, x1, ly0 + LINK_H)) for f in full_frames], ASSETS / f"{fname}.gif", colors=192)

    cy0 = HERO_H + LINK_H
    save_gif([f.crop((0, cy0, W, cy0 + CITY_H)) for f in full_frames], ASSETS / "city.gif", colors=192)

    oy0 = cy0 + CITY_H
    for idx in range(4):
        col, row = idx % 2, idx // 2
        x0, x1 = col * 420, (col + 1) * 420
        y0, y1 = oy0 + row * OP_H, oy0 + (row + 1) * OP_H
        save_gif([f.crop((x0, y0, x1, y1)) for f in full_frames], ASSETS / f"op-{idx + 1}.gif", colors=192)

    sy0 = oy0 + OP_H * 2
    save_gif([f.crop((0, sy0, W, sy0 + STACK_H)) for f in full_frames], ASSETS / "stack_footer.gif", colors=192)


if __name__ == "__main__":
    main()
