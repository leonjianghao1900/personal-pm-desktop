#!/usr/bin/env python3
"""Generate transparent 应龙 icons from the official JPEG brand marks.

The source logos sit on a light-gray display margin. This script fits the
rounded square, drops the outer margin, and writes anti-aliased PNG / ICO / ICNS
assets whose exterior is fully transparent.
"""

from __future__ import annotations

import argparse
import io
import struct
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
BRAND_DIR = ROOT / "packaging" / "brand"
APP_ICON_DIR = ROOT / "src" / "pmdesktop" / "assets" / "icons"
PACK_ICON_DIR = ROOT / "packaging" / "icons"

PNG_SIZES = (16, 32, 64, 128, 256, 512, 1024)
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS_CHUNKS = (
    (b"icp4", 16),
    (b"icp5", 32),
    (b"ic11", 32),
    (b"icp6", 64),
    (b"ic12", 64),
    (b"ic07", 128),
    (b"ic08", 256),
    (b"ic13", 256),
    (b"ic09", 512),
    (b"ic14", 512),
    (b"ic10", 1024),
)
CORNER_RATIO = 0.186

SOURCES = {
    "color": BRAND_DIR / "yinglong-logo-primary-color.jpg",
    "bw_dark": BRAND_DIR / "yinglong-logo-bw-dark.jpg",
    "bw_light": BRAND_DIR / "yinglong-logo-bw-light.jpg",
}


def _median(values: list[int]) -> int:
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def _median_color(samples: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    return tuple(_median([c[i] for c in samples]) for i in range(3))  # type: ignore[return-value]


def _dist(a: tuple[int, int, int], b: tuple[int, int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])


def _luma(color: tuple[int, int, int]) -> float:
    return (color[0] + color[1] + color[2]) / 3.0


def sample_background(image: Image.Image) -> tuple[int, int, int]:
    rgb = image.convert("RGB")
    pix = rgb.load()
    width, height = rgb.size
    samples: list[tuple[int, int, int]] = []
    patches = (
        (0, 0),
        (width - 24, 0),
        (0, height - 24),
        (width - 24, height - 24),
    )
    for x0, y0 in patches:
        for y in range(max(0, y0), min(height, y0 + 24)):
            for x in range(max(0, x0), min(width, x0 + 24)):
                samples.append(pix[x, y])
    return _median_color(samples)


def _is_square_body(
    color: tuple[int, int, int],
    background: tuple[int, int, int],
    kind: str,
) -> bool:
    if _dist(color, background) <= 28:
        return False
    if kind == "dark":
        return _luma(color) < 200
    return True


def fit_rounded_square(
    image: Image.Image,
    background: tuple[int, int, int],
    kind: str,
    inset: int = 2,
) -> tuple[int, int, int, int, int]:
    """Return inclusive (left, top, right, bottom, radius) of the rounded square."""
    rgb = image.convert("RGB")
    pix = rgb.load()
    width, height = rgb.size

    def body(x: int, y: int) -> bool:
        return _is_square_body(pix[x, y], background, kind)

    rows = [y for y in range(height) if sum(1 for x in range(0, width, 2) if body(x, y)) > 8]
    cols = [x for x in range(width) if sum(1 for y in range(0, height, 2) if body(x, y)) > 8]
    if not rows or not cols:
        raise RuntimeError("could not locate the rounded-square logo body")
    rough_top, rough_bottom = rows[0], rows[-1]
    rough_left, rough_right = cols[0], cols[-1]
    band_top = rough_top + (rough_bottom - rough_top) // 4
    band_bottom = rough_bottom - (rough_bottom - rough_top) // 4
    band_left = rough_left + (rough_right - rough_left) // 4
    band_right = rough_right - (rough_right - rough_left) // 4

    lefts: list[int] = []
    rights: list[int] = []
    for y in range(band_top, band_bottom + 1):
        xs = [x for x in range(width) if body(x, y)]
        if xs:
            lefts.append(xs[0])
            rights.append(xs[-1])
    tops: list[int] = []
    bottoms: list[int] = []
    for x in range(band_left, band_right + 1):
        ys = [y for y in range(height) if body(x, y)]
        if ys:
            tops.append(ys[0])
            bottoms.append(ys[-1])
    left, right = _median(lefts), _median(rights)
    top, bottom = _median(tops), _median(bottoms)

    # Inset so JPEG fringe on the gray margin stays outside the crop.
    if inset:
        left = min(right - 8, left + inset)
        top = min(bottom - 8, top + inset)
        right = max(left + 8, right - inset)
        bottom = max(top + 8, bottom - inset)

    side = min(right - left + 1, bottom - top + 1)
    radius = max(8, int(round(side * CORNER_RATIO)))
    return left, top, right, bottom, radius


def rounded_mask(width: int, height: int, radius: float, scale: int = 8) -> Image.Image:
    hi = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(hi)
    draw.rounded_rectangle(
        (0, 0, width * scale - 1, height * scale - 1),
        radius=max(1, int(round(radius * scale))),
        fill=255,
    )
    return hi.resize((width, height), Image.Resampling.LANCZOS)


def _inside_rounded_rect(x: float, y: float, width: int, height: int, radius: float) -> bool:
    if x < 0 or y < 0 or x > width - 1 or y > height - 1:
        return False
    r = min(radius, width / 2.0, height / 2.0)
    cx = min(max(x, r), width - 1 - r)
    cy = min(max(y, r), height - 1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= (r + 0.35) ** 2


def apply_mask(image: Image.Image, mask: Image.Image, radius: float) -> Image.Image:
    rgba = image.convert("RGBA")
    src = rgba.load()
    mpix = mask.load()
    width, height = rgba.size
    out = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    dest = out.load()
    for y in range(height):
        for x in range(width):
            if not _inside_rounded_rect(x, y, width, height, radius) and mpix[x, y] < 8:
                dest[x, y] = (0, 0, 0, 0)
                continue
            r, g, b, a = src[x, y]
            alpha = min(a, mpix[x, y])
            if x in (0, width - 1) and y in (0, height - 1):
                alpha = 0
            dest[x, y] = (0, 0, 0, 0) if alpha == 0 else (r, g, b, alpha)
    return out


def _is_background_like(color: tuple[int, int, int], background: tuple[int, int, int]) -> bool:
    if _dist(color, background) <= 36:
        return True
    # Pale fringe left by JPEG compression against the gray margin.
    return _luma(color) >= 210 and max(color) - min(color) <= 18


def _edge_band(mask: Image.Image, radius_px: int = 3) -> list[tuple[int, int]]:
    pix = mask.load()
    width, height = mask.size
    edge: list[tuple[int, int]] = []
    for y in range(height):
        for x in range(width):
            if pix[x, y] == 0:
                continue
            near_exterior = False
            for ny in range(max(0, y - radius_px), min(height, y + radius_px + 1)):
                for nx in range(max(0, x - radius_px), min(width, x + radius_px + 1)):
                    if pix[nx, ny] == 0:
                        near_exterior = True
                        break
                if near_exterior:
                    break
            if near_exterior or pix[x, y] < 255:
                edge.append((x, y))
    return edge


def decontaminate_edges(
    image: Image.Image,
    mask: Image.Image,
    background: tuple[int, int, int],
) -> Image.Image:
    """Replace gray-margin fringe on the rounded-square rim; leave interior art untouched."""
    rgb = image.convert("RGB")
    pix = rgb.load()
    mpix = mask.load()
    width, height = rgb.size
    cx, cy = (width - 1) / 2.0, (height - 1) / 2.0
    out = rgb.copy()
    dest = out.load()
    for x, y in _edge_band(mask):
        color = pix[x, y]
        if not _is_background_like(color, background):
            continue
        dx, dy = cx - x, cy - y
        steps = max(int(max(abs(dx), abs(dy))), 1)
        for step in range(1, min(steps, 10) + 1):
            nx = int(round(x + dx * step / steps))
            ny = int(round(y + dy * step / steps))
            if not (0 <= nx < width and 0 <= ny < height):
                break
            if mpix[nx, ny] < 250:
                continue
            sample = pix[nx, ny]
            if not _is_background_like(sample, background):
                dest[x, y] = sample
                break
    return out


def clean_dark_rim(image: Image.Image, mask: Image.Image) -> Image.Image:
    """Force the outer rim of dark squircles back to the interior fill color."""
    rgb = image.convert("RGB")
    pix = rgb.load()
    mpix = mask.load()
    width, height = rgb.size
    cx, cy = (width - 1) / 2.0, (height - 1) / 2.0
    out = rgb.copy()
    dest = out.load()
    for x, y in _edge_band(mask, radius_px=max(2, width // 128)):
        if _luma(pix[x, y]) <= 70:
            continue
        dx, dy = cx - x, cy - y
        steps = max(int(max(abs(dx), abs(dy))), 1)
        for step in range(1, min(steps, 12) + 1):
            nx = int(round(x + dx * step / steps))
            ny = int(round(y + dy * step / steps))
            if not (0 <= nx < width and 0 <= ny < height):
                break
            if mpix[nx, ny] < 250:
                continue
            if _luma(pix[nx, ny]) <= 70:
                dest[x, y] = pix[nx, ny]
                break
    return out


def extract_rgb_master(path: Path, kind: str) -> tuple[Image.Image, tuple[int, int, int], str]:
    source = Image.open(path).convert("RGB")
    background = sample_background(source)
    inset = 0 if kind == "light" else 2
    left, top, right, bottom, radius = fit_rounded_square(source, background, kind, inset=inset)
    crop = source.crop((left, top, right + 1, bottom + 1))
    width, height = crop.size
    mask = rounded_mask(width, height, max(4.0, radius - 1))
    cleaned = decontaminate_edges(crop, mask, background)
    if kind == "dark":
        cleaned = clean_dark_rim(cleaned, mask)
    # Resize color data as RGB, then mask at the destination size to avoid RGBA fringe.
    square = cleaned.resize((1024, 1024), Image.Resampling.LANCZOS)
    return square, background, kind


def render_icon(
    rgb_master: Image.Image,
    background: tuple[int, int, int],
    size: int,
    kind: str = "dark",
) -> Image.Image:
    rgb = rgb_master if rgb_master.size == (size, size) else rgb_master.resize((size, size), Image.Resampling.LANCZOS)
    radius = max(2.0, size * CORNER_RATIO)
    scale = 16 if size <= 64 else 8
    mask = rounded_mask(size, size, radius, scale=scale)
    cleaned = decontaminate_edges(rgb, mask, background)
    if kind == "dark":
        cleaned = clean_dark_rim(cleaned, mask)
    return apply_mask(cleaned.convert("RGBA"), mask, radius)


def extract_transparent_logo(path: Path, kind: str) -> Image.Image:
    master, background, kind = extract_rgb_master(path, kind)
    return render_icon(master, background, 1024, kind)


def write_png(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)


def write_ico(images: dict[int, Image.Image], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = [images[size] for size in ICO_SIZES]
    ordered[-1].save(
        path,
        format="ICO",
        sizes=[(size, size) for size in ICO_SIZES],
        append_images=ordered[:-1],
    )


def write_icns(images: dict[int, Image.Image], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    chunks: list[bytes] = []
    for ostype, size in ICNS_CHUNKS:
        buffer = io.BytesIO()
        images[size].save(buffer, format="PNG")
        payload = buffer.getvalue()
        chunks.append(ostype + struct.pack(">I", 8 + len(payload)) + payload)
    body = b"".join(chunks)
    path.write_bytes(b"icns" + struct.pack(">I", 8 + len(body)) + body)


def parse_icns_types(path: Path) -> list[bytes]:
    data = path.read_bytes()
    if data[:4] != b"icns":
        raise ValueError(f"{path} is not an ICNS file")
    declared = struct.unpack(">I", data[4:8])[0]
    if declared != len(data):
        raise ValueError(f"{path} ICNS size mismatch")
    types: list[bytes] = []
    offset = 8
    while offset + 8 <= len(data):
        size = struct.unpack(">I", data[offset + 4 : offset + 8])[0]
        if size < 8 or offset + size > len(data):
            raise ValueError(f"{path} has a truncated ICNS chunk")
        types.append(data[offset : offset + 4])
        offset += size
    if offset != len(data):
        raise ValueError(f"{path} has trailing ICNS bytes")
    return types


def assert_transparent_icon(image: Image.Image, label: str) -> None:
    rgba = image.convert("RGBA")
    width, height = rgba.size
    if width != height:
        raise AssertionError(f"{label} is not square: {rgba.size}")
    corners = ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1))
    for x, y in corners:
        alpha = rgba.getpixel((x, y))[3]
        if alpha != 0:
            raise AssertionError(f"{label} corner {(x, y)} alpha is {alpha}, expected 0")
    center = rgba.getpixel((width // 2, height // 2))
    if center[3] < 250:
        raise AssertionError(f"{label} center is not opaque: {center}")
    # Mid-edge pixels must belong to the rounded square, not the gray margin.
    edge = rgba.getpixel((0, height // 2))
    if edge[3] < 250:
        raise AssertionError(f"{label} mid-left edge is not opaque: {edge}")
    if "bw-light" not in label and _luma(edge[:3]) >= 200 and max(edge[:3]) - min(edge[:3]) <= 18:
        raise AssertionError(f"{label} mid-left edge still looks like the gray margin: {edge}")


def generate(verify: bool = True) -> dict[str, Path]:
    missing = [str(path) for path in SOURCES.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError("missing brand sources: " + ", ".join(missing))

    APP_ICON_DIR.mkdir(parents=True, exist_ok=True)
    PACK_ICON_DIR.mkdir(parents=True, exist_ok=True)

    masters = {
        "color": extract_rgb_master(SOURCES["color"], "dark"),
        "bw_dark": extract_rgb_master(SOURCES["bw_dark"], "dark"),
        "bw_light": extract_rgb_master(SOURCES["bw_light"], "light"),
    }
    needed = set(PNG_SIZES) | set(ICO_SIZES)
    color_rgb, color_bg, color_kind = masters["color"]
    color_sizes = {size: render_icon(color_rgb, color_bg, size, color_kind) for size in needed}
    written: dict[str, Path] = {}

    write_png(color_sizes[512], APP_ICON_DIR / "yinglong.png")
    written["yinglong.png"] = APP_ICON_DIR / "yinglong.png"
    for size in PNG_SIZES:
        path = APP_ICON_DIR / f"yinglong-{size}.png"
        write_png(color_sizes[size], path)
        written[path.name] = path

    write_png(render_icon(masters["bw_dark"][0], masters["bw_dark"][1], 512, masters["bw_dark"][2]), APP_ICON_DIR / "yinglong-bw-dark.png")
    write_png(render_icon(masters["bw_light"][0], masters["bw_light"][1], 512, masters["bw_light"][2]), APP_ICON_DIR / "yinglong-bw-light.png")
    written["yinglong-bw-dark.png"] = APP_ICON_DIR / "yinglong-bw-dark.png"
    written["yinglong-bw-light.png"] = APP_ICON_DIR / "yinglong-bw-light.png"

    write_ico(color_sizes, PACK_ICON_DIR / "yinglong.ico")
    write_icns(color_sizes, PACK_ICON_DIR / "yinglong.icns")
    written["yinglong.ico"] = PACK_ICON_DIR / "yinglong.ico"
    written["yinglong.icns"] = PACK_ICON_DIR / "yinglong.icns"

    if verify:
        verify_outputs()
    return written


def verify_outputs() -> None:
    for size in PNG_SIZES:
        path = APP_ICON_DIR / f"yinglong-{size}.png"
        image = Image.open(path)
        if image.size != (size, size):
            raise AssertionError(f"{path.name} size {image.size} != {(size, size)}")
        assert_transparent_icon(image, path.name)
    for name in ("yinglong.png", "yinglong-bw-dark.png", "yinglong-bw-light.png"):
        assert_transparent_icon(Image.open(APP_ICON_DIR / name), name)

    ico = Image.open(PACK_ICON_DIR / "yinglong.ico")
    ico_sizes = set(ico.info.get("sizes") or [])
    expected = {(size, size) for size in ICO_SIZES}
    if not expected.issubset(ico_sizes):
        raise AssertionError(f"ICO missing sizes: {sorted(expected - ico_sizes)}")

    types = parse_icns_types(PACK_ICON_DIR / "yinglong.icns")
    required = {chunk[0] for chunk in ICNS_CHUNKS}
    if not required.issubset(set(types)):
        raise AssertionError(f"ICNS missing types: {required - set(types)}")
    decoded = Image.open(PACK_ICON_DIR / "yinglong.icns")
    decoded.load()
    if decoded.size[0] < 16:
        raise AssertionError("ICNS decoded to an unexpectedly small image")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate 应龙 application icons")
    parser.add_argument("--skip-verify", action="store_true")
    args = parser.parse_args(argv)
    written = generate(verify=not args.skip_verify)
    for name, path in written.items():
        print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size} bytes)")
    if not args.skip_verify:
        print("icon verification passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
