"""AutoCAD LT 2025 A3 1:1 Model Space & Paper Space DXF generator with 2-circuit ATS, PT-VS-APFR loop, panel boundary, and Sub-Panels."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import ezdxf
from ezdxf.enums import TextEntityAlignment

SHEET_W = 420.0
SHEET_H = 297.0
SHEET_STEP_X = 460.0
MARGIN_L = 12.0
MARGIN_R = 8.0
MARGIN_T = 8.0
MARGIN_B = 8.0


class _OffsetText:
    """Proxy wrapping an ezdxf Text entity so set_placement applies Model Space sheet offset (dx, dy)."""

    def __init__(self, text_ent, dx: float, dy: float) -> None:
        self._t = text_ent
        self._dx = dx
        self._dy = dy

    def set_placement(self, p1, p2=None, align=None):
        p1_off = (p1[0] + self._dx, p1[1] + self._dy)
        p2_off = (p2[0] + self._dx, p2[1] + self._dy) if p2 is not None else None
        return self._t.set_placement(p1_off, p2_off, align=align)

    def __getattr__(self, name: str):
        return getattr(self._t, name)


class _OffsetTarget:
    """Target wrapper placing 1:1 A3 sheets (420x297 mm) side-by-side in Model Space."""

    def __init__(self, msp, dx: float = 0.0, dy: float = 0.0) -> None:
        self._msp = msp
        self.dx = dx
        self.dy = dy

    def add_line(self, start, end, dxfattribs=None):
        return self._msp.add_line(
            (start[0] + self.dx, start[1] + self.dy),
            (end[0] + self.dx, end[1] + self.dy),
            dxfattribs=dxfattribs,
        )

    def add_lwpolyline(self, points, dxfattribs=None, close: bool = False):
        pts = [(p[0] + self.dx, p[1] + self.dy, *p[2:]) for p in points]
        return self._msp.add_lwpolyline(pts, close=close, dxfattribs=dxfattribs)

    def add_circle(self, center, radius: float, dxfattribs=None):
        return self._msp.add_circle((center[0] + self.dx, center[1] + self.dy), radius, dxfattribs=dxfattribs)

    def add_arc(self, center, radius: float, start_angle: float, end_angle: float, dxfattribs=None):
        return self._msp.add_arc(
            (center[0] + self.dx, center[1] + self.dy),
            radius,
            start_angle,
            end_angle,
            dxfattribs=dxfattribs,
        )

    def add_text(self, text: str, height: float = 2.0, dxfattribs=None):
        att = dict(dxfattribs or {})
        if "height" not in att:
            att["height"] = height
        t = self._msp.add_text(text, dxfattribs=att)
        return _OffsetText(t, self.dx, self.dy)

    def add_blockref(self, name: str, insert, dxfattribs=None):
        return self._msp.add_blockref(name, (insert[0] + self.dx, insert[1] + self.dy), dxfattribs=dxfattribs)


def _setup_1to1_paper_layout(layout, sheet_dx: float = 0.0) -> None:
    """Configure an A3 (420x297 mm) Paper Space layout with a locked 1:1 viewport to Model Space."""
    layout.page_setup(size=(SHEET_W, SHEET_H), margins=(0, 0, 0, 0), units="mm", scale=(1, 1))
    vp = layout.add_viewport(
        center=(SHEET_W / 2.0, SHEET_H / 2.0),
        size=(SHEET_W, SHEET_H),
        view_center_point=(sheet_dx + SHEET_W / 2.0, SHEET_H / 2.0),
        view_height=SHEET_H,
        status=2,
        dxfattribs={"layer": "VIEWPORTS"},
    )
    vp.dxf.flags = int(vp.dxf.flags) | 16384  # Bit 0x4000: Lock viewport display at 1:1


def _setup_doc(doc: ezdxf.document.Drawing) -> None:
    if "MSJH" not in doc.styles:
        doc.styles.add("MSJH", font="msjh.ttc")
    doc.header["$TEXTSTYLE"] = "MSJH"
    doc.header["$DIMSTYLE"] = "Standard"
    doc.header["$INSUNITS"] = 4
    doc.header["$MEASUREMENT"] = 1
    doc.header["$TILEMODE"] = 0
    doc.header["$LIMMIN"] = (0.0, 0.0)
    doc.header["$LIMMAX"] = (SHEET_W, SHEET_H)
    doc.header["$PLIMMIN"] = (0.0, 0.0)
    doc.header["$PLIMMAX"] = (SHEET_W, SHEET_H)
    doc.header["$LTSCALE"] = 1.0
    doc.header["$CELTSCALE"] = 1.0
    doc.header["$PSLTSCALE"] = 1
    doc.header["$DIMSCALE"] = 1.0
    doc.header["$DIMLFAC"] = 1.0

    for vport in doc.viewports.get_config("*Active"):
        vport.dxf.center = (SHEET_W / 2.0, SHEET_H / 2.0)
        vport.dxf.height = 315.0
        vport.dxf.aspect_ratio = SHEET_W / SHEET_H

    vp_lay = doc.layers.get("VIEWPORTS") if "VIEWPORTS" in doc.layers else doc.layers.add("VIEWPORTS", color=8)
    vp_lay.dxf.plot = 0

    if "DASHED2" not in doc.linetypes:
        doc.linetypes.add("DASHED2", pattern=[3.0, 1.8, -1.2])
    if "PHANTOM2" not in doc.linetypes:
        doc.linetypes.add("PHANTOM2", pattern=[6.0, 3.6, -1.0, 0.4, -1.0])

    layers = [
        ("FRAME", 7, 0.35),
        ("FRAME_THIN", 8, 0.13),
        ("PANEL_BOX", 3, 0.20),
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


def _register_dwg_blocks(doc: ezdxf.document.Drawing) -> None:
    # E8015: NFB (2 contacts + right arc)
    if "E8015" not in doc.blocks:
        b = doc.blocks.new(name="E8015")
        b.add_circle((0.0, -0.075), 0.075, dxfattribs={"layer": "SYMBOL"})
        b.add_circle((0.0, -0.675), 0.075, dxfattribs={"layer": "SYMBOL"})
        b.add_arc((-0.075, -0.375), 0.325, 297.3, 62.7, dxfattribs={"layer": "SYMBOL"})

    # E8016: ELCB (NFB + ZCT zig-zag + right trip feedback arrow into arc)
    if "E8016" not in doc.blocks:
        b = doc.blocks.new(name="E8016")
        b.add_circle((0.0, -0.075), 0.075, dxfattribs={"layer": "SYMBOL"})
        b.add_circle((0.0, -0.675), 0.075, dxfattribs={"layer": "SYMBOL"})
        b.add_arc((-0.075, -0.375), 0.325, 297.3, 62.7, dxfattribs={"layer": "SYMBOL"})
        for p1, p2, lay in [
            ((0.250, -0.375), (0.400, -0.375), "CONTROL"),
            ((0.250, -0.375), (0.315, -0.338), "CONTROL"),
            ((0.250, -0.375), (0.315, -0.413), "CONTROL"),
            ((0.150, -0.875), (-0.250, -0.875), "CONTROL"),
            ((-0.250, -0.875), (0.150, -0.975), "CONTROL"),
            ((0.150, -0.975), (-0.250, -1.075), "CONTROL"),
            ((-0.250, -1.075), (0.400, -1.075), "CONTROL"),
            ((0.400, -1.075), (0.400, -0.375), "CONTROL"),
            ((0.0, -0.750), (0.0, -1.200), "SYMBOL"),
        ]:
            b.add_line(p1, p2, dxfattribs={"layer": lay})

    # E8007: Double zig-zag transformer winding (1φ TR / 3φ TR)
    if "E8007" not in doc.blocks:
        b = doc.blocks.new(name="E8007")
        top_pts = [(-0.6, 0.0), (-0.45, -0.2), (-0.3, 0.0), (-0.15, -0.2), (0.0, 0.0), (0.15, -0.2), (0.3, 0.0), (0.45, -0.2), (0.6, 0.0)]
        bot_pts = [(-0.6, -0.55), (-0.45, -0.35), (-0.3, -0.55), (-0.15, -0.35), (0.0, -0.55), (0.15, -0.35), (0.3, -0.55), (0.45, -0.35), (0.6, -0.55)]
        b.add_lwpolyline(top_pts, dxfattribs={"layer": "SYMBOL"})
        b.add_lwpolyline(bot_pts, dxfattribs={"layer": "SYMBOL"})

    # E8022: Authentic J-003-008 / CNS #28 Potential Transformer (PT 比壓器):
    # Two vertical W-coils facing each other horizontally (>  <) inline on y=0!
    if "E8022" not in doc.blocks:
        b = doc.blocks.new(name="E8022")
        b.add_lwpolyline([(0.0, -0.15), (0.15, -0.075), (0.0, 0.0), (0.15, 0.075), (0.0, 0.15)], dxfattribs={"layer": "SYMBOL"})
        b.add_lwpolyline([(0.35, -0.15), (0.20, -0.075), (0.35, 0.0), (0.20, 0.075), (0.35, 0.15)], dxfattribs={"layer": "SYMBOL"})

    # E8025: CT zig-zag winding on vertical feeder
    if "E8025" not in doc.blocks:
        b = doc.blocks.new(name="E8025")
        b.add_lwpolyline([(0.25, 0.0), (-0.25, -0.125), (0.25, -0.25), (-0.25, -0.375), (0.25, -0.5)], dxfattribs={"layer": "SYMBOL"})
        b.add_line((0.0, -0.5), (0.0, 0.0), dxfattribs={"layer": "FEEDER"})

    # E8021_2: HRC FUSE
    if "E8021_2" not in doc.blocks:
        b = doc.blocks.new(name="E8021_2")
        b.add_lwpolyline([(0.0, 0.11), (0.44, 0.11), (0.44, -0.11), (0.0, -0.11), (0.0, 0.11)], dxfattribs={"layer": "SYMBOL"})
        b.add_line((0.11, -0.11), (0.11, 0.11), dxfattribs={"layer": "SYMBOL"})
        b.add_line((0.33, -0.11), (0.33, 0.11), dxfattribs={"layer": "SYMBOL"})

    # E8203: Pilot Lamp (R)
    if "E8203" not in doc.blocks:
        b = doc.blocks.new(name="E8203")
        b.add_circle((0.325, 0.0), 0.22, dxfattribs={"layer": "SYMBOL"})
        for p1, p2 in [((0.502, 0.177), (0.595, 0.270)), ((0.148, 0.177), (0.055, 0.270)), ((0.148, -0.177), (0.055, -0.270)), ((0.502, -0.177), (0.595, -0.270))]:
            b.add_line(p1, p2, dxfattribs={"layer": "SYMBOL"})
        t = b.add_text("R", height=0.22, dxfattribs={"layer": "TEXT", "style": "MSJH"})
        t.set_placement((0.325, 0.0), align=TextEntityAlignment.MIDDLE_CENTER)

    # OUTLET_220: 220專用專插 (concentric triangles in circle)
    if "OUTLET_220" not in doc.blocks:
        b = doc.blocks.new(name="OUTLET_220")
        b.add_circle((0.0, 0.0), 1.0, dxfattribs={"layer": "SYMBOL"})
        for r in (0.95, 0.65, 0.35):
            b.add_lwpolyline([(0.0, r), (-0.866 * r, -0.5 * r), (0.866 * r, -0.5 * r), (0.0, r)], dxfattribs={"layer": "SYMBOL"})

    # TERM_C2: c2 outgoing cable terminal on panel border (⊘)
    if "TERM_C2" not in doc.blocks:
        b = doc.blocks.new(name="TERM_C2")
        b.add_circle((0.0, 0.0), 0.68, dxfattribs={"layer": "SYMBOL"})
        b.add_line((-0.56, -0.56), (0.56, 0.56), dxfattribs={"layer": "SYMBOL"})

    # PANEL_PDP: Power Sub-Distribution Panel (⊠ enlarged)
    if "PANEL_PDP" not in doc.blocks:
        b = doc.blocks.new(name="PANEL_PDP")
        b.add_lwpolyline([(-4.0, 0.0), (4.0, 0.0), (4.0, -4.8), (-4.0, -4.8), (-4.0, 0.0)], dxfattribs={"layer": "SYMBOL"})
        b.add_line((-4.0, 0.0), (4.0, -4.8), dxfattribs={"layer": "SYMBOL"})
        b.add_line((-4.0, -4.8), (4.0, 0.0), dxfattribs={"layer": "SYMBOL"})

    # PANEL_LDP: Lighting Sub-Distribution Panel (◢ enlarged)
    if "PANEL_LDP" not in doc.blocks:
        b = doc.blocks.new(name="PANEL_LDP")
        b.add_lwpolyline([(-4.0, 0.0), (4.0, 0.0), (4.0, -4.8), (-4.0, -4.8), (-4.0, 0.0)], dxfattribs={"layer": "SYMBOL"})
        b.add_line((-4.0, -4.8), (4.0, 0.0), dxfattribs={"layer": "SYMBOL"})
        hatch = b.add_hatch(color=3, dxfattribs={"layer": "SYMBOL"})
        hatch.paths.add_polyline_path([(-4.0, -4.8), (4.0, -4.8), (4.0, 0.0), (-4.0, -4.8)])

    # LOAD_HEATER: Electric Heater / Hand Dryer ([H] enlarged)
    if "LOAD_HEATER" not in doc.blocks:
        b = doc.blocks.new(name="LOAD_HEATER")
        b.add_lwpolyline([(-2.7, 0.0), (2.7, 0.0), (2.7, -4.8), (-2.7, -4.8), (-2.7, 0.0)], dxfattribs={"layer": "SYMBOL"})
        t = b.add_text("H", height=2.0, dxfattribs={"layer": "TEXT", "style": "MSJH"})
        t.set_placement((0.0, -2.4), align=TextEntityAlignment.MIDDLE_CENTER)


def _line(msp, x1, y1, x2, y2, layer="FEEDER", linetype=None):
    att = {"layer": layer}
    if linetype:
        att["linetype"] = linetype
    msp.add_line((x1, y1), (x2, y2), dxfattribs=att)


def _rect(msp, x, y, w, h, layer="FRAME", linetype=None):
    att = {"layer": layer}
    if linetype:
        att["linetype"] = linetype
    pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
    msp.add_lwpolyline(pts, dxfattribs=att)


def _circle(msp, cx, cy, r, layer="SYMBOL"):
    msp.add_circle((cx, cy), r, dxfattribs={"layer": layer})


def _dot(msp, cx, cy, r=0.42, layer="CONTROL"):
    msp.add_circle((cx, cy), r, dxfattribs={"layer": layer})
    msp.add_circle((cx, cy), r * 0.5, dxfattribs={"layer": layer})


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


def _draw_ground_bar_e8054(msp, x_box_right: float, y_pos: float, gnd_mm2: str = "14"):
    """Draw authentic enlarged E8054 2-hole panel ground terminal bar [o o] inside panel connecting to outside ground."""
    _rect(msp, x_box_right - 8.6, y_pos - 1.5, 7.0, 3.0, "GROUND")
    _circle(msp, x_box_right - 6.8, y_pos, 0.70, "GROUND")
    _circle(msp, x_box_right - 3.4, y_pos, 0.70, "GROUND")
    _line(msp, x_box_right - 1.6, y_pos, x_box_right + 4.0, y_pos, "GROUND")
    _draw_ground(msp, x_box_right + 4.0, y_pos, 2.0)
    _text(msp, f"E{gnd_mm2}(R<10Ω)", x_box_right - 1.5, y_pos + 3.2, 2.0, "TEXT", TextEntityAlignment.BOTTOM_RIGHT)


def _draw_breaker_fraction(
    msp,
    x_left: float,
    fy: float,
    poles: int,
    at: int,
    af: int,
    inline_icu: str = "",
) -> float:
    """Draw authentic reference stacked fraction: P  (AT — / — AF) [inline_icu], returning right edge x."""
    at_s, af_s = str(at), str(af)
    bar_w = max(len(at_s), len(af_s)) * 1.35 + 1.0
    _text(msp, str(poles), x_left, fy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_LEFT)
    fx1 = x_left + 1.65
    fx2 = fx1 + bar_w
    fx_mid = (fx1 + fx2) / 2.0
    _line(msp, fx1, fy, fx2, fy, "TEXT")
    _text(msp, at_s, fx_mid, fy + 1.35, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, af_s, fx_mid, fy - 1.35, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    xr = fx2
    if inline_icu:
        _text(msp, inline_icu, fx2 + 0.75, fy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_LEFT)
        xr = fx2 + 0.75 + len(inline_icu) * 1.35
    return xr


def _draw_v_breaker(msp, cx: float, y_top: float, poles: int, at: int, af: int, icu: str, is_elcb: bool = False, scale: float = 7.2) -> float:
    bname = "E8016" if is_elcb else "E8015"
    msp.add_blockref(bname, (cx, y_top), dxfattribs={"layer": "SYMBOL", "xscale": scale, "yscale": scale})
    rx = cx + scale * 0.43
    fy = y_top - 1.85
    _draw_breaker_fraction(msp, rx, fy, poles, at, af)
    _text(msp, icu, rx + 0.35, fy - 3.75, 2.0, "TEXT", TextEntityAlignment.MIDDLE_LEFT)
    if is_elcb:
        _text(msp, "300mA", rx + 0.35, fy - 6.0, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_LEFT)
        _text(msp, "0.1sec", rx + 0.35, fy - 8.2, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_LEFT)
        return y_top - scale * 1.20
    return y_top - scale * 0.75


def _draw_h_nfb(msp, x_left: float, cy: float, poles: int, at: int, af: int, icu: str, scale: float = 6.6) -> float:
    msp.add_blockref("E8015", (x_left, cy), dxfattribs={"layer": "SYMBOL", "xscale": scale, "yscale": scale, "rotation": 90.0})
    w = scale * 0.75
    _draw_breaker_fraction(msp, x_left + w + 0.35, cy + 2.35, poles, at, af, inline_icu=icu)
    return x_left + w


def _draw_dual_source_ats(msp, cx: float, y_top: float, sm: Dict, proj: Dict) -> float:
    """Draw compact 2-Primary-Circuit ATS (Normal Utility N.C + Emergency Generator N.O + M/E Interlock) with stacked fraction specs."""
    dx = 7.0
    nx = cx - dx
    ex = cx + dx
    ats_w = 24.0
    ats_h = 9.2
    ats_top = y_top - 2.0
    ats_bot = ats_top - ats_h

    # Compact primary breaker scale inside the 2-circuit incomer header
    b_sc = 4.6
    b_ytop = ats_top + 6.4

    # Circuit 1 (Left): Utility Normal feeder + NFB-N (fraction placed to the LEFT so center stays clean)
    _line(msp, nx, ats_top + 12.6, nx, b_ytop, "FEEDER")
    _text(msp, f"台電市電 {sm['main_cable_label']}", nx - 2.2, ats_top + 11.4, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
    msp.add_blockref("E8015", (nx, b_ytop), dxfattribs={"layer": "SYMBOL", "xscale": b_sc, "yscale": b_sc})
    _draw_breaker_fraction(msp, nx - 11.2, b_ytop - 1.55, sm["ats_poles"], sm["main_nfb_at"], sm["main_nfb_af"])
    _text(msp, sm["main_nfb_icu"], nx - 10.6, b_ytop - 4.7, 2.0, "TEXT", TextEntityAlignment.MIDDLE_LEFT)
    yb_n = b_ytop - b_sc * 0.75
    _line(msp, nx, yb_n, nx, ats_top - 2.2, "FEEDER")

    # Circuit 2 (Right): Emergency Diesel Generator (G) + FR cable + NFB-E (fraction placed to the RIGHT)
    g_r = 2.8
    g_cy = ats_top + 10.8
    _circle(msp, ex, g_cy, g_r, "SYMBOL")
    _text(msp, "G", ex, g_cy, 2.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, f"緊急發電機 {sm['dg_kw']}kW", ex + g_r + 1.4, g_cy + 1.3, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_LEFT)
    _text(msp, f"FR耐燃 {sm['emg_cable_label']}", ex + g_r + 1.4, g_cy - 1.6, 2.0, "TEXT", TextEntityAlignment.MIDDLE_LEFT)
    _line(msp, ex, g_cy - g_r, ex, b_ytop, "FEEDER")
    msp.add_blockref("E8015", (ex, b_ytop), dxfattribs={"layer": "SYMBOL", "xscale": b_sc, "yscale": b_sc})
    _draw_breaker_fraction(msp, ex + b_sc * 0.43, b_ytop - 1.55, sm["ats_poles"], sm["main_nfb_at"], sm["main_nfb_af"], inline_icu=sm["main_nfb_icu"])
    yb_e = b_ytop - b_sc * 0.75
    _line(msp, ex, yb_e, ex, ats_top - 2.2, "FEEDER")

    # Compact ATS Enclosure Box (24.0 x 9.2 mm, fits cleanly above HRC & PT branches!)
    _rect(msp, cx - ats_w / 2.0, ats_bot, ats_w, ats_h, "CONTROL")
    _circle(msp, nx, ats_top - 2.6, 0.62, "SYMBOL")
    _circle(msp, ex, ats_top - 2.6, 0.62, "SYMBOL")
    _circle(msp, cx, ats_bot + 2.0, 0.62, "SYMBOL")
    _text(msp, "N.C", nx - 1.1, ats_top - 2.6, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
    _text(msp, "N.O", ex + 1.1, ats_top - 2.6, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_LEFT)
    _line(msp, cx, ats_bot + 2.6, nx + 0.5, ats_top - 3.2, "SYMBOL")
    _line(msp, nx + 1.2, ats_top - 4.7, ex - 1.2, ats_top - 4.7, "CONTROL", "DASHED2")
    _text(msp, "M/E連鎖", cx, ats_top - 6.8, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)

    # ATS Specification in stacked fraction format to the LEFT of the box:  ATS  P (AT/AF)
    ats_fy = ats_bot + ats_h / 2.0 + 2.2
    _text(msp, "ATS", cx - ats_w / 2.0 - 14.5, ats_fy, 2.0, "TITLE", TextEntityAlignment.MIDDLE_RIGHT)
    _draw_breaker_fraction(msp, cx - ats_w / 2.0 - 13.5, ats_fy, sm["ats_poles"], sm["main_nfb_at"], sm["main_nfb_af"])
    _text(msp, sm["main_nfb_icu"], cx - ats_w / 2.0 - 13.1, ats_fy - 3.6, 2.0, "TEXT", TextEntityAlignment.MIDDLE_LEFT)

    # Compact start signal dashed wire routing cleanly right of NFB-E fraction up to (G)
    sig_x = ex + 16.5
    _line(msp, cx + ats_w / 2.0, ats_top - 2.6, sig_x, ats_top - 2.6, "CONTROL", "DASHED2")
    _line(msp, sig_x, ats_top - 2.6, sig_x, g_cy - 1.4, "CONTROL", "DASHED2")
    _text(msp, "停電啟動", cx + ats_w / 2.0 + 1.0, ats_top - 4.8, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_LEFT)

    _line(msp, cx, ats_bot + 1.4, cx, ats_bot - 1.5, "FEEDER")
    return ats_bot - 1.5


def _draw_primary_and_metering(
    msp,
    proj: Dict,
    sm: Dict,
    inc_x: float,
    tap_y: float,
    ct_y: float,
    sc_cx: float | None = None,
    compact: bool = False,
):
    """Draw authentic J-003-008 Primary Branches + Compact E8022 (> <) PT + Enlarged VS/VM -> APFR & PM + CT/AS/AM."""
    # 1. Left branch: Enlarged HRC FUSE x3 -> 100kA/相x3 Surge Absorber (with inward arrows) -> Ground
    _dot(msp, inc_x, tap_y, 0.45, "FEEDER")
    _line(msp, inc_x, tap_y, inc_x - 7.5, tap_y, "CONTROL")
    msp.add_blockref("E8021_2", (inc_x - 12.8, tap_y), dxfattribs={"layer": "SYMBOL", "xscale": 12.0, "yscale": 12.0})
    _line(msp, inc_x - 18.5, tap_y, inc_x - 7.5, tap_y, "CONTROL")
    _text(msp, "HRC×3", inc_x - 10.2, tap_y + 2.2, 2.0, "TEXT", TextEntityAlignment.BOTTOM_CENTER)
    sa_x = inc_x - 29.0
    _rect(msp, sa_x, tap_y - 2.1, 10.5, 4.2, "SYMBOL")
    _line(msp, sa_x + 1.4, tap_y, sa_x + 4.7, tap_y, "SYMBOL")
    msp.add_lwpolyline([(sa_x + 4.7, tap_y), (sa_x + 3.0, tap_y + 0.65), (sa_x + 3.0, tap_y - 0.65), (sa_x + 4.7, tap_y)], dxfattribs={"layer": "SYMBOL"})
    _line(msp, sa_x + 9.1, tap_y, sa_x + 5.8, tap_y, "SYMBOL")
    msp.add_lwpolyline([(sa_x + 5.8, tap_y), (sa_x + 7.5, tap_y + 0.65), (sa_x + 7.5, tap_y - 0.65), (sa_x + 5.8, tap_y)], dxfattribs={"layer": "SYMBOL"})
    _text(msp, "100kA×3", sa_x + 5.25, tap_y - 4.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, sa_x, tap_y, sa_x - 3.4, tap_y, "GROUND")
    _draw_ground(msp, sa_x - 3.4, tap_y, 2.0)

    # 2. Auxiliary branches setup so pt_y aligns straight inline into the vertical auxiliary bus x_sec!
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

    step_y = 5.8 if compact else 6.4
    bot_aux_y = ct_y + (11.0 if compact else 11.8)
    top_aux_y = bot_aux_y + max(len(aux_items) - 1, 0) * step_y

    # Right branch: Horizontal NFB -> Authentic compact E8022 (> <) inline PT -> straight into x_sec!
    pt_y = tap_y - 2.2
    _dot(msp, inc_x, pt_y, 0.45, "FEEDER")
    _line(msp, inc_x, pt_y, inc_x + 6.0, pt_y, "CONTROL")
    xr_nfb = _draw_h_nfb(msp, inc_x + 6.0, pt_y, 3, 15, 100, "15kA", scale=6.0 if compact else 6.4)
    pt_x = inc_x + 27.6
    _line(msp, xr_nfb, pt_y, pt_x, pt_y, "CONTROL")

    # Compact E8022 (>  <) Potential Transformer: 2.94mm wide x 2.52mm tall (smaller than NFB, faithful to J-003-008!)
    pt_sc = 8.4
    pt_w = 0.35 * pt_sc  # 2.94 mm
    msp.add_blockref("E8022", (pt_x, pt_y), dxfattribs={"layer": "SYMBOL", "xscale": pt_sc, "yscale": pt_sc})
    _text(msp, "1φPT×3", pt_x + pt_w / 2, pt_y + 5.0, 2.0, "CONTROL", TextEntityAlignment.BOTTOM_CENTER)
    _text(msp, "500VA", pt_x + pt_w / 2, pt_y + 2.4, 2.0, "CONTROL", TextEntityAlignment.BOTTOM_CENTER)
    # Two small open-delta triangles △ △ + E8056 terminal circle + ground underneath E8022
    ty_top = pt_y - 1.7
    for tx in (pt_x - 0.3, pt_x + pt_w + 0.3):
        msp.add_lwpolyline([(tx, ty_top), (tx - 0.85, ty_top - 1.45), (tx + 0.85, ty_top - 1.45), (tx, ty_top)], dxfattribs={"layer": "SYMBOL"})
    gx0 = pt_x + pt_w + 1.15
    gy0 = ty_top - 1.45
    _circle(msp, gx0, gy0, 0.32, "GROUND")
    _line(msp, gx0 + 0.32, gy0, gx0 + 2.0, gy0, "GROUND")
    _draw_ground(msp, gx0 + 2.0, gy0, 1.3)

    x_sec = inc_x + 38.8
    as_cx = inc_x + 10.6
    apfr_cx = inc_x + 24.4
    pm_cx = x_sec

    # Straight horizontal secondary line from E8022 right vertex (pt_x + pt_w, pt_y) directly into x_sec!
    _line(msp, pt_x + pt_w, pt_y, x_sec, pt_y, "CONTROL")
    _dot(msp, x_sec, pt_y, 0.38, "CONTROL")

    # 3. Enlarged Main CTx3 sawtooth + [AS] + (AM) + [APFR] + (PM)
    msp.add_blockref("E8025", (inc_x, ct_y + 2.4), dxfattribs={"layer": "SYMBOL", "xscale": 9.2, "yscale": 9.2})
    _text(msp, f"CT×3 {sm['ct_ratio']}", inc_x - 3.2, ct_y, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
    _line(msp, inc_x + 2.3, ct_y, as_cx - 3.0, ct_y, "CONTROL")
    _rect(msp, as_cx - 3.0, ct_y - 2.2, 6.0, 4.4, "CONTROL")
    _text(msp, "AS", as_cx, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, as_cx, ct_y - 2.2, as_cx, ct_y - 5.1, "CONTROL")
    _line(msp, as_cx, ct_y - 5.1, as_cx + 3.8, ct_y - 5.1, "CONTROL")
    _circle(msp, as_cx + 6.3, ct_y - 5.1, 2.5, "CONTROL")
    _text(msp, "AM", as_cx + 6.3, ct_y - 5.1, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)

    _line(msp, as_cx + 3.0, ct_y, apfr_cx - 5.2, ct_y, "CONTROL")
    _rect(msp, apfr_cx - 5.2, ct_y - 2.2, 10.4, 4.4, "CONTROL")
    _text(msp, "APFR", apfr_cx, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    if sc_cx is not None:
        _line(msp, apfr_cx, ct_y - 2.2, apfr_cx, ct_y - 5.6, "CONTROL", "DASHED2")
        _line(msp, apfr_cx, ct_y - 5.6, sc_cx, ct_y - 5.6, "CONTROL", "DASHED2")

    _line(msp, apfr_cx + 5.2, ct_y, pm_cx - 2.9, ct_y, "CONTROL")
    _circle(msp, pm_cx, ct_y, 2.9, "CONTROL")
    _text(msp, "PM", pm_cx, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, pm_cx + 2.9, ct_y, pm_cx + 8.5, ct_y, "CONTROL", "DASHED2")
    _text(msp, "→TO PLC (A,V,kW,kWH,PF,RS485)", pm_cx + 9.0, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_LEFT)

    # 4. 5 Enlarged Horizontal Auxiliary NFBs + Enlarged 3-2A Fuse + Enlarged [VS]-(VM) -> APFR & PM!
    for idx, (poles, lbl, has_lamp) in enumerate(aux_items):
        ay = top_aux_y - idx * step_y
        _dot(msp, x_sec, ay, 0.38, "CONTROL")
        _line(msp, x_sec, ay, x_sec + 6.5, ay, "CONTROL")
        xr = _draw_h_nfb(msp, x_sec + 6.5, ay, poles, 15, 100, "15kA", scale=6.0 if compact else 6.4)
        _line(msp, xr, ay, xr + 14.5, ay, "CONTROL")
        tx_x = xr + 16.0
        if has_lamp:
            msp.add_blockref("E8203", (xr + 14.5, ay), dxfattribs={"layer": "SYMBOL", "xscale": 10.2, "yscale": 10.2})
            tx_x = xr + 21.5
        _text(msp, lbl, tx_x, ay, 2.0, "TEXT", TextEntityAlignment.MIDDLE_LEFT)

    fuse_y = ct_y + 7.5
    pt_feed_y = ct_y + 4.1
    _line(msp, x_sec, max(top_aux_y, pt_y), x_sec, ct_y + 2.9, "CONTROL")
    _rect(msp, x_sec - 1.1, fuse_y - 2.1, 2.2, 4.2, "SYMBOL")
    _line(msp, x_sec - 1.1, fuse_y + 1.0, x_sec + 1.1, fuse_y + 1.0, "SYMBOL")
    _line(msp, x_sec - 1.1, fuse_y - 1.0, x_sec + 1.1, fuse_y - 1.0, "SYMBOL")
    _text(msp, "3-2A", x_sec - 1.8, fuse_y, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)

    _dot(msp, x_sec, pt_feed_y, 0.38, "CONTROL")
    _line(msp, x_sec, pt_feed_y, apfr_cx, pt_feed_y, "CONTROL")
    _line(msp, apfr_cx, pt_feed_y, apfr_cx, ct_y + 2.2, "CONTROL")

    vs_cx = x_sec + 7.2
    _line(msp, x_sec, pt_feed_y, vs_cx, pt_feed_y, "CONTROL")
    _line(msp, vs_cx, pt_feed_y, vs_cx, fuse_y - 2.2, "CONTROL")
    _rect(msp, vs_cx - 2.8, fuse_y - 2.2, 5.6, 4.4, "CONTROL")
    _text(msp, "VS", vs_cx, fuse_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, vs_cx + 2.8, fuse_y, vs_cx + 5.2, fuse_y, "CONTROL")
    _circle(msp, vs_cx + 7.7, fuse_y, 2.5, "CONTROL")
    _text(msp, "VM", vs_cx + 7.7, fuse_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)


def _draw_feeder_with_panel_boundary(msp, cx: float, y_brk_bot: float, py_box: float, y_field_bot: float, c: Dict):
    """Draw enlarged inside-panel control tree + panel border ⊘ terminal (TERM_C2) + enlarged external field load/sub-panel!"""
    cm = c.get("ctrl_modes") or ""
    load_cy = y_field_bot + 11.4

    # Internal panel receptacles & capacitor banks stay INSIDE py_box (enlarged!)
    if "220V專用插座" in cm:
        _line(msp, cx, y_brk_bot, cx, y_brk_bot - 5.5, "FEEDER")
        msp.add_blockref("OUTLET_220", (cx, y_brk_bot - 8.5), dxfattribs={"layer": "SYMBOL", "xscale": 3.0, "yscale": 3.0})
        _text(msp, "220V插座", cx, y_brk_bot - 13.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        return

    if "110V插座" in cm:
        _line(msp, cx, y_brk_bot, cx, y_brk_bot - 4.8, "FEEDER")
        _circle(msp, cx, y_brk_bot - 7.5, 2.7, "SYMBOL")
        _line(msp, cx - 1.85, y_brk_bot - 6.8, cx + 1.85, y_brk_bot - 6.8, "SYMBOL")
        _line(msp, cx - 1.85, y_brk_bot - 8.2, cx + 1.85, y_brk_bot - 8.2, "SYMBOL")
        _text(msp, "110V插座", cx, y_brk_bot - 12.2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        return

    if "電容器組" in cm:
        _line(msp, cx, y_brk_bot, cx, y_brk_bot - 4.5, "FEEDER")
        _rect(msp, cx - 3.0, y_brk_bot - 8.5, 6.0, 4.0, "CONTROL")
        _text(msp, "MC", cx, y_brk_bot - 6.5, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx, y_brk_bot - 8.5, cx, y_brk_bot - 12.8, "FEEDER")
        _line(msp, cx - 3.5, y_brk_bot - 12.8, cx + 3.5, y_brk_bot - 12.8, "SYMBOL")
        msp.add_arc((cx, y_brk_bot - 17.2), 4.4, 46, 134, dxfattribs={"layer": "SYMBOL"})
        _line(msp, cx, y_brk_bot - 14.3, cx, y_brk_bot - 17.5, "GROUND")
        _draw_ground(msp, cx, y_brk_bot - 17.5, 1.8)
        _text(msp, "SC", cx + 4.0, y_brk_bot - 13.6, 2.0, "CALC")
        return

    # --- Outgoing circuits crossing panel bottom boundary py_box via ⊘ (TERM_C2) ---
    if "電動閥門" in cm:
        # Authentic enlarged A$C5A2201E5: Prominent Branch CTx3 (with CTx3 15/5A label!) -> [AS] -> (A) -> [A-T], plus [R.Y]->PLC
        ct_y = y_brk_bot - 9.2
        _line(msp, cx, y_brk_bot, cx, load_cy + 4.4, "FEEDER")
        msp.add_blockref("E8025", (cx, ct_y + 1.9), dxfattribs={"layer": "SYMBOL", "xscale": 7.6, "yscale": 7.6})
        _text(msp, "CT×3", cx - 2.1, ct_y + 1.35, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
        _text(msp, c.get("branch_ct_ratio", "15/5A"), cx - 2.1, ct_y - 1.35, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
        as_cx = cx + 4.8
        _line(msp, cx + 1.9, ct_y, as_cx - 2.4, ct_y, "CONTROL")
        _rect(msp, as_cx - 2.4, ct_y - 1.7, 4.8, 3.4, "CONTROL")
        _text(msp, "AS", as_cx, ct_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, as_cx, ct_y - 1.7, as_cx, ct_y - 2.7, "CONTROL")
        _circle(msp, as_cx, ct_y - 4.6, 1.9, "CONTROL")
        _text(msp, "A", as_cx, ct_y - 4.6, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, as_cx, ct_y - 6.5, as_cx, ct_y - 7.4, "CONTROL")
        _rect(msp, as_cx - 2.5, ct_y - 10.6, 5.0, 3.2, "CONTROL")
        _text(msp, "A-T", as_cx, ct_y - 9.0, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        # Parallel control signal tree & 2nd outgoing CVV cable
        ccx = as_cx
        ry_y = ct_y - 13.4
        _rect(msp, ccx - 2.5, ry_y - 1.7, 5.0, 3.4, "CONTROL")
        _text(msp, "R.Y", ccx, ry_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "→PLC", ccx + 2.7, ry_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_LEFT)
        _line(msp, ccx, ry_y - 1.7, ccx, load_cy + 6.1, "CONTROL")
        _line(msp, ccx, load_cy + 6.1, cx + 2.7, load_cy + 6.1, "CONTROL")
        msp.add_blockref("TERM_C2", (cx, py_box), dxfattribs={"layer": "SYMBOL", "xscale": 1.80, "yscale": 1.80})
        msp.add_blockref("TERM_C2", (ccx, py_box), dxfattribs={"layer": "CONTROL", "xscale": 1.50, "yscale": 1.50})
        _rect(msp, cx - 2.7, load_cy + 4.4, 5.4, 3.3, "CONTROL")
        _text(msp, "CS", cx, load_cy + 6.05, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _circle(msp, cx, load_cy, 4.4, "SYMBOL")
        _text(msp, "M", cx, load_cy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    elif "排水泵" in cm:
        # Authentic enlarged A$C06DB9CF: Power -> [MS] -> ⊘ -> (P); Left CS(L/R); Right [61F]-[BZ] -> 2nd ⊘ -> 4 graduated electrodes!
        ms_y = y_brk_bot - 6.5
        _line(msp, cx, y_brk_bot, cx, ms_y + 1.9, "FEEDER")
        _rect(msp, cx - 2.9, ms_y - 1.9, 5.8, 3.8, "CONTROL")
        _text(msp, "MS", cx, ms_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx, ms_y - 1.9, cx, load_cy + 4.4, "FEEDER")
        # Left CS(L/R) selector triangle
        _line(msp, cx - 2.9, ms_y, cx - 4.8, ms_y, "CONTROL")
        _line(msp, cx - 4.8, ms_y, cx - 6.0, ms_y - 2.8, "CONTROL")
        _line(msp, cx - 4.8, ms_y, cx - 3.6, ms_y - 2.8, "CONTROL")
        _text(msp, "CS", cx - 4.8, ms_y + 2.0, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        # Right [61F]-[BZ] + 4 graduated liquid level electrodes outside panel!
        ecx = cx + 5.4
        _line(msp, cx + 2.9, ms_y, ecx, ms_y, "CONTROL")
        _line(msp, ecx, ms_y, ecx, ms_y - 2.2, "CONTROL")
        _rect(msp, ecx - 2.5, ms_y - 5.8, 5.0, 3.6, "CONTROL")
        _text(msp, "61F", ecx, ms_y - 4.0, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _rect(msp, ecx + 2.8, ms_y - 5.8, 4.2, 3.6, "CONTROL")
        _text(msp, "BZ", ecx + 4.9, ms_y - 4.0, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        el_top = load_cy + 4.8
        _line(msp, ecx, ms_y - 5.8, ecx, el_top, "CONTROL")
        _line(msp, ecx - 2.4, el_top, ecx + 2.4, el_top, "CONTROL")
        for idx_e, dx_e in enumerate((-2.1, -0.7, 0.7, 2.1)):
            _line(msp, ecx + dx_e, el_top, ecx + dx_e, el_top - (2.4 + idx_e * 1.0), "CONTROL")
        msp.add_blockref("TERM_C2", (cx, py_box), dxfattribs={"layer": "SYMBOL", "xscale": 1.80, "yscale": 1.80})
        msp.add_blockref("TERM_C2", (ecx, py_box), dxfattribs={"layer": "CONTROL", "xscale": 1.50, "yscale": 1.50})
        _circle(msp, cx, load_cy, 4.4, "SYMBOL")
        _text(msp, "P", cx, load_cy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    elif "高燈" in cm:
        # Authentic enlarged A$C1AB47C97: Power -> [MS] -> [SPD] -> ⊘ -> (L); Right CS selector -> (T) & (LS) circles
        ms_y = y_brk_bot - 6.0
        _line(msp, cx, y_brk_bot, cx, ms_y + 1.9, "FEEDER")
        _rect(msp, cx - 2.9, ms_y - 1.9, 5.8, 3.8, "CONTROL")
        _text(msp, "MS", cx, ms_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx, ms_y - 1.9, cx, ms_y - 4.8, "FEEDER")
        _rect(msp, cx - 3.1, ms_y - 8.6, 6.2, 3.8, "CONTROL")
        _text(msp, "SPD", cx, ms_y - 6.7, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx, ms_y - 8.6, cx, load_cy + 4.4, "FEEDER")
        scx = cx + 6.2
        _line(msp, cx + 2.9, ms_y, scx, ms_y, "CONTROL")
        _line(msp, scx, ms_y, scx, ms_y - 2.4, "CONTROL")
        _text(msp, "CS", scx + 1.5, ms_y - 1.1, 2.0, "CONTROL")
        _line(msp, scx, ms_y - 2.4, scx - 2.0, ms_y - 5.8, "CONTROL")
        _line(msp, scx, ms_y - 2.4, scx + 2.2, ms_y - 5.8, "CONTROL")
        _text(msp, "PLC", scx + 2.8, ms_y - 6.3, 2.0, "CONTROL")
        _line(msp, scx - 2.0, ms_y - 5.8, scx - 3.2, ms_y - 9.4, "CONTROL")
        _line(msp, scx - 2.0, ms_y - 5.8, scx + 1.1, ms_y - 9.4, "CONTROL")
        _circle(msp, scx - 3.2, ms_y - 11.4, 2.0, "CONTROL")
        _text(msp, "T", scx - 3.2, ms_y - 11.4, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _circle(msp, scx + 1.1, ms_y - 11.4, 2.0, "CONTROL")
        _text(msp, "LS", scx + 1.1, ms_y - 11.4, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        msp.add_blockref("TERM_C2", (cx, py_box), dxfattribs={"layer": "SYMBOL", "xscale": 1.80, "yscale": 1.80})
        _circle(msp, cx, load_cy, 4.4, "SYMBOL")
        _text(msp, "L", cx, load_cy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    elif "電磁接觸器(MC)" in cm:
        mc_y = y_brk_bot - 5.8
        _line(msp, cx, y_brk_bot, cx, mc_y + 1.9, "FEEDER")
        _rect(msp, cx - 2.9, mc_y - 1.9, 5.8, 3.8, "CONTROL")
        _text(msp, "MC", cx, mc_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx + 2.9, mc_y, cx + 5.0, mc_y, "CONTROL")
        _rect(msp, cx + 5.0, mc_y - 1.8, 4.4, 3.6, "CONTROL")
        _text(msp, "T", cx + 7.2, mc_y, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        _line(msp, cx, mc_y - 1.9, cx, load_cy + 4.4, "FEEDER")
        msp.add_blockref("TERM_C2", (cx, py_box), dxfattribs={"layer": "SYMBOL", "xscale": 1.80, "yscale": 1.80})
        _circle(msp, cx, load_cy, 4.4, "SYMBOL")
        _text(msp, "M", cx, load_cy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    elif "動力分盤" in cm:
        _line(msp, cx, y_brk_bot, cx, load_cy + 2.4, "FEEDER")
        msp.add_blockref("TERM_C2", (cx, py_box), dxfattribs={"layer": "SYMBOL", "xscale": 1.80, "yscale": 1.80})
        msp.add_blockref("PANEL_PDP", (cx, load_cy + 2.4), dxfattribs={"layer": "SYMBOL"})

    elif "照明分盤" in cm:
        _line(msp, cx, y_brk_bot, cx, load_cy + 2.4, "FEEDER")
        msp.add_blockref("TERM_C2", (cx, py_box), dxfattribs={"layer": "SYMBOL", "xscale": 1.80, "yscale": 1.80})
        msp.add_blockref("PANEL_LDP", (cx, load_cy + 2.4), dxfattribs={"layer": "SYMBOL"})

    elif "電熱器" in cm or "烘手機" in cm:
        _line(msp, cx, y_brk_bot, cx, load_cy + 2.4, "FEEDER")
        msp.add_blockref("TERM_C2", (cx, py_box), dxfattribs={"layer": "SYMBOL", "xscale": 1.80, "yscale": 1.80})
        msp.add_blockref("LOAD_HEATER", (cx, load_cy + 2.4), dxfattribs={"layer": "SYMBOL"})

    else:
        _line(msp, cx, y_brk_bot, cx, load_cy + 4.4, "FEEDER")
        if "PLC" in cm or "手動" in cm:
            lbl_c = "CS/PLC" if ("PLC" in cm and "手動" in cm) else "PLC"
            bw = 9.6 if len(lbl_c) > 3 else 6.4
            _rect(msp, cx - bw / 2, py_box + 3.0, bw, 3.8, "CONTROL")
            _text(msp, lbl_c, cx, py_box + 4.9, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        msp.add_blockref("TERM_C2", (cx, py_box), dxfattribs={"layer": "SYMBOL", "xscale": 1.80, "yscale": 1.80})
        _circle(msp, cx, load_cy, 4.4, "SYMBOL")
        short = "M" if any(k in c["description"] for k in ("泵", "閥", "馬達", "機")) else ("L" if "照明" in c["description"] or "燈" in c["description"] else "S")
        _text(msp, short, cx, load_cy, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    lbl_name = f"\"{c['sub_panel_id']}\"" if c.get("sub_panel_id") else c["description"][:5]
    _text(msp, lbl_name, cx, y_field_bot + 4.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _text(msp, f"{c['kva']:.2f}kVA", cx, y_field_bot + 0.9, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)


def _draw_title_block(msp, proj: Dict, title_override: str = "", dwg_no_override: str = ""):
    tb = proj.get("title_block", "v1_approved")
    if tb == "none":
        return

    _rect(msp, 0, 0, SHEET_W, SHEET_H, "FRAME_THIN")
    _rect(msp, MARGIN_L, MARGIN_B, SHEET_W - MARGIN_L - MARGIN_R, SHEET_H - MARGIN_T - MARGIN_B, "FRAME")
    x0, y0 = MARGIN_L, MARGIN_B
    w_tot = SHEET_W - MARGIN_L - MARGIN_R
    d_title = title_override or proj.get("drawing_title", "")
    d_no = dwg_no_override or proj.get("drawing_no", "")

    if tb == "v1_approved":
        th = 26.0
        _rect(msp, x0, y0, w_tot, th, "FRAME")
        for c in [82, 102, 134, 152, 184, 214, 248, 344]:
            _line(msp, x0 + c, y0, x0 + c, y0 + th, "FRAME")
        for ry in [6.5, 13.0, 19.5]:
            _line(msp, x0 + 82, y0 + ry, x0 + 248, y0 + ry, "FRAME_THIN")
        _line(msp, x0, y0 + 13.0, x0 + 82, y0 + 13.0, "FRAME_THIN")
        _line(msp, x0 + 248, y0 + 6.5, x0 + 344, y0 + 6.5, "FRAME_THIN")
        _text(msp, proj.get("org_name", ""), x0 + 41, y0 + 19.5, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("project_name", ""), x0 + 41, y0 + 6.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "比例尺", x0 + 92, y0 + 22.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "1 : 1", x0 + 118, y0 + 22.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "設計", x0 + 92, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("designer", ""), x0 + 118, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "校核", x0 + 92, y0 + 3.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("reviewer", ""), x0 + 118, y0 + 3.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "批准", x0 + 143, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("approver", ""), x0 + 168, y0 + 9.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "日期", x0 + 143, y0 + 3.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("rev_date", ""), x0 + 168, y0 + 3.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, d_title, x0 + 296, y0 + 16.5, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"圖號  {d_no}", x0 + 296, y0 + 3.2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("contractor", ""), x0 + 372, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("subcontractor", ""), x0 + 372, y0 + 7.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    else:
        th = 24.0
        _rect(msp, x0, y0, w_tot, th, "FRAME")
        for c in [72, 162, 232, 312]:
            _line(msp, x0 + c, y0, x0 + c, y0 + th, "FRAME")
        _line(msp, x0 + 72, y0 + 12.0, x0 + w_tot, y0 + 12.0, "FRAME_THIN")
        _text(msp, proj.get("org_name", ""), x0 + 36, y0 + 12.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("project_name", ""), x0 + 117, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"圖名：{d_title}", x0 + 117, y0 + 6.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"圖號：{d_no}", x0 + 197, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"日期：{proj.get('rev_date', '')}", x0 + 197, y0 + 6.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, proj.get("subcontractor", ""), x0 + 272, y0 + 18.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, f"設計：{proj.get('designer', '')}  校核：{proj.get('reviewer', '')}", x0 + 272, y0 + 6.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, "A3 模型/圖紙 1:1", x0 + 356, y0 + 6.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)


def _draw_wh_meter_panel(msp, wh_x: float, wh_y: float, proj: Dict, sm: Dict):
    """Draw customizable enlarged Taipower Utility Meter Panel (台電配電盤/電表箱)."""
    w_box, h_box = 52.0, 80.0
    cx = wh_x + w_box / 2
    _rect(msp, wh_x, wh_y, w_box, h_box, "PANEL_BOX", "PHANTOM2")
    _text(msp, f"\"{proj['meter_box_name']}\" 台電配電盤", cx, wh_y + h_box + 8.5, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
    inlet = sm.get("wh_inlet_spec") or "φ80×2"
    _text(msp, f"受電管徑 {inlet}", cx, wh_y + h_box + 2.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, cx, wh_y + h_box, cx, wh_y + h_box - 9.0, "FEEDER")
    wp = sm.get("wh_poles", 3)
    wat = sm.get("wh_at", sm["main_nfb_at"])
    waf = sm.get("wh_af", sm["main_nfb_af"])
    wicu = sm.get("wh_icu", "20kA")
    yb1 = _draw_v_breaker(msp, cx, wh_y + h_box - 9.0, wp, wat, waf, wicu, False, 7.6)
    _line(msp, cx, yb1, cx, wh_y + 44.5, "FEEDER")
    _rect(msp, cx - 7.5, wh_y + 36.5, 15.0, 8.0, "SYMBOL")
    _text(msp, sm.get("wh_meter_label", "WH"), cx, wh_y + 40.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    _line(msp, cx, wh_y + 36.5, cx, wh_y + 27.5, "FEEDER")
    yb2 = _draw_v_breaker(msp, cx, wh_y + 27.5, wp, wat, waf, wicu, False, 7.6)
    _line(msp, cx, yb2, cx, wh_y, "FEEDER")
    _draw_ground_bar_e8054(msp, wh_x + w_box, wh_y + 8.0, sm["main_ground_mm2"])
    _text(msp, sm.get("wh_cable_label") or sm["main_cable_label"], cx, wh_y - 4.8, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)


def _draw_site_reference_table(msp, mt_x: float, mt_y: float, mt_w: float, proj: Dict):
    """Draw customizable Site Power Reference Table (現場電源引接盤體對照表)."""
    rows = (proj.get("site_table_rows") or [])[:7]
    row_cnt = max(len(rows), 1)
    tbl_h = 6.0 + row_cnt * 5.4
    _text(msp, f"現場電源引接盤體對照表 ({proj['panel_name']})", mt_x + mt_w / 2, mt_y + tbl_h + 3.2, 2.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)
    _rect(msp, mt_x, mt_y, mt_w, tbl_h, "TABLE")
    _line(msp, mt_x, mt_y + tbl_h - 6.0, mt_x + mt_w, mt_y + tbl_h - 6.0, "TABLE")
    c1, c2, c3 = mt_w * 0.26, mt_w * 0.57, mt_w * 0.79
    for cx in (c1, c2, c3):
        _line(msp, mt_x + cx, mt_y, mt_x + cx, mt_y + tbl_h, "TABLE")
    for hd, hx in [("里程/位置", c1 / 2), ("引接設備", (c1 + c2) / 2), ("距離m", (c2 + c3) / 2), ("壓降/備註", (c3 + mt_w) / 2)]:
        _text(msp, hd, mt_x + hx, mt_y + tbl_h - 3.0, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
    for i, r in enumerate(rows):
        ry = mt_y + tbl_h - 6.0 - (i + 1) * 5.4
        if i < len(rows) - 1:
            _line(msp, mt_x, ry, mt_x + mt_w, ry, "FRAME_THIN")
        _text(msp, str(r.get("mileage", "-"))[:9], mt_x + c1 / 2, ry + 2.7, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, str(r.get("equipment", "-"))[:6], mt_x + (c1 + c2) / 2, ry + 2.7, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, str(r.get("distance_m", "-"))[:6], mt_x + (c2 + c3) / 2, ry + 2.7, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
        _text(msp, str(r.get("vd_or_note", "-"))[:7], mt_x + (c3 + mt_w) / 2, ry + 2.7, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)


def _draw_v1_aligned_load_table(
    msp,
    x_left: float,
    y_bot: float,
    x_right: float,
    h: float,
    drawn_cols: List,
    sm: Dict,
    proj: Dict,
):
    """Draw authentic '第一版核定版' vertical-column Load Table aligned directly beneath each feeder cx!"""
    w = x_right - x_left
    _rect(msp, x_left, y_bot, w, h, "TABLE")
    row_labels = [
        "迴路 NO.",
        "負載名稱",
        "容量(kVA)",
        "電流(A)",
        "A相(kVA)",
        "B相(kVA)",
        "C相(kVA)",
        "電壓(V)",
        "相線",
        "線徑/壓降",
    ]
    n_rows = len(row_labels)
    rh = h / n_rows
    hdr_w = 20.0
    tot_w = 25.0
    hdr_xr = x_left + hdr_w
    tot_xl = x_right - tot_w

    _line(msp, hdr_xr, y_bot, hdr_xr, y_bot + h, "TABLE")
    _line(msp, tot_xl, y_bot, tot_xl, y_bot + h, "TABLE")
    for r_idx, r_lbl in enumerate(row_labels):
        ry = y_bot + h - (r_idx + 1) * rh
        if r_idx < n_rows - 1:
            _line(msp, x_left, ry, x_right, ry, "FRAME_THIN" if r_idx > 0 else "TABLE")
        _text(msp, r_lbl, x_left + hdr_w / 2, ry + rh / 2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    # Sort drawn columns by cx and draw vertical column dividers midway between adjacent feeder cx coordinates!
    cols = sorted(drawn_cols, key=lambda item: item[0])
    avg_pitch = (tot_xl - hdr_xr) / max(len(cols), 1)
    for idx, (cx, c) in enumerate(cols):
        if idx > 0:
            div_x = (cols[idx - 1][0] + cx) / 2.0
            if hdr_xr + 1.5 < div_x < tot_xl - 1.5:
                _line(msp, div_x, y_bot, div_x, y_bot + h, "FRAME_THIN")
        tx = min(max(cx, hdr_xr + 5.0), tot_xl - 5.0)
        if c["is_spare"]:
            short_cb = "備用"
        elif avg_pitch < 20.0:
            short_cb = f"{c.get('cable_mm2','-')}/{c['vd_pct']:.1f}%"
        else:
            short_cb = f"{c.get('cable_mm2','-')}mm²/{c['vd_pct']:.1f}%"
        col_vals = [
            str(c["circuit_no"]),
            c["description"][:4],
            "-" if c["is_spare"] else f"{c['kva']:.2f}",
            "-" if c["is_spare"] else f"{c['current_a']:.1f}",
            "-" if c["is_spare"] else (f"{c['load_a']:.2f}" if c["load_a"] > 0 else "-"),
            "-" if c["is_spare"] else (f"{c['load_b']:.2f}" if c["load_b"] > 0 else "-"),
            "-" if c["is_spare"] else (f"{c['load_c']:.2f}" if c["load_c"] > 0 else "-"),
            str(c["voltage"]),
            c["phase"],
            short_cb,
        ]
        for r_idx, val in enumerate(col_vals):
            ry = y_bot + h - (r_idx + 1) * rh
            lay = "CALC" if r_idx in (2, 9) and not c["is_spare"] else "TEXT"
            _text(msp, val, tx, ry + rh / 2, 2.0, lay, TextEntityAlignment.MIDDLE_CENTER)

    # Rightmost Total Column (合計)
    tot_cx = (tot_xl + x_right) / 2.0
    tot_vals = [
        f"\"{proj['panel_name']}\"",
        "合計",
        f"{sm['total_demand_kva']:.2f}",
        f"{sm['main_current_a']:.1f}",
        f"{sm['phase_a_kva']:.2f}",
        f"{sm['phase_b_kva']:.2f}",
        f"{sm['phase_c_kva']:.2f}",
        str(proj["system_voltage"]),
        proj["system_phase"],
        f"{sm.get('main_cable_mm2','-')}mm²/{sm['main_vd_pct']:.1f}%",
    ]
    for r_idx, val in enumerate(tot_vals):
        ry = y_bot + h - (r_idx + 1) * rh
        _text(msp, val, tot_cx, ry + rh / 2, 2.0, "CALC" if r_idx >= 2 else "TITLE", TextEntityAlignment.MIDDLE_CENTER)


def _draw_lcp_mode(msp, data: Dict):
    proj = data["project"]
    circuits: List[Dict] = data["circuits"]
    sm = data["summary"]
    x0 = MARGIN_L
    y0 = MARGIN_B + (26.0 if proj.get("title_block") == "v1_approved" else (24.0 if proj.get("title_block") == "nantai_arch" else 0.0))
    separate_tbl = proj.get("load_table_mode") == "separate_page"
    show_wh = bool(proj.get("show_wh_box", True))
    show_site = bool(proj.get("show_site_table", True))
    has_left_col = show_wh or show_site

    _text(msp, f"\"{proj['panel_name']}\" 遠端監控站電力單線圖", x0 + (225 if has_left_col else 200), 282.5, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)

    if show_wh:
        _draw_wh_meter_panel(msp, x0 + 2.0, 170.0, proj, sm)
    if show_site:
        mt_y = (y0 + 3.0) if not separate_tbl else 96.0
        _draw_site_reference_table(msp, x0 + 2.0, mt_y, 76.0, proj)

    px = (x0 + 86.0) if has_left_col else (x0 + 4.0)
    pw = 306.0 if has_left_col else 388.0
    py_field = (y0 + 57.0) if not separate_tbl else (y0 + 10.0)
    py_box = py_field + 25.0
    ph_box = 274.0 - py_box

    _rect(msp, px, py_box, pw, ph_box, "PANEL_BOX", "PHANTOM2")
    _draw_ground_bar_e8054(msp, px + pw, py_box + 6.0, sm["main_ground_mm2"])
    _text(msp, f"\"{proj['panel_name']}\" {proj['system_phase']}+1(E) {proj['system_voltage']}V CU BUS {sm['busbar_spec']}", px + 6, py_box + ph_box - 5.0, 2.0, "TITLE")

    inc_x = px + 114.0
    if proj.get("has_ats"):
        y_after_sw = _draw_dual_source_ats(msp, inc_x, py_box + ph_box - 3.0, sm, proj)
    else:
        _line(msp, inc_x, py_box + ph_box + 6.0, inc_x, py_box + ph_box - 7.0, "FEEDER")
        _rect(msp, inc_x - 9.2, py_box + ph_box - 19.5, 18.4, 12.5, "SYMBOL")
        _circle(msp, inc_x + 3.0, py_box + ph_box - 10.6, 0.80, "SYMBOL")
        _circle(msp, inc_x - 3.6, py_box + ph_box - 10.6, 0.80, "SYMBOL")
        _circle(msp, inc_x, py_box + ph_box - 16.8, 0.80, "SYMBOL")
        _line(msp, inc_x, py_box + ph_box - 16.0, inc_x + 2.7, py_box + ph_box - 11.3, "SYMBOL")
        _text(msp, f"閘刀切換 KS 3P {sm['ks_amp']}A", inc_x - 10.5, py_box + ph_box - 14.5, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
        if proj.get("has_generator"):
            _line(msp, px + 10, py_box + ph_box - 10.6, inc_x - 4.4, py_box + ph_box - 10.6, "FEEDER")
            _text(msp, f"備用發電機 {sm['dg_kw']}kW (停電時操作)", px + 52, py_box + ph_box - 7.8, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        y_after_sw = py_box + ph_box - 19.5

    main_nfb_top = y_after_sw - 9.0
    bus_y = y_after_sw - 39.0
    _line(msp, inc_x, y_after_sw, inc_x, main_nfb_top, "FEEDER")
    yb_main = _draw_v_breaker(msp, inc_x, main_nfb_top, 3, sm["main_nfb_at"], sm["main_nfb_af"], sm["main_nfb_icu"], False, 8.0)
    _line(msp, inc_x, yb_main, inc_x, bus_y, "FEEDER")

    main_feeders = [c for c in circuits if c["voltage"] != 110 and not c.get("is_control_sub")]
    sub_feeders = [c for c in circuits if c["voltage"] == 110 or c.get("is_control_sub")]
    sub_zone_w = max(len(sub_feeders) * 13.8 + 10.0, 62.0) if sub_feeders else 0.0
    step_x = min((pw - 36.0 - sub_zone_w) / max(len(main_feeders), 1), 22.5)
    start_x = px + 21.0
    sc_cx = next((start_x + i * step_x for i, c in enumerate(main_feeders) if "電容器組" in (c.get("ctrl_modes") or "")), None)

    _draw_primary_and_metering(msp, proj, sm, inc_x, y_after_sw - 3.0, bus_y + 9.5, sc_cx=sc_cx, compact=bool(proj.get("has_ats")))

    _line(msp, px + 6, bus_y, px + pw - 6, bus_y, "BUSBAR")
    _dot(msp, inc_x, bus_y, 0.52, "BUSBAR")

    drawn_cols = []
    for i, c in enumerate(main_feeders):
        cx = start_x + i * step_x
        if cx > px + pw - 22:
            break
        drawn_cols.append((cx, c))
        _dot(msp, cx, bus_y, 0.42, "BUSBAR")
        _line(msp, cx, bus_y, cx, bus_y - 4.0, "FEEDER")
        _text(msp, str(c["circuit_no"]), cx + 1.0, bus_y - 2.1, 2.0, "TEXT")
        if c["is_spare"]:
            _draw_v_breaker(msp, cx, bus_y - 4.0, c["nfb_poles"], 15, 100, "15kA", False, 7.0)
        else:
            yb = _draw_v_breaker(msp, cx, bus_y - 4.0, c["nfb_poles"], c["nfb_at"], c["nfb_af"], c["nfb_icu"], c["breaker_type"] == "ELCB", 7.0)
            _draw_feeder_with_panel_boundary(msp, cx, yb, py_box, py_field, c)

    if sub_feeders:
        sub_w = max(len(sub_feeders) * 13.6, 46.0)
        sub_x0 = px + pw - sub_w - 23.0
        tr_cx = sub_x0 + sub_w * 0.45
        _dot(msp, tr_cx, bus_y, 0.42, "BUSBAR")
        _line(msp, tr_cx, bus_y, tr_cx, bus_y - 4.0, "FEEDER")
        yb_tr1 = _draw_v_breaker(msp, tr_cx, bus_y - 4.0, 2, sm["tr_nfb_at"], 100, "15kA", False, 6.2)
        _line(msp, tr_cx, yb_tr1, tr_cx, yb_tr1 - 4.6, "FEEDER")
        tr_top_y = yb_tr1 - 4.6
        msp.add_blockref("E8007", (tr_cx, tr_top_y), dxfattribs={"layer": "SYMBOL", "xscale": 8.6, "yscale": 8.6})
        _text(msp, f"1φTR {sm['tr_kva']}kVA", tr_cx - 6.0, tr_top_y - 2.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_RIGHT)
        tr_bot_y = tr_top_y - 8.6 * 0.55
        _line(msp, tr_cx, tr_bot_y, tr_cx, tr_bot_y - 3.4, "FEEDER")
        yb_tr2 = _draw_v_breaker(msp, tr_cx, tr_bot_y - 3.4, 2, sm["tr_nfb_at"], 100, "15kA", False, 6.2)
        _line(msp, tr_cx, yb_tr2, tr_cx, yb_tr2 - 3.2, "FEEDER")
        _rect(msp, tr_cx - 10.0, yb_tr2 - 7.8, 20.0, 4.6, "CONTROL")
        _text(msp, f"UPS {sm['ups_kva']}kVA", tr_cx, yb_tr2 - 5.5, 2.0, "CONTROL", TextEntityAlignment.MIDDLE_CENTER)
        sub_bus_y = yb_tr2 - 11.2
        _line(msp, tr_cx, yb_tr2 - 7.8, tr_cx, sub_bus_y, "FEEDER")
        _line(msp, sub_x0, sub_bus_y, sub_x0 + sub_w, sub_bus_y, "BUSBAR")
        _text(msp, "1φ2W+1(E) 110V", sub_x0 + sub_w, sub_bus_y + 1.8, 2.0, "TEXT", TextEntityAlignment.BOTTOM_RIGHT)
        for j, sc in enumerate(sub_feeders):
            scx = sub_x0 + 3.8 + j * 13.6
            drawn_cols.append((scx, sc))
            _dot(msp, scx, sub_bus_y, 0.36, "BUSBAR")
            _line(msp, scx, sub_bus_y, scx, sub_bus_y - 3.0, "FEEDER")
            _text(msp, str(sc["circuit_no"]), scx + 0.8, sub_bus_y - 1.6, 2.0, "TEXT")
            sy_bot = _draw_v_breaker(msp, scx, sub_bus_y - 3.0, 2, sc["nfb_at"], sc["nfb_af"], "15kA", sc["breaker_type"] == "ELCB", 5.6)
            if "110V插座" in (sc.get("ctrl_modes") or ""):
                _draw_feeder_with_panel_boundary(msp, scx, sy_bot, py_box, py_field, sc)
            else:
                _line(msp, scx, sy_bot, scx, py_field + 7.2, "FEEDER")
                msp.add_blockref("TERM_C2", (scx, py_box), dxfattribs={"layer": "SYMBOL", "xscale": 1.65, "yscale": 1.65})
                _text(msp, sc["description"][:4], scx, py_field + 4.3, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)
                _text(msp, f"{sc['kva']:.2f}", scx, py_field + 0.9, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)

    _text(
        msp,
        f"SC({proj['pf_current']:.2f}→{proj['pf_target']:.2f}): {sm['sc_unit_kvar']}×{sm['sc_steps']}kVAR | 接地排50×6mm | 備用端子:{sm['spare_terminals']}點",
        px + pw - 6.0,
        py_box + ph_box - 5.0,
        2.0,
        "CALC",
        TextEntityAlignment.TOP_RIGHT,
    )
    if not separate_tbl:
        _draw_v1_aligned_load_table(msp, max(14.0, px - 6.0), y0 + 2.0, min(px + pw + 8.0, 410.0), 52.0, drawn_cols, sm, proj)


def _draw_building_mode(msp, data: Dict):
    proj = data["project"]
    circuits: List[Dict] = data["circuits"]
    sub_panels: List[Dict] = data.get("sub_panels", [])
    sm = data["summary"]
    x0 = MARGIN_L
    y0 = MARGIN_B + (24.0 if proj.get("title_block") == "nantai_arch" else (26.0 if proj.get("title_block") == "v1_approved" else 0.0))
    separate_tbl = proj.get("load_table_mode") == "separate_page"
    show_wh = bool(proj.get("show_wh_box", False))
    show_site = bool(proj.get("show_site_table", False))
    has_left_col = show_wh or show_site

    same_sheet_sp = sub_panels[0] if (sub_panels and proj.get("subpanel_layout", "same_sheet") == "same_sheet") else None

    if show_wh:
        _draw_wh_meter_panel(msp, x0 + 2.0, 170.0, proj, sm)
    if show_site:
        _draw_site_reference_table(msp, x0 + 2.0, (y0 + 3.0) if not separate_tbl else 96.0, 80.0, proj)

    title_x = x0 + 282.0 if proj.get("has_ats") else x0 + 205.0
    _text(msp, f"{proj['panel_name']} 建築電氣單線系統圖 ({proj['system_phase']} {proj['system_voltage']}V)", title_x, 283.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)

    px = (x0 + 86.0) if has_left_col else (x0 + 4.0)
    pw = 310.0 if has_left_col else 388.0

    if same_sheet_sp:
        py_field = 158.0 if not separate_tbl else 132.0
        py_box = py_field + 18.0
        ph_box = 267.5 - py_box
        sp_y_field = 87.5 if not separate_tbl else 44.0
        sp_y_box = sp_y_field + 18.0
        sp_h_box = (py_field - 10.0) - sp_y_box
    else:
        py_field = (y0 + 57.0) if not separate_tbl else (y0 + 10.0)
        py_box = py_field + 23.0
        ph_box = 267.5 - py_box

    _rect(msp, px, py_box, pw, ph_box, "PANEL_BOX", "PHANTOM2")
    _draw_ground_bar_e8054(msp, px + pw, py_box + 6.0, sm["main_ground_mm2"])

    in_x = px + 115.0
    if proj.get("has_ats"):
        y_after_sw = _draw_dual_source_ats(msp, in_x, py_box + ph_box + 2.0, sm, proj)
    else:
        _line(msp, in_x, py_box + ph_box + 6.0, in_x, py_box + ph_box - 18.0, "FEEDER")
        _text(msp, f"幹線 {sm['main_cable_label']} 壓降 {sm['main_vd_pct']:.2f}%", in_x + 4, py_box + ph_box - 4.0, 2.0, "TEXT")
        y_after_sw = py_box + ph_box - 18.0

    main_nfb_top = y_after_sw - 8.2
    bus_y = y_after_sw - 35.0
    _line(msp, in_x, y_after_sw, in_x, main_nfb_top, "FEEDER")
    yb_m = _draw_v_breaker(msp, in_x, main_nfb_top, sm["ats_poles"], sm["main_nfb_at"], sm["main_nfb_af"], sm["main_nfb_icu"], False, 7.6)
    _line(msp, in_x, yb_m, in_x, bus_y, "FEEDER")

    n = max(len(circuits), 1)
    step_x = min((pw - 48.0) / n, 34.0)
    start_x = px + 24.0
    sc_cx = next((start_x + i * step_x for i, c in enumerate(circuits) if "電容器組" in (c.get("ctrl_modes") or "")), None)

    _draw_primary_and_metering(msp, proj, sm, in_x, y_after_sw - 2.2, bus_y + 8.6, sc_cx=sc_cx, compact=True)

    _line(msp, px + 8, bus_y, px + pw - 8, bus_y, "BUSBAR")
    _dot(msp, in_x, bus_y, 0.50, "BUSBAR")
    _text(msp, f"CU BUS {sm['busbar_spec']} 總負載 {sm['total_demand_kva']}kVA ({sm['main_current_a']}A)", px + 10, bus_y + 2.3, 2.0, "TEXT")

    drawn_cols = []
    for i, c in enumerate(circuits):
        cx = start_x + i * step_x
        if cx > px + pw - 22:
            break
        drawn_cols.append((cx, c))
        _dot(msp, cx, bus_y, 0.40, "BUSBAR")
        _line(msp, cx, bus_y, cx, bus_y - 3.8, "FEEDER")
        _text(msp, str(c["circuit_no"]), cx + 1.0, bus_y - 2.0, 2.0, "TEXT")
        if c["is_spare"]:
            _draw_v_breaker(msp, cx, bus_y - 3.8, c["nfb_poles"], 15, 100, "15kA", False, 7.0)
        else:
            yb = _draw_v_breaker(msp, cx, bus_y - 3.8, c["nfb_poles"], c["nfb_at"], c["nfb_af"], c["nfb_icu"], c["breaker_type"] == "ELCB", 7.0)
            _draw_feeder_with_panel_boundary(msp, cx, yb, py_box, py_field, c)

    if same_sheet_sp:
        sp = same_sheet_sp["sub_panel"]
        sp_rows = same_sheet_sp["circuits"]
        sp_sm = same_sheet_sp["summary"]
        _rect(msp, px, sp_y_box, pw, sp_h_box, "PANEL_BOX", "PHANTOM2")
        _draw_ground_bar_e8054(msp, px + pw, sp_y_box + 5.0, "14")
        _text(
            msp,
            f"需用分電盤 \"{sp['panel_id']}\" ({sp['location']}) — 接自 \"{proj['panel_name']}\" 第 {sp['upstream_circuit_no']} 迴路 {sp_sm['feeder_cable_label']} 壓降 {sp_sm['feeder_vd_pct']:.2f}%",
            px + 8,
            sp_y_box + sp_h_box + 2.2,
            2.0,
            "TITLE",
        )
        sp_inx = px + 96.0
        _line(msp, sp_inx, sp_y_box + sp_h_box + 5.0, sp_inx, sp_y_box + sp_h_box - 2.5, "FEEDER")
        if sp.get("has_stepdown_tr"):
            msp.add_blockref("E8007", (sp_inx, sp_y_box + sp_h_box - 2.5), dxfattribs={"layer": "SYMBOL", "xscale": 7.6, "yscale": 7.6})
            _text(msp, f"3φTR {sp_sm['tr_kva']}kVA ({sp['tr_secondary_spec']})", sp_inx + 6.5, sp_y_box + sp_h_box - 4.6, 2.0, "CALC")
            y_sp_nfb = sp_y_box + sp_h_box - 8.2
        else:
            y_sp_nfb = sp_y_box + sp_h_box - 3.2
        yb_sp = _draw_v_breaker(msp, sp_inx, y_sp_nfb, 3, sp_sm["main_nfb_at"], sp_sm["main_nfb_af"], sp_sm["main_nfb_icu"], False, 5.8)
        sp_bus_y = sp_y_box + sp_h_box - 19.2
        _line(msp, sp_inx, yb_sp, sp_inx, sp_bus_y, "FEEDER")
        _line(msp, px + 8, sp_bus_y, px + pw - 8, sp_bus_y, "BUSBAR")
        _dot(msp, sp_inx, sp_bus_y, 0.42, "BUSBAR")
        _text(
            msp,
            f"\"{sp['panel_id']}\" CU BUS {sp_sm['busbar_spec']} ({sp['system_phase']} {sp['system_voltage']}V) 合計 {sp_sm['total_demand_kva']}kVA / {sp_sm['main_current_a']}A (不平衡 {sp_sm['imbalance_pct']}%)",
            px + 10,
            sp_bus_y + 2.0,
            2.0,
            "TEXT",
        )
        sp_step = min((pw - 48.0) / max(len(sp_rows), 1), 34.0)
        for j, sr in enumerate(sp_rows):
            scx = px + 24.0 + j * sp_step
            if scx > px + pw - 22:
                break
            _dot(msp, scx, sp_bus_y, 0.36, "BUSBAR")
            _line(msp, scx, sp_bus_y, scx, sp_bus_y - 2.6, "FEEDER")
            _text(msp, str(sr["circuit_no"]), scx + 0.8, sp_bus_y - 1.5, 2.0, "TEXT")
            if sr["is_spare"]:
                _draw_v_breaker(msp, scx, sp_bus_y - 2.6, sr["nfb_poles"], 15, 100, "15kA", False, 5.8)
            else:
                syb = _draw_v_breaker(msp, scx, sp_bus_y - 2.6, sr["nfb_poles"], sr["nfb_at"], sr["nfb_af"], "15kA", sr["breaker_type"] == "ELCB", 5.8)
                _draw_feeder_with_panel_boundary(msp, scx, syb, sp_y_box, sp_y_field, sr)

    if not separate_tbl:
        _draw_v1_aligned_load_table(msp if "msp" in locals() else ps, max(14.0, px - 4.0), y0 + 2.0, min(px + pw + 4.0, 410.0), 50.5 if same_sheet_sp else 52.0, drawn_cols, sm, proj)


def _draw_dedicated_subpanel_sheet(ps, proj: Dict, sp_data: Dict, idx: int):
    """Draw a full standalone A3 sheet for a Sub-Distribution Panel on its own Paper Space Layout tab."""
    sp = sp_data["sub_panel"]
    rows = sp_data["circuits"]
    sp_sm = sp_data["summary"]
    _draw_title_block(ps, proj, title_override=f"{sp['panel_title']} 單線系統圖", dwg_no_override=f"{proj.get('drawing_no','AE1')}-{idx}")

    x0 = MARGIN_L
    y0 = MARGIN_B + (24.0 if proj.get("title_block") == "nantai_arch" else (26.0 if proj.get("title_block") == "v1_approved" else 0.0))
    _text(ps, f"\"{sp['panel_id']}\" {sp['panel_title']} ({sp['system_phase']} {sp['system_voltage']}V)", x0 + 200, 281.0, 4.0, "TITLE", TextEntityAlignment.MIDDLE_CENTER)

    px, py_field, py_box, pw, ph_box = x0 + 4, y0 + 57.0, y0 + 82.0, 388.0, 268.0 - (y0 + 82.0)
    _rect(ps, px, py_box, pw, ph_box, "PANEL_BOX", "PHANTOM2")
    _draw_ground_bar_e8054(ps, px + pw, py_box + 6.0, "14")
    in_x = px + 90.0
    _line(ps, in_x, py_box + ph_box + 8.0, in_x, py_box + ph_box - 8.0, "FEEDER")
    _text(
        ps,
        f"接自上游主盤 \"{proj['panel_name']}\" 第 {sp['upstream_circuit_no']} 迴路  {sp_sm['feeder_cable_label']}  壓降 {sp_sm['feeder_vd_pct']:.2f}%",
        in_x + 5.0,
        py_box + ph_box + 2.5,
        2.0,
        "TITLE",
    )
    if sp.get("has_stepdown_tr"):
        ps.add_blockref("E8007", (in_x, py_box + ph_box - 8.0), dxfattribs={"layer": "SYMBOL", "xscale": 9.2, "yscale": 9.2})
        _text(ps, f"降壓變壓器 3φTR {sp_sm['tr_kva']}kVA ({sp['tr_secondary_spec']})", in_x + 7.5, py_box + ph_box - 10.5, 2.0, "CALC")
        y_nfb = py_box + ph_box - 17.5
        _line(ps, in_x, py_box + ph_box - 13.1, in_x, y_nfb, "FEEDER")
    else:
        y_nfb = py_box + ph_box - 10.0
    yb_m = _draw_v_breaker(ps, in_x, y_nfb, 3, sp_sm["main_nfb_at"], sp_sm["main_nfb_af"], sp_sm["main_nfb_icu"], False, 8.0)
    bus_y = py_box + ph_box - 36.0
    _line(ps, in_x, yb_m, in_x, bus_y, "FEEDER")
    _line(ps, px + 10, bus_y, px + pw - 10, bus_y, "BUSBAR")
    _dot(ps, in_x, bus_y, 0.50, "BUSBAR")
    _text(ps, f"\"{sp['panel_id']}\" CU BUS {sp_sm['busbar_spec']}  總負載 {sp_sm['total_demand_kva']}kVA ({sp_sm['main_current_a']}A)", px + 12, bus_y + 2.5, 2.0, "TEXT")

    step_x = min((pw - 52.0) / max(len(rows), 1), 35.0)
    drawn_cols = []
    for i, c in enumerate(rows):
        cx = px + 26.0 + i * step_x
        if cx > px + pw - 24:
            break
        drawn_cols.append((cx, c))
        _dot(ps, cx, bus_y, 0.40, "BUSBAR")
        _line(ps, cx, bus_y, cx, bus_y - 4.5, "FEEDER")
        _text(ps, str(c["circuit_no"]), cx + 1.0, bus_y - 2.3, 2.0, "TEXT")
        if c["is_spare"]:
            _draw_v_breaker(ps, cx, bus_y - 4.5, c["nfb_poles"], 15, 100, "15kA", False, 7.2)
        else:
            yb = _draw_v_breaker(ps, cx, bus_y - 4.5, c["nfb_poles"], c["nfb_at"], c["nfb_af"], "15kA", c["breaker_type"] == "ELCB", 7.2)
            _draw_feeder_with_panel_boundary(ps, cx, yb, py_box, py_field, c)

    sub_proj_like = {**proj, "panel_name": sp["panel_id"], "system_voltage": sp["system_voltage"], "system_phase": sp["system_phase"]}
    sub_sm_like = {
        **sp_sm,
        "ct_ratio": "-",
        "main_cable_mm2": sp_sm["feeder_cable_label"].split("XLPE ")[-1].split(",")[0] if "XLPE " in sp_sm["feeder_cable_label"] else "-",
        "main_cable_label": sp_sm["feeder_cable_label"],
        "main_vd_pct": sp_sm["feeder_vd_pct"],
    }
    _draw_v1_aligned_load_table(ps, px, y0 + 2.0, px + pw + 6.0, 52.0, drawn_cols, sub_sm_like, sub_proj_like)


def _draw_dedicated_load_table_sheet(ps, proj: Dict, circuits: List[Dict], sm: Dict):
    """Draw a dedicated full-page A3 Load Schedule Sheet (迴路負載明細表獨立頁) with untruncated rows!"""
    _draw_title_block(
        ps,
        proj,
        title_override=f"{proj['panel_name']} 迴路負載明細表",
        dwg_no_override=f"{proj.get('drawing_no', 'J-003')}-T1",
    )
    x0 = MARGIN_L
    y0 = MARGIN_B + (26.0 if proj.get("title_block") == "v1_approved" else (24.0 if proj.get("title_block") == "nantai_arch" else 0.0))
    _text(
        ps,
        f"\"{proj['panel_name']}\" 配電盤迴路負載明細及壓降計算表 ({proj['system_phase']} {proj['system_voltage']}V)",
        x0 + 198.0,
        281.5,
        4.0,
        "TITLE",
        TextEntityAlignment.MIDDLE_CENTER,
    )
    _draw_load_table(ps, x0 + 2.0, y0 + 4.0, 396.0, 273.0 - (y0 + 4.0), circuits, sm, proj)


def _draw_load_table(msp, x: float, y: float, w: float, h: float, circuits: List[Dict], sm: Dict, proj: Dict):
    _rect(msp, x, y, w, h, "TABLE")
    headers = ["迴路", "負載名稱", "kVA", "電流A", "A相", "B相", "C相", "電壓/相線", "斷路器", "控制說明", "線徑/管徑", "壓降%"]
    ratios = [0.04, 0.13, 0.055, 0.055, 0.055, 0.055, 0.055, 0.08, 0.085, 0.145, 0.19, 0.055]
    col_x = [x]
    for r in ratios:
        col_x.append(col_x[-1] + w * r)
    for cx in col_x[1:-1]:
        _line(msp, cx, y, cx, y + h, "TABLE")

    hdr_h = 7.0
    sum_h = 7.0
    _line(msp, x, y + h - hdr_h, x + w, y + h - hdr_h, "TABLE")
    _line(msp, x, y + sum_h, x + w, y + sum_h, "TABLE")
    for idx, label in enumerate(headers):
        _text(msp, label, (col_x[idx] + col_x[idx + 1]) / 2, y + h - hdr_h / 2, 2.0, "TEXT", TextEntityAlignment.MIDDLE_CENTER)

    max_rows = min(len(circuits), max(1, int((h - hdr_h - sum_h) / 5.4)))
    row_h = min((h - hdr_h - sum_h) / max(max_rows, 1), 8.5)
    for i in range(max_rows):
        c = circuits[i]
        ry = y + h - hdr_h - (i + 1) * row_h
        _line(msp, x, ry, x + w, ry, "FRAME_THIN")
        cm_short = (c.get("ctrl_modes") or "無").split("(")[0][:9]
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
        f"CT {sm.get('ct_ratio','-')}",
        sm["main_cable_label"],
        f"{sm['main_vd_pct']:.2f}%",
    ]
    for j, v in enumerate(tot_vals):
        _text(msp, v, (col_x[j] + col_x[j + 1]) / 2, y + sum_h / 2, 2.0, "CALC", TextEntityAlignment.MIDDLE_CENTER)


def generate_dxf(data: Dict, output_path: str | Path) -> Path:
    doc = ezdxf.new("R2018")
    _setup_doc(doc)
    msp = doc.modelspace()

    # Sheet 0 (X = 0..420, Y = 0..297): Main Single-Line Diagram in Model Space 1:1 + Paper Space Layout1 1:1 Viewport
    ms_sheet0 = _OffsetTarget(msp, 0.0, 0.0)
    _draw_title_block(ms_sheet0, data["project"])
    if data["project"].get("mode") == "building":
        _draw_building_mode(ms_sheet0, data)
    else:
        _draw_lcp_mode(ms_sheet0, data)
    ps = doc.layouts.get("Layout1")
    _setup_1to1_paper_layout(ps, 0.0)

    next_sheet_idx = 1

    # Sheet 1 (X = 460..880): Dedicated A3 Load Schedule in Model Space 1:1 + Paper Space 負載明細表 1:1 Viewport
    if data["project"].get("load_table_mode") == "separate_page" or "負載明細表" not in doc.layouts:
        tbl_dx = SHEET_STEP_X * next_sheet_idx
        next_sheet_idx += 1
        ms_tbl = _OffsetTarget(msp, tbl_dx, 0.0)
        _draw_dedicated_load_table_sheet(ms_tbl, data["project"], data["circuits"], data["summary"])
        tbl_layout = doc.layouts.new("負載明細表")
        _setup_1to1_paper_layout(tbl_layout, tbl_dx)

    # Sheet 2+: Dedicated Sub-Distribution Panels in Model Space 1:1 + Paper Space 分盤_<ID> 1:1 Viewports
    for idx, sp_data in enumerate(data.get("sub_panels", []), start=1):
        sp_id = sp_data["sub_panel"]["panel_id"]
        lname = f"分盤_{sp_id}"
        if lname not in doc.layouts:
            sp_dx = SHEET_STEP_X * next_sheet_idx
            next_sheet_idx += 1
            ms_sp = _OffsetTarget(msp, sp_dx, 0.0)
            _draw_dedicated_subpanel_sheet(ms_sp, data["project"], sp_data, idx)
            sp_layout = doc.layouts.new(lname)
            _setup_1to1_paper_layout(sp_layout, sp_dx)

    max_x = SHEET_STEP_X * (next_sheet_idx - 1) + SHEET_W
    doc.header["$EXTMIN"] = (0.0, 0.0, 0.0)
    doc.header["$EXTMAX"] = (max_x, SHEET_H, 0.0)
    doc.header["$PEXTMIN"] = (0.0, 0.0, 0.0)
    doc.header["$PEXTMAX"] = (SHEET_W, SHEET_H, 0.0)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out)
    return out
