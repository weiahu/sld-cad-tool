"""AutoCAD LT 2025 compatible A3 Paper Space DXF generator using ezdxf."""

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
    # Paper space A3 text style: Microsoft JhengHei (msjh.ttc)
    if "MSJH" not in doc.styles:
        doc.styles.add("MSJH", font="msjh.ttc")
    doc.header["$TEXTSTYLE"] = "MSJH"
    doc.header["$INSUNITS"] = 4  # millimeters
    doc.header["$MEASUREMENT"] = 1  # metric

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

    # Configure Layout1 as A3 landscape (420 x 297 mm)
    layout = doc.layouts.get("Layout1")
    layout.page_setup(size=(SHEET_W, SHEET_H), margins=(0, 0, 0, 0), units="mm")


def _line(msp, x1, y1, x2, y2, layer="FEEDER"):
    msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": layer})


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
    t = msp.add_text(
        str(s),
        height=height,
        dxfattribs={"layer": layer, "style": "MSJH"},
    )
    t.set_placement((x, y), align=align)


def _draw_ground(msp, cx: float, cy: float, size: float = 3.0):
    _line(msp, cx, cy, cx, cy - size, "GROUND")
    _line(msp, cx - size, cy - size, cx + size, cy - size, "GROUND")
    _line(msp, cx - size * 0.65, cy - size * 1.45, cx + size * 0.65, cy - size * 1.45, "GROUND")
    _line(msp, cx - size * 0.3, cy - size * 1.9, cx + size * 0.3, cy - size * 1.9, "GROUND")


def _draw_breaker(msp, cx: float, cy: float, label_top: str, label_bot: str, is_elcb: bool = False):
    """Draw NFB / ELCB symbol vertically centered at (cx, cy).

    ELCB follows SZ-EE-PE-0002 item 23: two contacts + curved arc blade,
    followed below by a ZCT zig-zag coil crossed by two parallel horizontal bars.
    """
    _line(msp, cx, cy + 5.0, cx, cy + 2.4, "SYMBOL")
    _circle(msp, cx, cy + 2.4, 0.55, "SYMBOL")
    _circle(msp, cx, cy - 1.2, 0.55, "SYMBOL")
    # Curved breaker arc on the left connecting the two contacts
    msp.add_arc((cx - 0.1, cy + 0.6), 1.9, 105, 255, dxfattribs={"layer": "SYMBOL"})
    if is_elcb:
        # Vertical shaft through ZCT zone
        _line(msp, cx, cy - 1.75, cx, cy - 6.8, "SYMBOL")
        # Two parallel vertical side bars (rotated equivalent of horizontal bars in SZ-EE-PE-0002)
        _line(msp, cx - 1.2, cy - 2.3, cx - 1.2, cy - 6.0, "CONTROL")
        _line(msp, cx + 1.2, cy - 2.3, cx + 1.2, cy - 6.0, "CONTROL")
        # Zig-zag sensing coil (W-shape) crossing the feeder & side bars
        pts = [
            (cx - 2.1, cy - 2.6),
            (cx + 2.1, cy - 3.3),
            (cx - 2.1, cy - 4.0),
            (cx + 2.1, cy - 4.7),
            (cx - 2.1, cy - 5.4),
        ]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "CONTROL"})
        _line(msp, cx, cy - 6.8, cx, cy - 7.5, "SYMBOL")
    else:
        _line(msp, cx, cy - 1.75, cx, cy - 5.0, "SYMBOL")
    _text(msp, label_top, cx + 2.4, cy + 0.6, 2.0, "TEXT", TextEntityAlignment.LEFT)
    if label_bot:
        _text(msp, label_bot, cx + 2.4, cy - 2.0, 2.0, "TEXT", TextEntityAlignment.LEFT)


def _draw_aux_branch(msp, proj: Dict, inc_x: float, px: float, py: float, pw: float, ph: float, step_y: float = 5.2):
    """Draw upper-right primary auxiliary branch with HRC FUSE + PT transformer (○○) + 1P15 feeders."""
    aux_items = []
    if proj.get("aux_lighting", True):
        aux_items.append(("1P15", "盤內照明 10W LED×1(附微動)"))
    if proj.get("aux_temp_humid", True):
        aux_items.append(("1P15", "溫濕度控制模組×1"))
    if proj.get("aux_indicator", True):
        aux_items.append(("1P15", "電源指示燈 (R紅/S黑/T藍)"))
    if proj.get("aux_fan_heater", True):
        aux_items.append(("1P15", "風扇×2及150W電熱器×1"))
    if proj.get("aux_ctrl_power", True):
        aux_items.append(("1P15", "控制電源 (PT/3-2A/10kA)"))
    if not aux_items:
        return

    ax = px + pw - 96.0
    tap_y = py + ph - 12.0
    # Horizontal primary tap from incomer through HRC FUSE + PT transformer symbol (○○)
    pt_cx = ax - 19.0
    _line(msp, inc_x, tap_y, ax - 32.0, tap_y, "CONTROL")
    # HRC FUSE box
    _rect(msp, ax - 32.0, tap_y - 1.6, 8.0, 3.2, "SYMBOL")
    _line(msp, ax - 32.0, tap_y, ax - 24.0, tap_y, "SYMBOL")
    _text(msp, "HRC", ax - 28.0, tap_y + 3.2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, ax - 24.0, tap_y, pt_cx - 4.0, tap_y, "CONTROL")
    # PT Transformer interlocking circles (1φ PT×3, 220-110V 500VA)
    _circle(msp, pt_cx - 1.6, tap_y, 2.4, "SYMBOL")
    _circle(msp, pt_cx + 1.6, tap_y, 2.4, "SYMBOL")
    _text(msp, "1φPT×3", pt_cx, tap_y + 4.4, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, "500VA", pt_cx, tap_y - 4.4, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, pt_cx + 4.0, tap_y, ax - 6.0, tap_y, "CONTROL")

    # Vertical auxiliary bus feeding 1P15 breakers
    _line(msp, ax - 6.0, tap_y, ax - 6.0, tap_y - (len(aux_items) - 1) * step_y, "CONTROL")
    _text(msp, "一次側輔助分支 (16401-EE)", ax + 2.0, py + ph - 5.5, 2.0, "CONTROL")
    for idx, (at_lbl, desc_lbl) in enumerate(aux_items):
        ay = tap_y - idx * step_y
        _line(msp, ax - 6.0, ay, ax + 2.0, ay, "CONTROL")
        _rect(msp, ax + 2.0, ay - 1.4, 9.0, 2.8, "SYMBOL")
        _text(msp, at_lbl, ax + 6.5, ay, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, desc_lbl, ax + 13.0, ay, 2.0, "TEXT", TextEntityAlignment.LEFT)


def _draw_title_block(msp, proj: Dict):
    tb = proj.get("title_block", "v1_approved")
    if tb == "none":
        return

    # Outer border (A3 420x297)
    _rect(msp, 0, 0, SHEET_W, SHEET_H, "FRAME_THIN")
    _rect(msp, MARGIN_L, MARGIN_B, SHEET_W - MARGIN_L - MARGIN_R, SHEET_H - MARGIN_T - MARGIN_B, "FRAME")

    x0, y0 = MARGIN_L, MARGIN_B
    w_tot = SHEET_W - MARGIN_L - MARGIN_R  # 400 mm

    if tb == "v1_approved":
        # 第一版核定版 A3 bottom title strip (height 26 mm)
        th = 26.0
        _rect(msp, x0, y0, w_tot, th, "FRAME")
        cols = [0, 82, 102, 134, 152, 184, 214, 248, 344, w_tot]
        for c in cols[1:-1]:
            _line(msp, x0 + c, y0, x0 + c, y0 + th, "FRAME")
        # Horizontal rows
        for ry in [6.5, 13.0, 19.5]:
            _line(msp, x0 + 82, y0 + ry, x0 + 248, y0 + ry, "FRAME_THIN")
        _line(msp, x0, y0 + 13.0, x0 + 82, y0 + 13.0, "FRAME_THIN")
        _line(msp, x0 + 248, y0 + 6.5, x0 + 344, y0 + 6.5, "FRAME_THIN")

        # Content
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
        _text(msp, "版次/日期/說明", x0 + 231, y0 + 22.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "一", x0 + 220, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("rev_date", ""), x0 + 236, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

        _text(msp, proj.get("drawing_title", ""), x0 + 296, y0 + 16.5, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"圖號  {proj.get('drawing_no', '')}", x0 + 296, y0 + 3.2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

        _text(msp, "承攬廠商", x0 + 372, y0 + 21.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("contractor", ""), x0 + 372, y0 + 15.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "細設分包商", x0 + 372, y0 + 9.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("subcontractor", ""), x0 + 372, y0 + 4.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    else:
        # 南臺中淨水廠建築單線圖 A3 title strip (height 24 mm)
        th = 24.0
        _rect(msp, x0, y0, w_tot, th, "FRAME")
        cols = [0, 72, 162, 232, 312, w_tot]
        for c in cols[1:-1]:
            _line(msp, x0 + c, y0, x0 + c, y0 + th, "FRAME")
        _line(msp, x0 + 72, y0 + 12.0, x0 + w_tot, y0 + 12.0, "FRAME_THIN")

        _text(msp, proj.get("org_name", ""), x0 + 36, y0 + 12.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("project_name", ""), x0 + 117, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"圖名：{proj.get('drawing_title', '')}", x0 + 117, y0 + 6.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"圖號：{proj.get('drawing_no', '')}", x0 + 197, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"日期：{proj.get('rev_date', '')}", x0 + 197, y0 + 6.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("subcontractor", ""), x0 + 272, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"設計：{proj.get('designer', '')}  校核：{proj.get('reviewer', '')}", x0 + 272, y0 + 6.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "竣工圖 / 審查圖", x0 + 356, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "A3 1:1 圖紙空間", x0 + 356, y0 + 6.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)


def _draw_lcp_mode(msp, data: Dict):
    proj = data["project"]
    circuits: List[Dict] = data["circuits"]
    sm = data["summary"]
    x0, y0 = MARGIN_L, MARGIN_B + (26.0 if proj.get("title_block") == "v1_approved" else (24.0 if proj.get("title_block") == "nantai_arch" else 0.0))

    # Header titles (height 4.0 mm)
    _text(msp, f"\"{proj['panel_name']}\" 遠端監控站電力單線圖", x0 + 225, 281.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)

    # ---- Left: Utility Meter Box (WH) ----
    wh_x, wh_y = x0 + 10, 175.0
    _rect(msp, wh_x, wh_y, 50, 74, "FRAME")
    _text(msp, f"\"{proj['meter_box_name']}\" 台電箱盤", wh_x + 25, wh_y + 78, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, f"向台電申請 {proj['system_phase']} {proj['system_voltage']}V", wh_x + 25, wh_y + 84, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, wh_x + 25, wh_y + 74, wh_x + 25, wh_y + 62, "FEEDER")
    _draw_breaker(msp, wh_x + 25, wh_y + 57, f"3P {sm['main_nfb_at']}AT", f"{sm['main_nfb_af']}AF {sm['main_nfb_icu']}")
    _line(msp, wh_x + 25, wh_y + 52, wh_x + 25, wh_y + 42, "FEEDER")
    _circle(msp, wh_x + 25, wh_y + 37, 5.0, "SYMBOL")
    _text(msp, "WH", wh_x + 25, wh_y + 37, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, wh_x + 25, wh_y + 32, wh_x + 25, wh_y + 22, "FEEDER")
    _draw_breaker(msp, wh_x + 25, wh_y + 17, f"3P {sm['main_nfb_at']}AT", f"{sm['main_nfb_icu']}")
    _line(msp, wh_x + 25, wh_y + 12, wh_x + 25, wh_y, "FEEDER")
    _text(msp, sm["main_cable_label"], wh_x + 25, wh_y - 5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _draw_ground(msp, wh_x + 42, wh_y + 12, 2.5)
    _line(msp, wh_x + 25, wh_y + 12, wh_x + 42, wh_y + 12, "GROUND")

    # ---- Left-bottom: Station Mileage / Distance Table ----
    mt_x, mt_y = x0 + 6, 98.0
    mt_w = 88.0
    _text(msp, f"現場電源引接盤體對照表 ({proj['panel_name']})", mt_x + mt_w / 2, mt_y + 44, 2.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
    _rect(msp, mt_x, mt_y, mt_w, 40, "TABLE")
    _line(msp, mt_x, mt_y + 34, mt_x + mt_w, mt_y + 34, "TABLE")
    for cx in [22, 50, 70]:
        _line(msp, mt_x + cx, mt_y, mt_x + cx, mt_y + 40, "TABLE")
    _text(msp, "里程", mt_x + 11, mt_y + 37, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, "設備說明", mt_x + 36, mt_y + 37, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, "距離(m)", mt_x + 60, mt_y + 37, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, "壓降(%)", mt_x + 79, mt_y + 37, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    shown_m = [c for c in circuits if not c["is_spare"]][:6]
    for i, c in enumerate(shown_m):
        ry = mt_y + 34 - (i + 1) * 5.6
        if i < len(shown_m) - 1:
            _line(msp, mt_x, ry, mt_x + mt_w, ry, "FRAME_THIN")
        _text(msp, c.get("mileage") or proj.get("panel_mileage", ""), mt_x + 11, ry + 2.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, c["description"][:6], mt_x + 36, ry + 2.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"{c['distance_m']:.1f}", mt_x + 60, ry + 2.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"{c['vd_pct']:.2f}%", mt_x + 79, ry + 2.8, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)

    # ---- Right: Main LCP Panel Busbar & Branches ----
    px, py = x0 + 100, 102.0
    pw, ph = 294.0, 166.0
    _rect(msp, px, py, pw, ph, "FRAME")
    _text(msp, f"\"{proj['panel_name']}\" ({proj['system_phase']} {proj['system_voltage']}V)  主匯流排 CU BUS {sm['busbar_spec']}", px + pw / 2, py + ph - 5.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    # Incomer + optional Generator KS
    inc_x = px + pw * 0.42
    _line(msp, inc_x, py + ph + 8, inc_x, py + ph - 12, "FEEDER")
    if proj.get("has_generator"):
        _line(msp, px + 26, py + ph - 12, inc_x, py + ph - 12, "FEEDER")
        _text(msp, f"備用發電機 {sm['dg_kw']}kW (KS 切換)", px + 56, py + ph - 9.5, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    _draw_breaker(msp, inc_x, py + ph - 20, f"主斷路器 3P {sm['main_nfb_at']}AT", f"{sm['main_nfb_af']}AF / {sm['main_nfb_icu']}")
    _line(msp, inc_x, py + ph - 25, inc_x, py + ph - 44, "FEEDER")
    # Digital meter MFPM & PT/HRC (center above busbar)
    _rect(msp, inc_x + 24, py + ph - 36, 40, 12, "CONTROL")
    _text(msp, "MFPM (A,V,kW,kWH,PF,RS485)", inc_x + 44, py + ph - 30, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, inc_x, py + ph - 30, inc_x + 24, py + ph - 30, "CONTROL")

    # ---- Upper-Right: Primary Auxiliary Branch (HRC + 1φPT×3 + 16401-EE) ----
    _draw_aux_branch(msp, proj, inc_x, px, py, pw, ph, step_y=5.2)

    # Main Copper Busbar
    bus_y = py + ph - 44.0
    _line(msp, px + 8, bus_y, px + pw - 8, bus_y, "BUSBAR")

    # Branch circuits along the busbar
    n = max(len(circuits), 1)
    span_w = pw - 22.0
    step_x = min(span_w / n, 24.0)
    start_x = px + 14.0
    for i, c in enumerate(circuits):
        cx = start_x + i * step_x
        if cx > px + pw - 10:
            break
        _line(msp, cx, bus_y, cx, bus_y - 10, "FEEDER")
        _text(msp, str(c["circuit_no"]), cx + 1.2, bus_y - 3.5, 2.0, "TEXT", TextEntityAlignment.LEFT)
        if c["is_spare"]:
            _draw_breaker(msp, cx, bus_y - 15, "備用", "", False)
        else:
            _draw_breaker(
                msp,
                cx,
                bus_y - 15,
                f"{c['nfb_poles']}P{c['nfb_at']}",
                "",
                c["breaker_type"] == "ELCB",
            )
            _line(msp, cx, bus_y - 20, cx, py + 28, "FEEDER")
            # Control mode tag (PLC / CS / T / LS / 61F)
            cm = (c.get("ctrl_modes") or "").strip()
            if cm:
                tag_map = {"PLC": "PLC", "MANUAL": "CS", "TIMER": "T", "LIGHT": "LS", "LEVEL": "61F"}
                short_tags = "/".join(tag_map.get(k.strip().upper(), k.strip()) for k in cm.split(",") if k.strip())
                _text(msp, short_tags, cx, py + 31.5, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
            _circle(msp, cx, py + 23, 4.2, "SYMBOL")
            short = "M" if any(k in c["description"] for k in ("泵", "閥", "馬達")) else ("L" if "照明" in c["description"] or "燈" in c["description"] else "S")
            _text(msp, short, cx, py + 23, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
            _text(msp, c["description"][:4], cx, py + 14.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
            _text(msp, f"{c['kva']:.1f}", cx, py + 9.0, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)

    # SC & 16401-EE Calculation strip inside panel bottom
    _text(
        msp,
        f"SC({proj['pf_current']:.2f}→{proj['pf_target']:.2f}): Q={sm['sc_req_sys_kvar']}kVAR(@{proj['system_voltage']}V)→選用{sm['sc_unit_kvar']}×{sm['sc_steps']}kVAR(@{proj['sc_rated_voltage']}V) | TR:{sm['tr_kva']}kVA | UPS:{sm['ups_kva']}kVA | 接地排:50×6mm | 備用端子:{sm['spare_terminals']}點(≥15%)",
        px + pw / 2,
        py + 2.2,
        2.0,
        "CALC",
        TextEntityAlignment.BOTTOM_CENTER,
    )

    # ---- Bottom Load Schedule Table ----
    _draw_load_table(msp, x0, y0 + 2.0, 398.0, 62.0, circuits, sm, proj)


def _draw_building_mode(msp, data: Dict):
    proj = data["project"]
    circuits: List[Dict] = data["circuits"]
    sm = data["summary"]
    x0, y0 = MARGIN_L, MARGIN_B + (24.0 if proj.get("title_block") == "nantai_arch" else (26.0 if proj.get("title_block") == "v1_approved" else 0.0))

    _text(msp, f"{proj['panel_name']} 建築電氣單線系統圖 ({proj['system_phase']} {proj['system_voltage']}V)", x0 + 200, 279.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)

    # Top busbar panel area
    px, py = x0 + 8, 128.0
    pw, ph = 384.0, 140.0
    _rect(msp, px, py, pw, ph, "FRAME")

    in_x = px + 62
    _line(msp, in_x, py + ph + 8, in_x, py + ph - 14, "FEEDER")
    _text(msp, f"幹線 {sm['main_cable_label']}  壓降 {sm['main_vd_pct']:.2f}%", in_x + 5, py + ph - 6, 2.0, "TEXT")
    if proj.get("has_ats"):
        _rect(msp, in_x - 16, py + ph - 26, 32, 12, "CONTROL")
        _text(msp, "ATS 自動切換", in_x, py + ph - 20, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, in_x, py + ph - 26, in_x, py + ph - 38, "FEEDER")
    else:
        _draw_breaker(msp, in_x, py + ph - 22, f"主 {sm['main_nfb_at']}AT", f"{sm['main_nfb_icu']}")
        _line(msp, in_x, py + ph - 27, in_x, py + ph - 38, "FEEDER")

    # ---- Upper-Right: Primary Auxiliary Branch (HRC + 1φPT×3 + 16401-EE) for Building Mode ----
    _draw_aux_branch(msp, proj, in_x, px, py, pw, ph, step_y=5.0)

    bus_y = py + ph - 40.0
    _line(msp, px + 10, bus_y, px + pw - 10, bus_y, "BUSBAR")
    _text(msp, f"CU BUS BAR {sm['busbar_spec']}  總負載 {sm['total_demand_kva']} kVA ({sm['main_current_a']} A)", px + 12, bus_y + 3.0, 2.0, "TEXT")

    # Branches
    n = max(len(circuits), 1)
    step_x = min((pw - 30.0) / n, 32.0)
    start_x = px + 22.0
    for i, c in enumerate(circuits):
        cx = start_x + i * step_x
        if cx > px + pw - 12:
            break
        _line(msp, cx, bus_y, cx, bus_y - 14, "FEEDER")
        _text(msp, str(c["circuit_no"]), cx, bus_y - 2.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _draw_breaker(msp, cx, bus_y - 19, f"{c['nfb_poles']}P{c['nfb_at']}" if not c["is_spare"] else "備用", "", c["breaker_type"] == "ELCB")
        if not c["is_spare"]:
            _line(msp, cx, bus_y - 24, cx, py + 28, "FEEDER")
            _text(msp, c["phase_tag"], cx, py + 21, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)
            _text(msp, c["description"][:5], cx, py + 13, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
            _text(msp, f"{c['cable_mm2']}mm2", cx, py + 6.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    # SC Summary strip inside panel
    _text(
        msp,
        f"SC 功因改善：{sm['sc_req_sys_kvar']}kVAR(@{proj['system_voltage']}V) → 選用 {sm['sc_unit_kvar']}kVAR×{sm['sc_steps']} (@{proj['sc_rated_voltage']}V)  |  TR:{sm['tr_kva']}kVA  |  三相不平衡率:{sm['imbalance_pct']}%",
        px + pw / 2,
        py + 1.5,
        2.0,
        "CALC",
        TextEntityAlignment.BOTTOM_CENTER,
    )

    # Bottom structured schedule table
    _draw_load_table(msp, x0 + 2, y0 + 2.0, 396.0, 90.0, circuits, sm, proj)


def _draw_load_table(msp, x: float, y: float, w: float, h: float, circuits: List[Dict], sm: Dict, proj: Dict):
    _rect(msp, x, y, w, h, "TABLE")
    headers = ["迴路", "負載名稱", "容量(kVA)", "電流(A)", "A相(kVA)", "B相(kVA)", "C相(kVA)", "電壓/相線", "斷路器", "線徑/管徑", "壓降%"]
    ratios = [0.045, 0.145, 0.075, 0.065, 0.065, 0.065, 0.065, 0.09, 0.09, 0.225, 0.07]
    col_x = [x]
    for r in ratios:
        col_x.append(col_x[-1] + w * r)
    for cx in col_x[1:-1]:
        _line(msp, cx, y, cx, y + h, "TABLE")

    # Header row + summary row + visible data rows
    hdr_h = 6.5
    sum_h = 6.5
    _line(msp, x, y + h - hdr_h, x + w, y + h - hdr_h, "TABLE")
    _line(msp, x, y + sum_h, x + w, y + sum_h, "TABLE")
    for idx, label in enumerate(headers):
        _text(msp, label, (col_x[idx] + col_x[idx + 1]) / 2, y + h - hdr_h / 2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    max_rows = min(len(circuits), int((h - hdr_h - sum_h) / 5.0))
    row_h = (h - hdr_h - sum_h) / max(max_rows, 1)
    for i in range(max_rows):
        c = circuits[i]
        ry = y + h - hdr_h - (i + 1) * row_h
        _line(msp, x, ry, x + w, ry, "FRAME_THIN")
        vals = [
            str(c["circuit_no"]),
            c["description"][:8],
            "-" if c["is_spare"] else f"{c['kva']:.2f}",
            "-" if c["is_spare"] else f"{c['current_a']:.1f}",
            "-" if c["is_spare"] else f"{c['load_a']:.2f}",
            "-" if c["is_spare"] else f"{c['load_b']:.2f}",
            "-" if c["is_spare"] else f"{c['load_c']:.2f}",
            f"{c['voltage']}V {c['phase']}",
            "備用" if c["is_spare"] else f"{c['breaker_type']} {c['nfb_poles']}P{c['nfb_at']}",
            c["cable_label"],
            "-" if c["is_spare"] else f"{c['vd_pct']:.2f}%",
        ]
        for j, v in enumerate(vals):
            _text(msp, v, (col_x[j] + col_x[j + 1]) / 2, ry + row_h / 2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    # Summary row
    tot_vals = [
        "合計",
        f"{proj['panel_name']} (不平衡{sm['imbalance_pct']}%)",
        f"{sm['total_demand_kva']:.2f}",
        f"{sm['main_current_a']:.1f}",
        f"{sm['phase_a_kva']:.2f}",
        f"{sm['phase_b_kva']:.2f}",
        f"{sm['phase_c_kva']:.2f}",
        f"{proj['system_voltage']}V {proj['system_phase']}",
        f"NFB {sm['main_nfb_at']}AT",
        sm["main_cable_label"],
        f"{sm['main_vd_pct']:.2f}%",
    ]
    for j, v in enumerate(tot_vals):
        _text(msp, v, (col_x[j] + col_x[j + 1]) / 2, y + sum_h / 2, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)


def generate_dxf(data: Dict, output_path: str | Path) -> Path:
    doc = ezdxf.new("R2018")
    _setup_doc(doc)
    # Draw strictly in Paper Space (Layout1, A3 420x297 mm, 1:1)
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
