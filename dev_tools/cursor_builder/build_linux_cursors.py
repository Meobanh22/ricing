#!/usr/bin/env python3
"""Build Xcursor and Hyprcursor themes from the Sylveon cursor assets."""

import colorsys
import io
import os
import shutil
import struct
import subprocess
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
REPO_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
RAW_ASSETS_DIR = os.path.join(SCRIPT_DIR, "raw_sources")
SVG_ASSETS_DIR = os.path.join(SCRIPT_DIR, "svg_sources")
OUTPUT_THEME_DIR = os.path.join(REPO_DIR, "assets", "cursors", "sylveon-custom")
CURSORS_DIR = os.path.join(OUTPUT_THEME_DIR, "cursors")
TMP_HC_DIR = os.path.join(OUTPUT_THEME_DIR, ".tmp_hyprcursor")
TMP_HC_OUT = os.path.join(OUTPUT_THEME_DIR, ".tmp_hc_out")

SIZES = [(24, 22), (32, 30), (48, 44)]
STATIC_DELAY_MS = 50
WAIT_DELAY_MS = 60

INDEX_THEME = """[Icon Theme]
Name=sylveon-custom
Comment=Sylveon & Serena Custom Cursor Theme for Linux Wayland and X11
Inherits=breeze
"""

MANIFEST_HL = """name = sylveon-custom
description = Sylveon & Serena Custom Cursor Theme for Hyprland
version = 0.3
cursors_directory = hyprcursors
"""


def write_xcursor(out_path, frames):
    """Write a standard Xcursor binary file without requiring xcursorgen.

    frames: list of (nominal_size, PIL.Image RGBA, (xhot, yhot), delay_ms)
    """
    ntoc = len(frames)
    file_header = struct.pack("<4sIII", b"Xcur", 16, 0x10000, ntoc)
    offset = 16 + 12 * ntoc

    toc_entries = []
    chunks = []
    for nominal_size, img, (xhot, yhot), delay_ms in frames:
        rgba = img.convert("RGBA")
        w, h = rgba.size
        # Xcursor stores premultiplied ARGB as little-endian uint32 (BGRA bytes).
        raw = rgba.tobytes()
        premul = bytearray(len(raw))
        for i in range(0, len(raw), 4):
            r, g, b, a = raw[i], raw[i + 1], raw[i + 2], raw[i + 3]
            if a == 255:
                premul[i], premul[i + 1], premul[i + 2], premul[i + 3] = b, g, r, a
            elif a == 0:
                premul[i] = premul[i + 1] = premul[i + 2] = premul[i + 3] = 0
            else:
                premul[i] = (b * a + 127) // 255
                premul[i + 1] = (g * a + 127) // 255
                premul[i + 2] = (r * a + 127) // 255
                premul[i + 3] = a

        toc_entries.append(struct.pack("<III", 0xFFFD0002, nominal_size, offset))
        chunk_header = struct.pack(
            "<IIIIIIIII", 36, 0xFFFD0002, nominal_size, 1, w, h, xhot, yhot, delay_ms
        )
        chunk = chunk_header + bytes(premul)
        chunks.append(chunk)
        offset += len(chunk)

    with open(out_path, "wb") as f:
        f.write(file_header)
        f.write(b"".join(toc_entries))
        f.write(b"".join(chunks))


def create_xcursor_symlinks(base_name, aliases):
    """Create relative Xcursor symlinks for every alias of base_name."""
    for alias in aliases:
        alias_path = os.path.join(CURSORS_DIR, alias)
        if os.path.exists(alias_path) or os.path.islink(alias_path):
            os.remove(alias_path)
        os.symlink(base_name, alias_path)


def fit_sprite_to_canvas(im, canvas_size, max_dim, anchor="topleft", hot_norm=(0.5, 0.5)):
    """Resize sprite into a square canvas and compute its exact pixel hotspot."""
    aspect = im.width / im.height
    if aspect <= 1.0:
        h = max_dim
        w = max(1, int(round(h * aspect)))
    else:
        w = max_dim
        h = max(1, int(round(w / aspect)))

    res = im.resize((w, h), Image.Resampling.LANCZOS)
    res = ImageEnhance.Sharpness(res).enhance(1.25)
    canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))

    if anchor == "center":
        ox = (canvas_size - w) // 2
        oy = (canvas_size - h) // 2
    else:
        ox, oy = 1, 1

    canvas.paste(res, (ox, oy), res)

    if hot_norm == "center":
        hot = (canvas_size // 2, canvas_size // 2)
    else:
        nx, ny = hot_norm
        hx = min(canvas_size - 1, max(0, int(round(ox + nx * w))))
        hy = min(canvas_size - 1, max(0, int(round(oy + ny * h))))
        hot = (hx, hy)

    return canvas, hot


def load_sprite(sprite_path):
    """Load a PNG or rasterize an SVG sprite cleanly into an RGBA PIL Image."""
    if sprite_path.lower().endswith(".svg"):
        res = subprocess.run(
            ["rsvg-convert", "-h", "256", sprite_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        im = Image.open(io.BytesIO(res.stdout)).convert("RGBA")
    else:
        im = Image.open(sprite_path).convert("RGBA")
    bbox = im.getbbox()
    return im.crop(bbox) if bbox else im


def make_static_cursor(sprite_path, base_name, aliases, anchor="topleft", hot_norm=(0.10, 0.03)):
    """Build Xcursor file, symlinks, and Hyprcursor shape directory for a static sprite."""
    im = load_sprite(sprite_path)

    shape_hc_dir = os.path.join(TMP_HC_DIR, "hyprcursors", base_name)
    os.makedirs(shape_hc_dir, exist_ok=True)

    xcursor_frames = []
    hc_size_lines = []
    rel_hot = (0.5, 0.5)

    for canvas_size, max_dim in SIZES:
        canvas, hot = fit_sprite_to_canvas(im, canvas_size, max_dim, anchor=anchor, hot_norm=hot_norm)
        if hot_norm == "center":
            rel_hot = (0.5, 0.5)
        else:
            rel_hot = (round(hot[0] / canvas_size, 3), round(hot[1] / canvas_size, 3))

        png_name = f"{base_name}_{canvas_size}.png"
        canvas.save(os.path.join(shape_hc_dir, png_name))
        xcursor_frames.append((canvas_size, canvas, hot, STATIC_DELAY_MS))
        hc_size_lines.append(f"define_size = {canvas_size}, {png_name}")

    write_xcursor(os.path.join(CURSORS_DIR, base_name), xcursor_frames)
    create_xcursor_symlinks(base_name, aliases)

    hc_meta = [
        "resize_algorithm = bilinear",
        f"hotspot_x = {rel_hot[0]}",
        f"hotspot_y = {rel_hot[1]}",
        *hc_size_lines,
        *(f"define_override = {alias}" for alias in aliases),
    ]
    with open(os.path.join(shape_hc_dir, "meta.hl"), "w") as f:
        f.write("\n".join(hc_meta) + "\n")


def recolor_ribbon_pixel(r, g, b, a):
    """Map raw ribbon GIF pixels onto the Sylveon pastel palette."""
    if a < 25:
        return (0, 0, 0, 0)

    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    deg = h * 360.0

    # Wine-red outline
    if v < 0.45 or (s < 0.4 and v < 0.58 and (r < 140 and g < 110 and b < 105)):
        lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
        return (
            int(min(255, 112 + lum * 65)),
            int(min(255, 15 + lum * 45)),
            int(min(255, 25 + lum * 50)),
            a,
        )

    # Coral pink bow & stripes
    if (deg >= 330 or deg <= 20) and s > 0.18:
        nr, ng, nb = colorsys.hsv_to_rgb(351.0 / 360.0, min(1.0, s * 1.25 + 0.08), min(1.0, v * 1.05))
        return (int(nr * 255), int(ng * 255), int(nb * 255), a)

    # Sky blue / baby cyan ribbon tips
    if 180 <= deg <= 245 and s > 0.18:
        if v < 0.82:
            nr, ng, nb = colorsys.hsv_to_rgb(203.0 / 360.0, 0.48, 0.90)
        else:
            nr, ng, nb = colorsys.hsv_to_rgb(201.0 / 360.0, 0.35, 0.96)
        return (int(nr * 255), int(ng * 255), int(nb * 255), a)

    # Pearl white ribbon body
    if s < 0.22:
        if v > 0.92:
            return (255, 248, 252, a)
        return (
            int(min(255, 235 + v * 18)),
            int(min(255, 195 + v * 45)),
            int(min(255, 210 + v * 38)),
            a,
        )

    return (r, g, b, a)


def clean_watch_frame(im):
    """Strip 1-bit GIF matte fringe, recolor ribbon, and add crisp #72060D outline."""
    arr = np.array(im)
    alpha = arr[..., 3] > 128
    r, g, b = arr[..., 0].astype(np.int16), arr[..., 1].astype(np.int16), arr[..., 2].astype(np.int16)

    bg_mask = Image.fromarray((~alpha).astype(np.uint8) * 255)
    near_bg = np.array(bg_mask.filter(ImageFilter.MaxFilter(5))) > 0
    is_pale_fringe = (
        near_bg
        & alpha
        & (np.minimum(np.minimum(r, g), b) > 100)
        & ((np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)) < 65)
    )
    arr[is_pale_fringe, 3] = 0

    src_data = [tuple(int(v) for v in px) for px in arr.reshape(-1, 4)]
    rec = np.array([recolor_ribbon_pixel(*px) for px in src_data], dtype=np.float32).reshape(arr.shape)

    aa = rec[..., 3] > 128
    is_outline = aa & (rec[..., 1] < 75) & (rec[..., 2] < 85)
    rec[is_outline, 0] = np.minimum(rec[is_outline, 0], 118.0)
    rec[is_outline, 1] = np.minimum(rec[is_outline, 1], 10.0)
    rec[is_outline, 2] = np.minimum(rec[is_outline, 2], 18.0)

    sil_img = Image.fromarray((aa.astype(np.uint8) * 255))
    sil_blur = np.array(sil_img.filter(ImageFilter.GaussianBlur(2.2)), dtype=np.float32) / 255.0
    outer_alpha = np.clip((sil_blur - 0.16) / (0.42 - 0.16), 0.0, 1.0) * 255.0

    out = np.zeros_like(rec, dtype=np.uint8)
    bg_ring = (outer_alpha > 0) & (~aa)
    out[aa] = np.clip(rec[aa], 0, 255).astype(np.uint8)
    out[bg_ring, 0] = 114
    out[bg_ring, 1] = 6
    out[bg_ring, 2] = 13
    out[bg_ring, 3] = np.clip(outer_alpha[bg_ring], 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def crop_watch_frames(frames):
    """Crop all animation frames to one shared centered square around their union bbox."""
    min_x, min_y = frames[0].width, frames[0].height
    max_x, max_y = 0, 0
    for fr in frames:
        ys, xs = np.where(np.array(fr)[..., 3] > 20)
        if len(xs) > 0:
            min_x = min(min_x, int(xs.min()))
            min_y = min(min_y, int(ys.min()))
            max_x = max(max_x, int(xs.max()))
            max_y = max(max_y, int(ys.max()))

    bw, bh = max_x - min_x + 1, max_y - min_y + 1
    side = max(bw, bh) + 14
    cropped = []
    for fr in frames:
        box = fr.crop((min_x, min_y, max_x + 1, max_y + 1))
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.alpha_composite(box, ((side - box.width) // 2, (side - box.height) // 2))
        cropped.append(sq)
    return cropped


def make_animated_watch_cursor(gif_path, base_name="watch", aliases=("wait",)):
    """Build animated Xcursor and Hyprcursor (.hlc) for the spinning ribbon wait state."""
    if not os.path.exists(gif_path):
        print(f"Warning: {gif_path} not found, skipping animated {base_name}")
        return

    gif = Image.open(gif_path)
    n_frames = gif.n_frames

    shape_hc_dir = os.path.join(TMP_HC_DIR, "hyprcursors", base_name)
    os.makedirs(shape_hc_dir, exist_ok=True)

    raw_cleaned = []
    for i in range(n_frames):
        gif.seek(i)
        raw_cleaned.append(clean_watch_frame(gif.convert("RGBA")))
    recolored_frames = crop_watch_frames(raw_cleaned)

    xcursor_frames = []
    hc_size_lines = []
    for canvas_size, _ in SIZES:
        hot = (canvas_size // 2, canvas_size // 2)
        for idx, frame in enumerate(recolored_frames):
            resized = frame.resize((canvas_size, canvas_size), Image.Resampling.LANCZOS)
            png_name = f"{base_name}_f{idx:02d}_{canvas_size}.png"
            resized.save(os.path.join(shape_hc_dir, png_name))
            xcursor_frames.append((canvas_size, resized, hot, WAIT_DELAY_MS))
            hc_size_lines.append(f"define_size = {canvas_size}, {png_name}, {WAIT_DELAY_MS}")

    write_xcursor(os.path.join(CURSORS_DIR, base_name), xcursor_frames)
    create_xcursor_symlinks(base_name, aliases)

    hc_meta = [
        "resize_algorithm = bilinear",
        "hotspot_x = 0.5",
        "hotspot_y = 0.5",
        *hc_size_lines,
        *(f"define_override = {alias}" for alias in aliases),
    ]
    with open(os.path.join(shape_hc_dir, "meta.hl"), "w") as f:
        f.write("\n".join(hc_meta) + "\n")


def build_all():
    print("Building Sylveon Custom cursor theme (Hyprcursor + Xcursor)...")

    os.makedirs(CURSORS_DIR, exist_ok=True)
    for tmp_d in (TMP_HC_DIR, TMP_HC_OUT):
        if os.path.exists(tmp_d):
            shutil.rmtree(tmp_d)
    os.makedirs(os.path.join(TMP_HC_DIR, "hyprcursors"), exist_ok=True)

    # Clear old Xcursor entries so stale aliases don't linger
    for entry in os.listdir(CURSORS_DIR):
        p = os.path.join(CURSORS_DIR, entry)
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p)
        else:
            os.remove(p)

    with open(os.path.join(OUTPUT_THEME_DIR, "index.theme"), "w") as f:
        f.write(INDEX_THEME)
    with open(os.path.join(TMP_HC_DIR, "manifest.hl"), "w") as f:
        f.write(MANIFEST_HL)

    # (sprite_file, base_name, aliases, anchor, hot_norm)
    shapes = [
        ("sheet_arrow.png", "left_ptr", ["default", "arrow", "top_left_arrow", "left-arrow"], "topleft", (0.10, 0.03)),
        ("sheet_link.png", "pointer", ["hand1", "hand2", "hand", "pointing_hand", "link"], "topleft", (0.14, 0.07)),
        ("sheet_text.png", "xterm", ["text", "ibeam"], "center", "center"),
        ("sheet_busy.png", "left_ptr_watch", ["progress", "half-busy"], "topleft", (0.09, 0.03)),
        ("sheet_help.png", "help", ["whats_this", "question_arrow", "left_ptr_help"], "topleft", (0.07, 0.03)),
        ("sheet_precision.png", "crosshair", ["cross", "tcross", "plus", "cell"], "center", "center"),
        ("sheet_unavailable.png", "not-allowed", ["crossed_circle", "forbidden", "circle", "no-drop", "dnd-none"], "topleft", (0.11, 0.03)),
        ("sheet_move.png", "move", ["all-scroll", "fleur", "size_all", "grab", "grabbing", "openhand", "closedhand", "dnd-move"], "center", "center"),
        ("sheet_vertical_resize.png", "v_double_arrow", ["ns-resize", "size_ver", "n-resize", "s-resize", "row-resize", "sb_v_double_arrow", "top_side", "bottom_side"], "center", "center"),
        ("sheet_horizontal_resize.png", "h_double_arrow", ["ew-resize", "size_hor", "e-resize", "w-resize", "col-resize", "sb_h_double_arrow", "left_side", "right_side"], "center", "center"),
        ("sheet_diagonal_resize1.png", "fd_double_arrow", ["nwse-resize", "size_fdiag", "nw-resize", "se-resize", "top_left_corner", "bottom_right_corner"], "center", "center"),
        ("sheet_diagonal_resize2.png", "bk_double_arrow", ["nesw-resize", "size_bdiag", "ne-resize", "sw-resize", "top_right_corner", "bottom_left_corner"], "center", "center"),
        ("sheet_alternate.png", "up_arrow", ["alternate", "center_ptr", "right_ptr", "up-arrow", "context-menu", "copy", "alias", "dnd-copy", "dnd-link", "dnd-ask"], "topleft", (0.10, 0.03)),
    ]

    for asset_file, base_name, aliases, anchor, hot_norm in shapes:
        stem = os.path.splitext(asset_file)[0]
        svg_candidate = os.path.join(SVG_ASSETS_DIR, f"{stem}.svg")
        asset_path = svg_candidate if os.path.exists(svg_candidate) else os.path.join(RAW_ASSETS_DIR, asset_file)
        if not os.path.exists(asset_path):
            raise FileNotFoundError(f"Missing cursor sprite: {asset_path}")
        make_static_cursor(asset_path, base_name, aliases, anchor=anchor, hot_norm=hot_norm)

    wait_gif = os.path.join(RAW_ASSETS_DIR, "user_zip", "preview_sylveon_ribbon.gif")
    make_animated_watch_cursor(wait_gif, base_name="watch", aliases=("wait",))

    # Compile Hyprcursor .hlc package
    os.makedirs(TMP_HC_OUT, exist_ok=True)
    res = subprocess.run(
        ["hyprcursor-util", "--create", TMP_HC_DIR, "--output", TMP_HC_OUT],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"hyprcursor-util failed:\n{res.stdout}\n{res.stderr}")

    theme_compiled = os.path.join(TMP_HC_OUT, "theme_sylveon-custom")
    if not os.path.exists(theme_compiled):
        raise RuntimeError(f"Expected compiled theme directory not found: {theme_compiled}")

    shutil.copy(os.path.join(theme_compiled, "manifest.hl"), OUTPUT_THEME_DIR)
    dest_hc = os.path.join(OUTPUT_THEME_DIR, "hyprcursors")
    if os.path.exists(dest_hc):
        shutil.rmtree(dest_hc)
    shutil.copytree(os.path.join(theme_compiled, "hyprcursors"), dest_hc)

    for tmp_d in (TMP_HC_DIR, TMP_HC_OUT):
        if os.path.exists(tmp_d):
            shutil.rmtree(tmp_d)

    print(f"Done! Built Xcursor + Hyprcursor theme at {OUTPUT_THEME_DIR}")


if __name__ == "__main__":
    build_all()
