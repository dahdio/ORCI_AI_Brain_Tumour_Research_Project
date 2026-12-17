"""Phase 10 — Render All 12 Editable Draw.io (.drawio) Diagrams to Vector .svg & 300-DPI .png.

Reads exact mxGraph XML geometry, swimlane hierarchies, rounded rectangles, diamonds, colours,
line styles, wrapped multiline labels, and orthogonal connectors from `Docs/Essential diagrams/*.drawio`,
writes clean standards-compliant SVG into `Docs/Essential diagrams/exports/svg/`, and rasterizes
high-resolution 300-DPI PNGs via headless Chromium/Edge + Pillow DPI metadata stamping into
`Docs/Essential diagrams/exports/png_300dpi/`.
"""

from __future__ import annotations

import html
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from PIL import Image


def _parse_style(style_str: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for token in (style_str or "").split(";"):
        if not token:
            continue
        if "=" in token:
            k, v = token.split("=", 1)
            out[k.strip()] = v.strip()
        else:
            out[token.strip()] = "1"
    return out


def _find_browser() -> Path | None:
    for p in (
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ):
        if p.is_file():
            return p
    return None


def _drawio_to_svg(drawio_path: Path) -> tuple[str, int, int]:
    tree = ET.parse(drawio_path)
    root = tree.getroot()
    model = root.find(".//mxGraphModel")
    assert model is not None, f"Missing mxGraphModel in {drawio_path}"

    cells: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    for cell in model.findall(".//mxCell"):
        cid = cell.attrib.get("id", "")
        if cid in ("0", "1"):
            continue
        geom = cell.find("mxGeometry")
        x = float(geom.attrib.get("x", "0")) if geom is not None else 0.0
        y = float(geom.attrib.get("y", "0")) if geom is not None else 0.0
        w = float(geom.attrib.get("width", "0")) if geom is not None else 0.0
        h = float(geom.attrib.get("height", "0")) if geom is not None else 0.0
        cells[cid] = {
            "id": cid,
            "parent": cell.attrib.get("parent", "1"),
            "value": cell.attrib.get("value", ""),
            "style": _parse_style(cell.attrib.get("style", "")),
            "vertex": cell.attrib.get("vertex") == "1",
            "edge": cell.attrib.get("edge") == "1",
            "source": cell.attrib.get("source"),
            "target": cell.attrib.get("target"),
            "x": x,
            "y": y,
            "w": w,
            "h": h,
        }
        order.append(cid)

    # Resolve absolute coordinates (adding parent swimlane offsets recursively)
    abs_pos: dict[str, tuple[float, float]] = {}

    def _abs_xy(cid: str) -> tuple[float, float]:
        if cid in abs_pos:
            return abs_pos[cid]
        c = cells[cid]
        px, py = (0.0, 0.0)
        if c["parent"] in cells:
            px, py = _abs_xy(c["parent"])
        res = (px + c["x"], py + c["y"])
        abs_pos[cid] = res
        return res

    max_x, max_y = 1200.0, 800.0
    for cid in order:
        c = cells[cid]
        if c["vertex"]:
            ax, ay = _abs_xy(cid)
            max_x = max(max_x, ax + c["w"] + 40.0)
            max_y = max(max_y, ay + c["h"] + 40.0)

    canvas_w = int(round(max_x))
    canvas_h = int(round(max_y))

    svg_lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w}" height="{canvas_h}" viewBox="0 0 {canvas_w} {canvas_h}">',
        "<defs>",
        '  <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">',
        '    <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569" />',
        "  </marker>",
        "</defs>",
        f'<rect x="0" y="0" width="{canvas_w}" height="{canvas_h}" fill="#FFFFFF" />',
    ]

    # Render vertices first (swimlanes before children preserves visual layering)
    for cid in order:
        c = cells[cid]
        if not c["vertex"] or c["w"] <= 0 or c["h"] <= 0:
            continue
        ax, ay = _abs_xy(cid)
        w, h = c["w"], c["h"]
        st = c["style"]
        fill = st.get("fillColor", "#F8FAFC")
        if fill == "none":
            fill = "none"
        stroke = st.get("strokeColor", "#334155")
        if stroke == "none":
            stroke = "none"
        sw = st.get("strokeWidth", "1.5")
        dash = ' stroke-dasharray="6,4"' if st.get("dashed") == "1" else ""
        font_color = st.get("fontColor", "#0F172A")
        font_size = float(st.get("fontSize", "11"))
        font_weight = "700" if st.get("fontStyle", "0") in ("1", "3") else "400"
        is_rhombus = "rhombus" in st
        is_swimlane = "swimlane" in st

        if is_rhombus:
            pts = f"{ax + w/2:.1f},{ay:.1f} {ax + w:.1f},{ay + h/2:.1f} {ax + w/2:.1f},{ay + h:.1f} {ax:.1f},{ay + h/2:.1f}"
            svg_lines.append(
                f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dash} />'
            )
        elif is_swimlane:
            start_h = float(st.get("startSize", "28"))
            svg_lines.append(
                f'<rect x="{ax:.1f}" y="{ay:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8" ry="8" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dash} />'
            )
            svg_lines.append(
                f'<rect x="{ax:.1f}" y="{ay:.1f}" width="{w:.1f}" height="{start_h:.1f}" rx="8" ry="8" fill="{stroke}" fill-opacity="0.12" stroke="{stroke}" stroke-width="1" />'
            )
        else:
            rx = "8" if st.get("rounded") == "1" else "2"
            svg_lines.append(
                f'<rect x="{ax:.1f}" y="{ay:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" ry="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dash} />'
            )

        # Render clean multiline text
        raw_val = c["value"].replace("<br>", "\n").replace("<br/>", "\n").replace("&#xa;", "\n")
        # Strip basic HTML tags if any
        for tag in ("<b>", "</b>", "<i>", "</i>", "<div>", "</div>"):
            raw_val = raw_val.replace(tag, "")
        lines = [ln for ln in raw_val.split("\n") if ln.strip() != ""]
        if lines:
            align = st.get("align", "center")
            line_h = font_size * 1.32
            if is_swimlane:
                start_h = float(st.get("startSize", "28"))
                ty = ay + start_h / 2.0 + font_size * 0.35
                tx = ax + w / 2.0
                anchor = "middle"
                svg_lines.append(
                    f'<text x="{tx:.1f}" y="{ty:.1f}" fill="{font_color}" font-family="Segoe UI, Arial, sans-serif" font-size="{font_size:.1f}" font-weight="{font_weight}" text-anchor="{anchor}">{html.escape(lines[0])}</text>'
                )
            else:
                total_h = len(lines) * line_h
                if st.get("verticalAlign") == "top":
                    start_y = ay + font_size + 6.0
                else:
                    start_y = ay + (h - total_h) / 2.0 + font_size * 0.85

                if align == "left":
                    tx = ax + float(st.get("spacingLeft", "10"))
                    anchor = "start"
                elif align == "right":
                    tx = ax + w - 8.0
                    anchor = "end"
                else:
                    tx = ax + w / 2.0
                    anchor = "middle"

                for idx, ln in enumerate(lines):
                    ly = start_y + idx * line_h
                    weight = "700" if (idx == 0 and font_weight == "700") else ("600" if idx == 0 and len(lines) > 2 else "400")
                    svg_lines.append(
                        f'<text x="{tx:.1f}" y="{ly:.1f}" fill="{font_color}" font-family="Segoe UI, Arial, sans-serif" font-size="{font_size:.1f}" font-weight="{weight}" text-anchor="{anchor}">{html.escape(ln)}</text>'
                    )

    # Render edges
    for cid in order:
        c = cells[cid]
        if not c["edge"]:
            continue
        src_id, tgt_id = c["source"], c["target"]
        if src_id not in cells or tgt_id not in cells:
            continue
        sx, sy = _abs_xy(src_id)
        sw_s, sh_s = cells[src_id]["w"], cells[src_id]["h"]
        tx, ty = _abs_xy(tgt_id)
        tw_t, th_t = cells[tgt_id]["w"], cells[tgt_id]["h"]

        cx1, cy1 = sx + sw_s / 2.0, sy + sh_s / 2.0
        cx2, cy2 = tx + tw_t / 2.0, ty + th_t / 2.0
        dx, dy = cx2 - cx1, cy2 - cy1

        # Connect clean border anchor points
        if abs(dx) > abs(dy):
            x1 = sx + sw_s if dx > 0 else sx
            y1 = cy1
            x2 = tx if dx > 0 else tx + tw_t
            y2 = cy2
            mid_x = (x1 + x2) / 2.0
            path_d = f"M {x1:.1f} {y1:.1f} L {mid_x:.1f} {y1:.1f} L {mid_x:.1f} {y2:.1f} L {x2:.1f} {y2:.1f}"
            lx, ly = mid_x, (y1 + y2) / 2.0 - 5.0
        else:
            x1 = cx1
            y1 = sy + sh_s if dy > 0 else sy
            x2 = cx2
            y2 = ty if dy > 0 else ty + th_t
            mid_y = (y1 + y2) / 2.0
            path_d = f"M {x1:.1f} {y1:.1f} L {x1:.1f} {mid_y:.1f} L {x2:.1f} {mid_y:.1f} L {x2:.1f} {y2:.1f}"
            lx, ly = (x1 + x2) / 2.0, mid_y - 5.0

        st = c["style"]
        stroke = st.get("strokeColor", "#475569")
        sw = st.get("strokeWidth", "1.8")
        dash = ' stroke-dasharray="6,4"' if st.get("dashed") == "1" else ""
        svg_lines.append(
            f'<path d="{path_d}" fill="none" stroke="{stroke}" stroke-width="{sw}"{dash} marker-end="url(#arrow)" />'
        )
        if c["value"].strip():
            lcol = st.get("fontColor", stroke)
            svg_lines.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" fill="{lcol}" font-family="Segoe UI, Arial, sans-serif" font-size="10" font-weight="700" text-anchor="middle">{html.escape(c["value"].strip())}</text>'
            )

    svg_lines.append("</svg>")
    return "\n".join(svg_lines), canvas_w, canvas_h


def _svg_to_300dpi_png(svg_path: Path, png_path: Path, w: int, h: int, browser: Path) -> None:
    png_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        html_p = Path(td) / "render.html"
        html_p.write_text(
            f'<!doctype html><html><body style="margin:0;padding:0;background:#fff;overflow:hidden;">'
            f'{svg_path.read_text(encoding="utf-8")}</body></html>',
            encoding="utf-8",
        )
        raw_png = Path(td) / "raw.png"
        subprocess.run(
            [
                str(browser),
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--hide-scrollbars",
                "--force-device-scale-factor=2",
                f"--window-size={w},{h}",
                f"--screenshot={raw_png}",
                html_p.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Stamp explicit 300-DPI print resolution metadata via Pillow
        with Image.open(raw_png) as im:
            im.save(png_path, format="PNG", dpi=(300, 300), optimize=True)


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    diag_dir = repo_root / "Docs" / "Essential diagrams"
    svg_dir = diag_dir / "exports" / "svg"
    png_dir = diag_dir / "exports" / "png_300dpi"
    svg_dir.mkdir(parents=True, exist_ok=True)
    png_dir.mkdir(parents=True, exist_ok=True)

    browser = _find_browser()
    assert browser is not None, "Headless Chrome or Edge required to render 300-DPI PNGs"

    drawio_files = sorted(diag_dir.glob("*.drawio"))
    assert len(drawio_files) == 12, f"Expected 12 .drawio diagrams, found {len(drawio_files)}"

    for f in drawio_files:
        svg_text, w, h = _drawio_to_svg(f)
        svg_out = svg_dir / f"{f.stem}.svg"
        svg_out.write_text(svg_text, encoding="utf-8")
        png_out = png_dir / f"{f.stem}.png"
        _svg_to_300dpi_png(svg_out, png_out, w, h, browser)
        print(f"Exported {f.stem}: SVG ({svg_out.stat().st_size} B) + 300-DPI PNG ({png_out.stat().st_size} B)")

    print(f"ALL {len(drawio_files)} DIAGRAMS EXPORTED TO SVG + 300-DPI PNG SUCCESSFULLY.")


if __name__ == "__main__":
    main()
