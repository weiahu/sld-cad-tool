"""AutoCAD LT 2025 compatible A3 Paper Space DXF generator with authentic J-003-008.dwg blocks."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import ezdxf
from ezdxf.enums import TextEntityAlignment

SHEET_W = 420.0
SHEET_H = 297.0
MARGIN_L = 12.0
MARGIN_R = 8.0
MARGIN_T = 8.0
MARGIN_B = 8.0


def _setup_doc(doc: ezdxf.document.Drawing) -> None:
    if "MSJH" not in doc.styles:
        doc.styles.add("MSJH", font="msjh.ttc")
    doc.header["$TEXTSTYLE"] = "MSJH"
    doc.header["$INSUNITS"] = 4  # mm
    doc.header["$MEASUREMENT"] = 1

    if "DASHED2" not in doc.linetypes:
        doc.linetypes.add("DASHED2", pattern=[3.0, 1.8, -1.2])

    layers = [
        ("FRAME", 7, 0.35),
        ("FRAME_THIN", 8, 0.13),
        ("BUSBAR", 1, 0.50),
        ("FEEDER", 7, 0.25),
        ("SYMBOL", 3, 0.25),
        ("CONTROL", 5, 0.18),
        ("GROUND", 3, 0.20),
        ("TABLE", 7, 0.18),
        ("CALC", 4, 0.20),
        ("TEXT", 7, 0.18),
        ("TITLE", 7, 0.35),
    ]
    for name, color, lw in layers:
        if name not in doc.layers:
            doc.layers.add(name, color=color, lineweight=int(lw * 100))

    _register_dwg_blocks(doc)

    layout = doc.layouts.get("Layout1")
    layout.page_setup(size=(SHEET_W, SHEET_H), margins=(0, 0, 0, 0), units="mm")


def _register_dwg_blocks(doc: ezdxf.document.Drawing) -> None:
    """Register 1:1 authentic electrical blocks extracted from J-003-008_電力系統單線圖.dwg (scaled to 1 unit = 1 mm at scale=6.0)."""
    # E8015: Standard NFB (vertical, origin at top contact wire entry; length 0.75 * S)
    if "E8015" not in doc.blocks:
        b = doc.blocks.new(name="E8015")
        b.add_circle((0.0, -0.075), 0.075, dxfattribs={"layer": "SYMBOL"})
        b.add_circle((0.0, -0.675), 0.075, dxfattribs={"layer": "SYMBOL"})
        b.add_arc((-0.075, -0.375), 0.325, 297.3, 62.7, dxfattribs={"layer": "SYMBOL"})

    # E8016: Authentic ELCB (NFB + ZCT zig-zag at bottom + right-side trip feedback line & arrow into arc)
    if "E8016" not in doc.blocks:
        b = doc.blocks.new(name="E8016")
        b.add_circle((0.0, -0.075), 0.075, dxfattribs={"layer": "SYMBOL"})
        b.add_circle((0.0, -0.675), 0.075, dxfattribs={"layer": "SYMBOL"})
        b.add_arc((-0.075, -0.375), 0.325, 297.3, 62.7, dxfattribs={"layer": "SYMBOL"})
        segs = [
            ((0.250, -0.375), (0.400, -0.375), "CONTROL"),
            ((0.250, -0.375), (0.315, -0.338), "CONTROL"),
            ((0.250, -0.375), (0.315, -0.413), "CONTROL"),
            ((0.150, -0.875), (-0.250, -0.875), "CONTROL"),
            ((-0.250, -0.875), (0.150, -0.975), "CONTROL"),
            ((0.150, -0.975), (-0.250, -1.075), "CONTROL"),
            ((-0.250, -1.075), (0.400, -1.075), "CONTROL"),
            ((0.400, -1.075), (0.400, -0.375), "CONTROL"),
            ((0.0, -0.750), (0.0, -1.200), "SYMBOL"),
        ]
        for p1, p2, lay in segs:
            b.add_line(p1, p2, dxfattribs={"layer": lay})

    # E8007: 1φ TR double zig-zag transformer winding (horizontal width 1.2, height 0.55)
    if "E8007" not in doc.blocks:
        b = doc.blocks.new(name="E8007")
        top_pts = [(-0.6, 0.0), (-0.45, -0.2), (-0.3, 0.0), (-0.15, -0.2), (0.0, 0.0), (0.15, -0.2), (0.3, 0.0), (0.45, -0.2), (0.6, 0.0)]
        bot_pts = [(-0.6, -0.55), (-0.45, -0.35), (-0.3, -0.55), (-0.15, -0.35), (0.0, -0.55), (0.15, -0.35), (0.3, -0.55), (0.45, -0.35), (0.6, -0.55)]
        b.add_lwpolyline(top_pts, dxfattribs={"layer": "SYMBOL"})
        b.add_lwpolyline(bot_pts, dxfattribs={"layer": "SYMBOL"})

    # E8025: CT zig-zag winding on vertical feeder
    if "E8025" not in doc.blocks:
        b = doc.blocks.new(name="E8025")
        pts = [(0.25, 0.0), (-0.25, -0.125), (0.25, -0.25), (-0.25, -0.375), (0.25, -0.5)]
        b.add_lwpolyline(pts, dxfattribs={"layer": "SYMBOL"})
        b.add_line((0.25, 0.0), (0.55, 0.0), dxfattribs={"layer": "CONTROL"})
        b.add_line((0.0, -0.5), (0.0, 0.0), dxfattribs={"layer": "FEEDER"})

    # E8021_2: HRC FUSE
    if "E8021_2" not in doc.blocks:
        b = doc.blocks.new(name="E8021_2")
        b.add_lwpolyline([(0.0, 0.1), (0.4, 0.1), (0.4, -0.1), (0.0, -0.1), (0.0, 0.1)], dxfattribs={"layer": "SYMBOL"})
        b.add_line((0.1, -0.1), (0.1, 0.1), dxfattribs={"layer": "SYMBOL"})
        b.add_line((0.3, -0.1), (0.3, 0.1), dxfattribs={"layer": "SYMBOL"})

    # E8203: Pilot Lamp (R) with 4 diagonal rays
    if "E8203" not in doc.blocks:
        b = doc.blocks.new(name="E8203")
        b.add_circle((0.325, 0.0), 0.20, dxfattribs={"layer": "SYMBOL"})
        for p1, p2 in [
            ((0.502, 0.177), (0.572, 0.248)),
            ((0.148, 0.177), (0.077, 0.248)),
            ((0.148, -0.177), (0.077, -0.247)),
            ((0.502, -0.177), (0.572, -0.247)),
        ]:
            b.add_line(p1, p2, dxfattribs={"layer": "SYMBOL"})
        t = b.add_text("R", height=0.22, dxfattribs={"layer": "TEXT", "style": "MSJH"})
        t.set_placement((0.325, 0.0), align=TextEntityAlignment.MIDDLE_CENTER)

    # OUTLET_220: 220專用專插 (concentric triangles in circle)
    if "OUTLET_220" not in doc.blocks:
        b = doc.blocks.new(name="OUTLET_220")
        b.add_circle((0.0, 0.0), 1.0, dxfattribs={"layer": "SYMBOL"})
        for r in (0.95, 0.65, 0.35):
            b.add_lwpolyline([(0.0, r), (-0.866 * r, -0.5 * r), (0.866 * r, -0.5 * r), (0.0, r)], dxfattribs={"layer": "SYMBOL"})


def _line(msp, x1, y1, x2, y2, layer="FEEDER", linetype=None):
    att = {"layer": layer}
    if linetype:
        att["linetype"] = linetype
    msp.add_line((x1, y1), (x2, y2), dxfattribs=att)


def _rect(msp, x, y, w, h, layer="FRAME"):
    pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
    msp.add_lwpolyline(pts, dxfattribs={"layer": layer})


def _circle(msp, cx, cy, r, layer="SYMBOL"):
    msp.add_circle((cx, cy), r, dxfattribs={"layer": layer})


def _text(
    msp,
    s: str,
    x: float,
    y: float,
    height: float = 2.0,
    layer: str = "TEXT",
    align: TextEntityAlignment = TextEntityAlignment.LEFT,
):
    if not s:
        return
    t = msp.add_text(str(s), height=height, dxfattribs={"layer": layer, "style": "MSJH"})
    t.set_placement((x, y), align=align)


def _draw_ground(msp, cx: float, cy: float, size: float = 2.2):
    _line(msp, cx, cy, cx, cy - size, "GROUND")
    _line(msp, cx - size, cy - size, cx + size, cy - size, "GROUND")
    _line(msp, cx - size * 0.65, cy - size * 1.45, cx + size * 0.65, cy - size * 1.45, "GROUND")
    _line(msp, cx - size * 0.3, cy - size * 1.9, cx + size * 0.3, cy - size * 1.9, "GROUND")


def _draw_v_breaker(msp, cx: float, y_top: float, poles: int, at: int, af: int, icu: str, is_elcb: bool = False, scale: float = 5.5) -> float:
    """Insert authentic vertical E8015 (NFB) or E8016 (ELCB) block at (cx, y_top) and return bottom y."""
    bname = "E8016" if is_elcb else "E8015"
    msp.add_blockref(bname, (cx, y_top), dxfattribs={"layer": "SYMBOL", "xscale": scale, "yscale": scale})
    rx = cx + scale * 0.48
    _text(msp, f"{poles} {at}/{af}", rx, y_top - 1.2, 2.0, "TEXT", TextEntityAlignment.LEFT)
    _text(msp, icu, rx, y_top - 3.6, 2.0, "TEXT", TextEntityAlignment.LEFT)
    if is_elcb:
        _text(msp, "300mA", rx, y_top - 6.0, 2.0, "CONTROL", TextEntityAlignment.LEFT)
        return y_top - scale * 1.20
    return y_top - scale * 0.75


def _draw_h_nfb(msp, x_left: float, cy: float, poles: int, at: int, af: int, icu: str, scale: float = 4.6) -> float:
    """Insert authentic horizontal NFB (E8015 rotated +90 deg so arc curves UPWARD ○⌒○) and return x_right."""
    msp.add_blockref("E8015", (x_left, cy), dxfattribs={"layer": "SYMBOL", "xscale": scale, "yscale": scale, "rotation": 90.0})
    w = scale * 0.75
    _text(msp, f"{poles} {at}/{af} {icu}", x_left + w * 0.5, cy + 2.2, 2.0, "TEXT", TextEntityAlignment.BOTTOM_CENTER)
    return x_left + w


def _draw_primary_branches(msp, proj: Dict, sm: Dict, inc_x: float, px: float, py: float, pw: float, ph: float):
    """Draw authentic J-003-008.dwg primary branches with generous horizontal spacing."""
    tap_y = py + ph - 25.0

    # --- 1. Left branch: HRC FUSE x3 -> Surge Arrester 100kA/相x3 -> Ground ---
    _circle(msp, inc_x, tap_y, 0.35, "FEEDER")
    _line(msp, inc_x, tap_y, inc_x - 10.0, tap_y, "CONTROL")
    msp.add_blockref("E8021_2", (inc_x - 13.6, tap_y), dxfattribs={"layer": "SYMBOL", "xscale": 9.0, "yscale": 9.0})
    _line(msp, inc_x - 19.0, tap_y, inc_x - 10.0, tap_y, "CONTROL")
    _text(msp, "HRC FUSE×3", inc_x - 11.8, tap_y + 2.4, 2.0, "TEXT", TextEntityAlignment.BOTTOM_CENTER)
    sa_x = inc_x - 28.0
    _rect(msp, sa_x, tap_y - 1.6, 9.0, 3.2, "SYMBOL")
    _line(msp, sa_x + 1.5, tap_y, sa_x + 4.0, tap_y, "SYMBOL")
    _line(msp, sa_x + 7.5, tap_y, sa_x + 5.0, tap_y, "SYMBOL")
    _text(msp, "100kA/相×3", sa_x + 4.5, tap_y - 4.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, sa_x, tap_y, sa_x - 3.5, tap_y, "GROUND")
    _draw_ground(msp, sa_x - 3.5, tap_y, 1.6)

    # --- 2. Right branch: Primary NFB -> 1φ PTx3 zig-zag -> 5 horizontal NFBs + 3-2A/VS/VM ---
    aux_items = []
    if proj.get("aux_lighting", True):
        aux_items.append((2, "盤內照明 10W LED×1", False))
    if proj.get("aux_temp_humid", True):
        aux_items.append((2, "溫濕度控制器×1", False))
    if proj.get("aux_indicator", True):
        aux_items.append((3, "電源指示燈", True))
    if proj.get("aux_fan_heater", True):
        aux_items.append((2, "風扇×2及150W電熱器×1", False))
    if proj.get("aux_ctrl_power", True):
        aux_items.append((2, "控制電源", False))
    if not aux_items:
        return

    pt_tap_y = tap_y - 3.0
    _circle(msp, inc_x, pt_tap_y, 0.35, "FEEDER")
    _line(msp, inc_x, pt_tap_y, inc_x + 12.0, pt_tap_y, "CONTROL")
    # Primary protection horizontal NFB: 3 15/100 15kA
    x_after_nfb = _draw_h_nfb(msp, inc_x + 12.0, pt_tap_y, 3, 15, 100, "15kA", scale=4.8)
    _line(msp, x_after_nfb, pt_tap_y, x_after_nfb + 15.0, pt_tap_y, "CONTROL")

    # 1φ PTx3 220-110V 500VA zig-zag winding + △ △ + ground
    pt_x = x_after_nfb + 15.0
    pt_w = 10.5
    zz_pts = [
        (pt_x, pt_tap_y),
        (pt_x + 1.75, pt_tap_y - 1.6),
        (pt_x + 3.50, pt_tap_y),
        (pt_x + 5.25, pt_tap_y - 1.6),
        (pt_x + 7.00, pt_tap_y),
        (pt_x + 8.75, pt_tap_y - 1.6),
        (pt_x + pt_w, pt_tap_y),
    ]
    msp.add_lwpolyline(zz_pts, dxfattribs={"layer": "SYMBOL"})
    _text(msp, "1φPT×3 220-110V", pt_x + pt_w / 2, pt_tap_y + 4.8, 2.0, "CONTROL", TextEntityAlignment.BOTTOM_CENTER)
    _text(msp, "500VA", pt_x + pt_w / 2, pt_tap_y + 2.0, 2.0, "TEXT", TextEntityAlignment.BOTTOM_CENTER)
    for dx in (2.5, 6.8):
        tx = pt_x + dx
        ty = pt_tap_y - 2.3
        msp.add_lwpolyline([(tx, ty), (tx - 1.0, ty - 1.6), (tx + 1.0, ty - 1.6), (tx, ty)], dxfattribs={"layer": "SYMBOL"})
    _line(msp, pt_x + 7.8, pt_tap_y - 3.3, pt_x + 10.5, pt_tap_y - 3.3, "GROUND")
    _draw_ground(msp, pt_x + 10.5, pt_tap_y - 3.3, 1.4)

    # Secondary vertical bus x_sec
    x_sec = pt_x + pt_w + 13.5
    _line(msp, pt_x + pt_w, pt_tap_y, x_sec, pt_tap_y, "CONTROL")
    top_aux_y = py + ph - 11.0
    step_y = 6.3
    bot_aux_y = top_aux_y - (len(aux_items) - 1) * step_y
    _line(msp, x_sec, top_aux_y, x_sec, min(bot_aux_y, pt_tap_y) - 6.5, "CONTROL")

    for idx, (poles, lbl, has_lamp) in enumerate(aux_items):
        ay = top_aux_y - idx * step_y
        _circle(msp, x_sec, ay, 0.3, "CONTROL")
        _line(msp, x_sec, ay, x_sec + 7.5, ay, "CONTROL")
        xr = _draw_h_nfb(msp, x_sec + 7.5, ay, poles, 15, 100, "15kA", scale=4.4)
        _line(msp, xr, ay, xr + 9.0, ay, "CONTROL")
        tx_x = xr + 10.5
        if has_lamp:
            msp.add_blockref("E8203", (xr + 9.0, ay), dxfattribs={"layer": "SYMBOL", "xscale": 6.5, "yscale": 6.5})
            tx_x = xr + 14.0
        _text(msp, lbl, tx_x, ay, 2.0, "TEXT", TextEntityAlignment.MIDDLE_LEFT)

    # PT secondary down through 3-2A fuse -> VS - VM
    fuse_y = min(bot_aux_y, pt_tap_y) - 3.8
    _rect(msp, x_sec - 0.7, fuse_y - 1.6, 1.4, 3.2, "SYMBOL")
    _text(msp, "3-2A", x_sec - 1.5, fuse_y, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
    vs_y = fuse_y - 3.4
    _line(msp, x_sec, vs_y, x_sec + 4.5, vs_y, "CONTROL")
    _rect(msp, x_sec + 4.5, vs_y - 1.8, 4.6, 3.6, "CONTROL")
    _text(msp, "VS", x_sec + 6.8, vs_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, x_sec + 9.1, vs_y, x_sec + 11.2, vs_y, "CONTROL")
    _circle(msp, x_sec + 13.2, vs_y, 2.0, "CONTROL")
    _text(msp, "VM", x_sec + 13.2, vs_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)


def _draw_main_ct_metering(msp, sm: Dict, inc_x: float, ct_y: float, sc_cx: float | None = None):
    """Draw authentic main CTx3 zig-zag + AS + AM + APFR + PM (數位電表 -> TO PLC)."""
    msp.add_blockref("E8025", (inc_x, ct_y + 2.2), dxfattribs={"layer": "SYMBOL", "xscale": 7.5, "yscale": 7.5})
    _text(msp, f"CT×3 {sm['ct_ratio']} 15VA", inc_x - 3.2, ct_y, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)

    _line(msp, inc_x + 1.9, ct_y, inc_x + 8.5, ct_y, "CONTROL")
    _rect(msp, inc_x + 8.5, ct_y - 1.8, 4.8, 3.6, "CONTROL")
    _text(msp, "AS", inc_x + 10.9, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, inc_x + 10.9, ct_y - 1.8, inc_x + 10.9, ct_y - 4.5, "CONTROL")
    _line(msp, inc_x + 10.9, ct_y - 4.5, inc_x + 14.5, ct_y - 4.5, "CONTROL")
    _circle(msp, inc_x + 16.5, ct_y - 4.5, 2.0, "CONTROL")
    _text(msp, "AM", inc_x + 16.5, ct_y - 4.5, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)

    _line(msp, inc_x + 13.3, ct_y, inc_x + 22.0, ct_y, "CONTROL")
    _rect(msp, inc_x + 22.0, ct_y - 1.8, 8.6, 3.6, "CONTROL")
    _text(msp, "APFR", inc_x + 26.3, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    if sc_cx is not None:
        _line(msp, inc_x + 26.3, ct_y - 1.8, inc_x + 26.3, ct_y - 5.2, "CONTROL", "DASHED2")
        _line(msp, inc_x + 26.3, ct_y - 5.2, sc_cx, ct_y - 5.2, "CONTROL", "DASHED2")

    _line(msp, inc_x + 30.6, ct_y, inc_x + 39.0, ct_y, "CONTROL")
    _circle(msp, inc_x + 41.2, ct_y, 2.2, "CONTROL")
    _text(msp, "PM", inc_x + 41.2, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, inc_x + 43.4, ct_y, inc_x + 50.0, ct_y, "CONTROL", "DASHED2")
    _text(msp, "→TO PLC", inc_x + 50.5, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_LEFT)
    _text(msp, "數位電表(A,V,kW,kWH,PF,RS485)", inc_x + 50.5, ct_y - 3.6, 2.0, "TEXT", TextEntityAlignment.MIDDLE_LEFT)


def _draw_feeder_control_detail(msp, cx: float, y_brk_bot: float, py_bot: float, c: Dict):
    """Draw authentic J-003-008.dwg branch control symbols according to Chinese control mode."""
    cm = c.get("ctrl_modes") or ""
    load_cy = py_bot + 19.0

    if "220V專用插座" in cm:
        _line(msp, cx, y_brk_bot, cx, y_brk_bot - 6.0, "FEEDER")
        msp.add_blockref("OUTLET_220", (cx, y_brk_bot - 8.2), dxfattribs={"layer": "SYMBOL", "xscale": 2.2, "yscale": 2.2})
        _text(msp, "220V插座", cx, y_brk_bot - 12.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        return

    if "110V插座" in cm:
        _line(msp, cx, y_brk_bot, cx, y_brk_bot - 5.0, "FEEDER")
        _circle(msp, cx, y_brk_bot - 7.0, 2.0, "SYMBOL")
        _line(msp, cx - 1.4, y_brk_bot - 6.5, cx + 1.4, y_brk_bot - 6.5, "SYMBOL")
        _line(msp, cx - 1.4, y_brk_bot - 7.5, cx + 1.4, y_brk_bot - 7.5, "SYMBOL")
        _text(msp, "110V插座", cx, y_brk_bot - 10.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        return

    if "電容器組" in cm:
        _line(msp, cx, y_brk_bot, cx, y_brk_bot - 6.0, "FEEDER")
        _rect(msp, cx - 2.2, y_brk_bot - 9.6, 4.4, 3.6, "CONTROL")
        _text(msp, "MC", cx, y_brk_bot - 7.8, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx, y_brk_bot - 9.6, cx, y_brk_bot - 14.0, "FEEDER")
        _line(msp, cx - 2.6, y_brk_bot - 14.0, cx + 2.6, y_brk_bot - 14.0, "SYMBOL")
        msp.add_arc((cx, y_brk_bot - 17.2), 3.2, 45, 135, dxfattribs={"layer": "SYMBOL"})
        _text(msp, "SC", cx + 3.4, y_brk_bot - 14.8, 2.0, "CALC", TextEntityAlignment.MIDDLE_LEFT)
        _text(msp, "電容器SC", cx, py_bot + 11.2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        return

    if "電動閥門" in cm:
        ct_y = y_brk_bot - 6.5
        _line(msp, cx, y_brk_bot, cx, load_cy + 4.0, "FEEDER")
        msp.add_blockref("E8025", (cx, ct_y + 1.8), dxfattribs={"layer": "SYMBOL", "xscale": 5.2, "yscale": 5.2})
        _rect(msp, cx + 2.2, ct_y - 1.4, 3.8, 2.8, "CONTROL")
        _text(msp, "AS", cx + 4.1, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _circle(msp, cx + 8.0, ct_y, 1.5, "CONTROL")
        _text(msp, "A", cx + 8.0, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _rect(msp, cx - 2.4, load_cy + 4.0, 4.8, 2.6, "CONTROL")
        _text(msp, "CS", cx, load_cy + 5.3, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _circle(msp, cx, load_cy, 3.8, "SYMBOL")
        _text(msp, "M", cx, load_cy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    elif "排水泵" in cm:
        ms_y = y_brk_bot - 7.5
        _line(msp, cx, y_brk_bot, cx, ms_y + 1.6, "FEEDER")
        _rect(msp, cx - 2.4, ms_y - 1.6, 4.8, 3.2, "CONTROL")
        _text(msp, "MS", cx, ms_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx, ms_y - 1.6, cx, load_cy + 3.8, "FEEDER")
        _line(msp, cx + 2.4, ms_y, cx + 4.8, ms_y, "CONTROL")
        _rect(msp, cx + 4.8, ms_y - 4.8, 4.6, 3.0, "CONTROL")
        _text(msp, "61F", cx + 7.1, ms_y - 3.3, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        el_y = load_cy + 8.0
        _line(msp, cx + 6.0, ms_y - 4.8, cx + 6.0, el_y, "CONTROL")
        _line(msp, cx + 4.5, el_y, cx + 7.5, el_y, "CONTROL")
        for ex in (4.8, 5.6, 6.4, 7.2):
            _line(msp, cx + ex, el_y, cx + ex, el_y - 2.4, "CONTROL")
        _circle(msp, cx, load_cy, 3.8, "SYMBOL")
        _text(msp, "P", cx, load_cy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    elif "高燈" in cm or ("時控" in cm and "光控" in cm):
        ms_y = y_brk_bot - 6.5
        _line(msp, cx, y_brk_bot, cx, ms_y + 1.6, "FEEDER")
        _rect(msp, cx - 2.4, ms_y - 1.6, 4.8, 3.2, "CONTROL")
        _text(msp, "MS", cx, ms_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx, ms_y - 1.6, cx, ms_y - 5.0, "FEEDER")
        _rect(msp, cx - 2.6, ms_y - 8.2, 5.2, 3.2, "CONTROL")
        _text(msp, "SPD", cx, ms_y - 6.6, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx, ms_y - 8.2, cx, load_cy + 3.8, "FEEDER")
        _circle(msp, cx + 3.8, ms_y - 11.5, 1.6, "CONTROL")
        _text(msp, "T", cx + 3.8, ms_y - 11.5, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _circle(msp, cx + 7.4, ms_y - 11.5, 1.6, "CONTROL")
        _text(msp, "LS", cx + 7.4, ms_y - 11.5, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _circle(msp, cx, load_cy, 3.8, "SYMBOL")
        _text(msp, "L", cx, load_cy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    else:
        _line(msp, cx, y_brk_bot, cx, load_cy + 3.8, "FEEDER")
        if "PLC" in cm or "手動" in cm or "時控" in cm or "光控" in cm:
            tag = "CS/PLC" if ("PLC" in cm and "手動" in cm) else ("PLC" if "PLC" in cm else ("T" if "時控" in cm else ("LS" if "光控" in cm else "CS")))
            _rect(msp, cx - 3.4, load_cy + 5.2, 6.8, 3.0, "CONTROL")
            _text(msp, tag, cx, load_cy + 6.7, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _circle(msp, cx, load_cy, 3.8, "SYMBOL")
        short = "M" if any(k in c["description"] for k in ("泵", "閥", "馬達")) else ("L" if "照明" in c["description"] or "燈" in c["description"] else "S")
        _text(msp, short, cx, load_cy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    _text(msp, c["description"][:5], cx, py_bot + 11.2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, f"{c['kva']:.2f}kVA", cx, py_bot + 6.2, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)


def _draw_title_block(msp, proj: Dict):
    tb = proj.get("title_block", "v1_approved")
    if tb == "none":
        return

    _rect(msp, 0, 0, SHEET_W, SHEET_H, "FRAME_THIN")
    _rect(msp, MARGIN_L, MARGIN_B, SHEET_W - MARGIN_L - MARGIN_R, SHEET_H - MARGIN_T - MARGIN_B, "FRAME")
    x0, y0 = MARGIN_L, MARGIN_B
    w_tot = SHEET_W - MARGIN_L - MARGIN_R

    if tb == "v1_approved":
        th = 26.0
        _rect(msp, x0, y0, w_tot, th, "FRAME")
        cols = [0, 82, 102, 134, 152, 184, 214, 248, 344, w_tot]
        for c in cols[1:-1]:
            _line(msp, x0 + c, y0, x0 + c, y0 + th, "FRAME")
        for ry in [6.5, 13.0, 19.5]:
            _line(msp, x0 + 82, y0 + ry, x0 + 248, y0 + ry, "FRAME_THIN")
        _line(msp, x0, y0 + 13.0, x0 + 82, y0 + 13.0, "FRAME_THIN")
        _line(msp, x0 + 248, y0 + 6.5, x0 + 344, y0 + 6.5, "FRAME_THIN")

        _text(msp, proj.get("org_name", ""), x0 + 41, y0 + 19.5, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("project_name", ""), x0 + 41, y0 + 6.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "比例尺", x0 + 92, y0 + 22.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "NTS", x0 + 118, y0 + 22.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "繪圖", x0 + 92, y0 + 16.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("designer", ""), x0 + 118, y0 + 16.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "設計", x0 + 92, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("designer", ""), x0 + 118, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "校核", x0 + 92, y0 + 3.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("reviewer", ""), x0 + 118, y0 + 3.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "單位", x0 + 143, y0 + 22.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "審核", x0 + 143, y0 + 16.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("reviewer", ""), x0 + 168, y0 + 16.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "批准", x0 + 143, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("approver", ""), x0 + 168, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "日期", x0 + 143, y0 + 3.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("rev_date", ""), x0 + 168, y0 + 3.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "技師簽認", x0 + 199, y0 + 22.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "版次/日期", x0 + 231, y0 + 22.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("drawing_title", ""), x0 + 296, y0 + 16.5, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"圖號  {proj.get('drawing_no', '')}", x0 + 296, y0 + 3.2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "承攬廠商", x0 + 372, y0 + 21.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("contractor", ""), x0 + 372, y0 + 15.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "細設分包商", x0 + 372, y0 + 9.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("subcontractor", ""), x0 + 372, y0 + 4.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    else:
        th = 24.0
        _rect(msp, x0, y0, w_tot, th, "FRAME")
        for c in [72, 162, 232, 312]:
            _line(msp, x0 + c, y0, x0 + c, y0 + th, "FRAME")
        _line(msp, x0 + 72, y0 + 12.0, x0 + w_tot, y0 + 12.0, "FRAME_THIN")
        _text(msp, proj.get("org_name", ""), x0 + 36, y0 + 12.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("project_name", ""), x0 + 117, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"圖名：{proj.get('drawing_title', '')}", x0 + 117, y0 + 6.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"圖號：{proj.get('drawing_no', '')}", x0 + 197, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"日期：{proj.get('rev_date', '')}", x0 + 197, y0 + 6.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("subcontractor", ""), x0 + 272, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"設計：{proj.get('designer', '')}  校核：{proj.get('reviewer', '')}", x0 + 272, y0 + 6.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "A3 1:1 圖紙空間", x0 + 356, y0 + 6.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)


def _draw_lcp_mode(msp, data: Dict):
    proj = data["project"]
    circuits: List[Dict] = data["circuits"]
    sm = data["summary"]
    x0 = MARGIN_L
    y0 = MARGIN_B + (26.0 if proj.get("title_block") == "v1_approved" else (24.0 if proj.get("title_block") == "nantai_arch" else 0.0))

    _text(msp, f"\"{proj['panel_name']}\" 遠端監控站電力單線圖", x0 + 225, 282.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)

    # ---- Left: Utility Meter Box (WH) ----
    wh_x, wh_y = x0 + 6, 174.0
    _rect(msp, wh_x, wh_y, 48, 74, "FRAME", )
    _line(msp, wh_x + 24, wh_y + 74, wh_x + 24, wh_y + 64, "FEEDER")
    _text(msp, f"\"{proj['meter_box_name']}\" 台電箱盤", wh_x + 24, wh_y + 78, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, f"向台電申請 {proj['system_phase']} {proj['system_voltage']}V", wh_x + 24, wh_y + 83.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    yb1 = _draw_v_breaker(msp, wh_x + 24, wh_y + 64, 3, sm["main_nfb_at"], sm["main_nfb_af"], "20kA", False, 5.0)
    _line(msp, wh_x + 24, yb1, wh_x + 24, wh_y + 42, "FEEDER")
    _rect(msp, wh_x + 19, wh_y + 36, 10, 6, "SYMBOL")
    _text(msp, "WH", wh_x + 24, wh_y + 39, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, wh_x + 24, wh_y + 36, wh_x + 24, wh_y + 26, "FEEDER")
    yb2 = _draw_v_breaker(msp, wh_x + 24, wh_y + 26, 3, sm["main_nfb_at"], sm["main_nfb_af"], "20kA", False, 5.0)
    _line(msp, wh_x + 24, yb2, wh_x + 24, wh_y, "FEEDER")
    _line(msp, wh_x + 24, wh_y + 10, wh_x + 40, wh_y + 10, "GROUND")
    _draw_ground(msp, wh_x + 40, wh_y + 10, 2.0)
    _text(msp, sm["main_cable_label"], wh_x + 24, wh_y - 4.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    # ---- Left-bottom: Station Mileage Table ----
    mt_x, mt_y, mt_w = x0 + 2, 98.0, 86.0
    _text(msp, f"現場電源引接盤體對照表 ({proj['panel_name']})", mt_x + mt_w / 2, mt_y + 43, 2.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
    _rect(msp, mt_x, mt_y, mt_w, 39, "TABLE")
    _line(msp, mt_x, mt_y + 33, mt_x + mt_w, mt_y + 33, "TABLE")
    for cx in [22, 49, 68]:
        _line(msp, mt_x + cx, mt_y, mt_x + cx, mt_y + 39, "TABLE")
    for hd, hx in [("里程", 11), ("設備", 35.5), ("距離m", 58.5), ("壓降%", 77)]:
        _text(msp, hd, mt_x + hx, mt_y + 36, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    shown_m = [c for c in circuits if not c["is_spare"]][:6]
    for i, c in enumerate(shown_m):
        ry = mt_y + 33 - (i + 1) * 5.5
        if i < len(shown_m) - 1:
            _line(msp, mt_x, ry, mt_x + mt_w, ry, "FRAME_THIN")
        _text(msp, c.get("mileage") or proj.get("panel_mileage", ""), mt_x + 11, ry + 2.7, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, c["description"][:5], mt_x + 35.5, ry + 2.7, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"{c['distance_m']:.1f}", mt_x + 58.5, ry + 2.7, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"{c['vd_pct']:.2f}%", mt_x + 77, ry + 2.7, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)

    # ---- Right: Main LCP Panel ----
    px, py, pw, ph = x0 + 92, 98.0, 306.0, 176.0
    _rect(msp, px, py, pw, ph, "FRAME")
    _text(msp, f"\"{proj['panel_name']}\" {proj['system_phase']}+1(E) {proj['system_voltage']}V CU BUS {sm['busbar_spec']}", px + 8, py + ph - 5.0, 2.0, "TITLE")

    # Main incomer + KS double-throw knife switch
    inc_x = px + 112.0
    _line(msp, inc_x, py + ph + 6, inc_x, py + ph - 9, "FEEDER")
    _rect(msp, inc_x - 7.5, py + ph - 19, 15.0, 10.0, "SYMBOL")
    _circle(msp, inc_x + 2.2, py + ph - 12, 0.55, "SYMBOL")
    _circle(msp, inc_x - 2.8, py + ph - 12, 0.55, "SYMBOL")
    _circle(msp, inc_x, py + ph - 16.8, 0.55, "SYMBOL")
    _line(msp, inc_x, py + ph - 16.2, inc_x + 2.0, py + ph - 12.4, "SYMBOL")
    _text(msp, f"閘刀切換 KS 3P {sm['ks_amp']}A", inc_x - 9.0, py + ph - 15.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
    if proj.get("has_generator"):
        _line(msp, px + 10, py + ph - 12, inc_x - 3.4, py + ph - 12, "FEEDER")
        _text(msp, f"備用發電機 {sm['dg_kw']}kW (停電時操作)", px + 52, py + ph - 9.2, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)

    _line(msp, inc_x, py + ph - 19, inc_x, py + ph - 32, "FEEDER")

    # Primary left (HRC + Surge Arrester) & upper-right (NFB + 1φ PTx3 zig-zag + 5 NFB branches + 3-2A/VS/VM)
    _draw_primary_branches(msp, proj, sm, inc_x, px, py, pw, ph)

    # Main NFB
    yb_main = _draw_v_breaker(msp, inc_x, py + ph - 32, 3, sm["main_nfb_at"], sm["main_nfb_af"], sm["main_nfb_icu"], False, 5.2)
    bus_y = py + ph - 58.0
    _line(msp, inc_x, yb_main, inc_x, bus_y, "FEEDER")

    # Split 220V main feeders vs 110V sub-bus feeders
    main_feeders = [c for c in circuits if c["voltage"] != 110 and not c.get("is_control_sub")]
    sub_feeders = [c for c in circuits if c["voltage"] == 110 or c.get("is_control_sub")]

    # Reserve rightmost ~68 mm for 110V sub-bus when sub_feeders exist
    sub_zone_w = max(len(sub_feeders) * 14.5 + 8.0, 56.0) if sub_feeders else 0.0
    avail_main_w = pw - 22.0 - sub_zone_w
    step_x = min(avail_main_w / max(len(main_feeders), 1), 20.5)
    start_x = px + 13.0
    sc_cx = None
    for idx, c in enumerate(main_feeders):
        if "電容器組" in (c.get("ctrl_modes") or ""):
            sc_cx = start_x + idx * step_x

    # Main CTx3 + AS + AM + APFR + PM metering chain
    _draw_main_ct_metering(msp, sm, inc_x, bus_y + 9.0, sc_cx=sc_cx)

    # Main Copper Busbar
    _line(msp, px + 8, bus_y, px + pw - 8, bus_y, "BUSBAR")
    _circle(msp, inc_x, bus_y, 0.45, "BUSBAR")

    for i, c in enumerate(main_feeders):
        cx = start_x + i * step_x
        if cx > px + pw - 10:
            break
        _circle(msp, cx, bus_y, 0.35, "BUSBAR")
        _line(msp, cx, bus_y, cx, bus_y - 5.0, "FEEDER")
        _text(msp, str(c["circuit_no"]), cx + 1.0, bus_y - 2.5, 2.0, "TEXT")
        if c["is_spare"]:
            _draw_v_breaker(msp, cx, bus_y - 5.0, c["nfb_poles"], 15, 100, "15kA", False, 4.6)
        else:
            y_bot = _draw_v_breaker(msp, cx, bus_y - 5.0, c["nfb_poles"], c["nfb_at"], c["nfb_af"], c["nfb_icu"], c["breaker_type"] == "ELCB", 4.6)
            _draw_feeder_control_detail(msp, cx, y_bot, py, c)

    # Draw authentic 1φ TR 3kVA 220/110V (double zig-zag E8007) + UPS + 110V Sub-busbar in clean right zone
    if sub_feeders:
        sub_w = max(len(sub_feeders) * 14.2, 42.0)
        sub_x0 = px + pw - sub_w - 8.0
        tr_cx = sub_x0 + sub_w * 0.45
        _circle(msp, tr_cx, bus_y, 0.35, "BUSBAR")
        _line(msp, tr_cx, bus_y, tr_cx, bus_y - 5.0, "FEEDER")
        yb_tr1 = _draw_v_breaker(msp, tr_cx, bus_y - 5.0, 2, sm["tr_nfb_at"], 100, "15kA", False, 4.4)
        _line(msp, tr_cx, yb_tr1, tr_cx, yb_tr1 - 5.5, "FEEDER")
        tr_top_y = yb_tr1 - 5.5
        msp.add_blockref("E8007", (tr_cx, tr_top_y), dxfattribs={"layer": "SYMBOL", "xscale": 8.0, "yscale": 8.0})
        _text(msp, f"1φTR {sm['tr_kva']}kVA", tr_cx - 5.5, tr_top_y - 2.2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
        tr_bot_y = tr_top_y - 8.0 * 0.55
        _line(msp, tr_cx, tr_bot_y, tr_cx, tr_bot_y - 3.8, "FEEDER")
        yb_tr2 = _draw_v_breaker(msp, tr_cx, tr_bot_y - 3.8, 2, sm["tr_nfb_at"], 100, "15kA", False, 4.4)
        _line(msp, tr_cx, yb_tr2, tr_cx, yb_tr2 - 3.8, "FEEDER")
        _rect(msp, tr_cx - 5.5, yb_tr2 - 7.8, 11.0, 4.0, "CONTROL")
        _text(msp, f"UPS {sm['ups_kva']}kVA", tr_cx, yb_tr2 - 5.8, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        sub_bus_y = yb_tr2 - 11.8
        _line(msp, tr_cx, yb_tr2 - 7.8, tr_cx, sub_bus_y, "FEEDER")
        _line(msp, sub_x0, sub_bus_y, sub_x0 + sub_w, sub_bus_y, "BUSBAR")
        _text(msp, "1φ2W+1(E) 110V", sub_x0 + sub_w, sub_bus_y + 2.0, 2.0, "TEXT", TextEntityAlignment.BOTTOM_RIGHT)
        for j, sc in enumerate(sub_feeders):
            scx = sub_x0 + 4.5 + j * 14.2
            _circle(msp, scx, sub_bus_y, 0.3, "BUSBAR")
            _line(msp, scx, sub_bus_y, scx, sub_bus_y - 3.2, "FEEDER")
            _text(msp, str(sc["circuit_no"]), scx + 0.8, sub_bus_y - 1.8, 2.0, "TEXT")
            sy_bot = _draw_v_breaker(msp, scx, sub_bus_y - 3.2, 2, sc["nfb_at"], sc["nfb_af"], "15kA", sc["breaker_type"] == "ELCB", 3.6)
            _line(msp, scx, sy_bot, scx, py + 15.0, "FEEDER")
            _text(msp, sc["description"][:4], scx, py + 11.2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
            _text(msp, f"{sc['kva']:.2f}", scx, py + 6.2, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)

    # Bottom SC & 16401-EE note strip inside panel
    _text(
        msp,
        f"SC({proj['pf_current']:.2f}→{proj['pf_target']:.2f}): Q={sm['sc_req_sys_kvar']}kVAR(@{proj['system_voltage']}V)→選用{sm['sc_unit_kvar']}×{sm['sc_steps']}kVAR(@{proj['sc_rated_voltage']}V) | 接地排50×6mm | 備用端子:{sm['spare_terminals']}點(≥15%)",
        px + pw / 2,
        py + 1.5,
        2.0,
        "CALC",
        TextEntityAlignment.BOTTOM_CENTER,
    )

    _draw_load_table(msp, x0, y0 + 1.5, 398.0, 60.0, circuits, sm, proj)


def _draw_building_mode(msp, data: Dict):
    proj = data["project"]
    circuits: List[Dict] = data["circuits"]
    sm = data["summary"]
    x0 = MARGIN_L
    y0 = MARGIN_B + (24.0 if proj.get("title_block") == "nantai_arch" else (26.0 if proj.get("title_block") == "v1_approved" else 0.0))

    _text(msp, f"{proj['panel_name']} 建築電氣單線系統圖 ({proj['system_phase']} {proj['system_voltage']}V)", x0 + 200, 280.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)

    px, py, pw, ph = x0 + 4, 126.0, 392.0, 146.0
    _rect(msp, px, py, pw, ph, "FRAME")

    in_x = px + 115.0
    _line(msp, in_x, py + ph + 6, in_x, py + ph - 10, "FEEDER")
    _text(msp, f"幹線 {sm['main_cable_label']}  壓降 {sm['main_vd_pct']:.2f}%", in_x + 5, py + ph - 5.5, 2.0, "TEXT")
    if proj.get("has_ats"):
        _rect(msp, in_x - 14, py + ph - 20, 28, 10, "CONTROL")
        _text(msp, "ATS 自動切換", in_x, py + ph - 15, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, in_x, py + ph - 20, in_x, py + ph - 32, "FEEDER")
    else:
        _line(msp, in_x, py + ph - 10, in_x, py + ph - 32, "FEEDER")

    # Primary left HRC/Arrester & right NFB + 1φPTx3 zig-zag + 5 NFB branches
    _draw_primary_branches(msp, proj, sm, in_x, px, py, pw, ph)

    yb_m = _draw_v_breaker(msp, in_x, py + ph - 32, 3, sm["main_nfb_at"], sm["main_nfb_af"], sm["main_nfb_icu"], False, 5.0)
    bus_y = py + ph - 58.0
    _line(msp, in_x, yb_m, in_x, bus_y, "FEEDER")
    _draw_main_ct_metering(msp, sm, in_x, bus_y + 9.0)

    _line(msp, px + 10, bus_y, px + pw - 10, bus_y, "BUSBAR")
    _text(msp, f"CU BUS {sm['busbar_spec']} (R紅/S黑/T藍/N白) 總負載 {sm['total_demand_kva']}kVA ({sm['main_current_a']}A)", px + 12, bus_y + 2.5, 2.0, "TEXT")

    n = max(len(circuits), 1)
    step_x = min((pw - 28.0) / n, 32.0)
    start_x = px + 20.0
    for i, c in enumerate(circuits):
        cx = start_x + i * step_x
        if cx > px + pw - 12:
            break
        _circle(msp, cx, bus_y, 0.35, "BUSBAR")
        _line(msp, cx, bus_y, cx, bus_y - 5.0, "FEEDER")
        _text(msp, str(c["circuit_no"]), cx + 1.0, bus_y - 2.5, 2.0, "TEXT")
        if c["is_spare"]:
            _draw_v_breaker(msp, cx, bus_y - 5.0, c["nfb_poles"], 15, 100, "15kA", False, 4.6)
        else:
            yb = _draw_v_breaker(msp, cx, bus_y - 5.0, c["nfb_poles"], c["nfb_at"], c["nfb_af"], c["nfb_icu"], c["breaker_type"] == "ELCB", 4.6)
            _draw_feeder_control_detail(msp, cx, yb, py, c)

    _text(
        msp,
        f"SC:{sm['sc_req_sys_kvar']}kVAR→選用 {sm['sc_unit_kvar']}×{sm['sc_steps']}kVAR (@{proj['sc_rated_voltage']}V) | TR:{sm['tr_kva']}kVA | 三相不平衡率:{sm['imbalance_pct']}% | 備用端子:{sm['spare_terminals']}點",
        px + pw / 2,
        py + 1.5,
        2.0,
        "CALC",
        TextEntityAlignment.BOTTOM_CENTER,
    )
    _draw_load_table(msp, x0 + 2, y0 + 1.5, 396.0, 88.0, circuits, sm, proj)


def _draw_load_table(msp, x: float, y: float, w: float, h: float, circuits: List[Dict], sm: Dict, proj: Dict):
    _rect(msp, x, y, w, h, "TABLE")
    headers = ["迴路", "負載名稱", "kVA", "電流A", "A相", "B相", "C相", "電壓/相線", "斷路器", "控制說明", "線徑/管徑", "壓降%"]
    ratios = [0.04, 0.125, 0.06, 0.055, 0.055, 0.055, 0.055, 0.08, 0.085, 0.145, 0.19, 0.055]
    col_x = [x]
    for r in ratios:
        col_x.append(col_x[-1] + w * r)
    for cx in col_x[1:-1]:
        _line(msp, cx, y, cx, y + h, "TABLE")

    hdr_h = 6.2
    sum_h = 6.2
    _line(msp, x, y + h - hdr_h, x + w, y + h - hdr_h, "TABLE")
    _line(msp, x, y + sum_h, x + w, y + sum_h, "TABLE")
    for idx, label in enumerate(headers):
        _text(msp, label, (col_x[idx] + col_x[idx + 1]) / 2, y + h - hdr_h / 2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    max_rows = min(len(circuits), int((h - hdr_h - sum_h) / 4.8))
    row_h = (h - hdr_h - sum_h) / max(max_rows, 1)
    for i in range(max_rows):
        c = circuits[i]
        ry = y + h - hdr_h - (i + 1) * row_h
        _line(msp, x, ry, x + w, ry, "FRAME_THIN")
        cm_short = (c.get("ctrl_modes") or "無").split("(")[0][:8]
        vals = [
            str(c["circuit_no"]),
            c["description"][:7],
            "-" if c["is_spare"] else f"{c['kva']:.2f}",
            "-" if c["is_spare"] else f"{c['current_a']:.1f}",
            "-" if c["is_spare"] else f"{c['load_a']:.2f}",
            "-" if c["is_spare"] else f"{c['load_b']:.2f}",
            "-" if c["is_spare"] else f"{c['load_c']:.2f}",
            f"{c['voltage']}V {c['phase']}",
            "備用" if c["is_spare"] else f"{c['breaker_type']} {c['nfb_poles']}P{c['nfb_at']}",
            "備用" if c["is_spare"] else cm_short,
            c["cable_label"],
            "-" if c["is_spare"] else f"{c['vd_pct']:.2f}%",
        ]
        for j, v in enumerate(vals):
            _text(msp, v, (col_x[j] + col_x[j + 1]) / 2, ry + row_h / 2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    tot_vals = [
        "合計",
        f"{proj['panel_name']}({sm['imbalance_pct']}%)",
        f"{sm['total_demand_kva']:.2f}",
        f"{sm['main_current_a']:.1f}",
        f"{sm['phase_a_kva']:.2f}",
        f"{sm['phase_b_kva']:.2f}",
        f"{sm['phase_c_kva']:.2f}",
        f"{proj['system_voltage']}V {proj['system_phase']}",
        f"NFB {sm['main_nfb_at']}AT",
        f"CT {sm['ct_ratio']}",
        sm["main_cable_label"],
        f"{sm['main_vd_pct']:.2f}%",
    ]
    for j, v in enumerate(tot_vals):
        _text(msp, v, (col_x[j] + col_x[j + 1]) / 2, y + sum_h / 2, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)


def generate_dxf(data: Dict, output_path: str | Path) -> Path:
    doc = ezdxf.new("R2018")
    _setup_doc(doc)
    ps = doc.layouts.get("Layout1")
    _draw_title_block(ps, data["project"])
    if data["project"].get("mode") == "building":
        _draw_building_mode(ps, data)
    else:
        _draw_lcp_mode(ps, data)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out)
    return out
