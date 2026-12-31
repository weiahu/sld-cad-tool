"""AutoCAD LT 2025 pure standard AutoLISP (.lsp) generator with 2-circuit ATS, PT-VS-APFR-PM loop, panel boundary, and Sub-Panels.

Strictly avoids vlax-* / ActiveX / COM / DCL so it runs natively on AutoCAD LT 2024/2025+.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List


def _esc(s: str) -> str:
    return str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def generate_lisp(data: Dict, output_path: str | Path) -> Path:
    proj = data["project"]
    circuits: List[Dict] = data["circuits"]
    sub_panels: List[Dict] = data.get("sub_panels", [])
    sm = data["summary"]
    tb = proj.get("title_block", "v1_approved")
    same_sp = sub_panels[0] if (sub_panels and proj.get("mode") == "building" and proj.get("subpanel_layout", "same_sheet") == "same_sheet") else None

    lines: List[str] = [
        ";;; =============================================================",
        f";;; AutoCAD LT 2025 A3 單線圖自動繪製腳本 ({proj['panel_name']})",
        ";;; 圖例依據: J-003-008_電力系統單線圖.dwg + 南台中淨水廠建築單線圖 + 第16401章規範",
        ";;; 包含: 雙迴路一次側ATS(市電N.C+發電機N.O) / 雙鋸齒1φPTx3 / VS-VM直連APFR與PM / 盤體端子⊘ / 需用分電盤",
        ";;; 文字規範: 圖紙空間 / 微軟正黑體 (msjh.ttc) / 內文 2.0mm / 標題 4.0mm",
        ";;; 使用方式: 在 AutoCAD LT 2025 執行 APPLOAD 載入後，輸入 DRAWSLD",
        ";;; =============================================================",
        "",
        "(defun sld:make-layer (name col)",
        "  (if (not (tblsearch \"LAYER\" name))",
        "    (entmake (list (cons 0 \"LAYER\")",
        "                   (cons 100 \"AcDbSymbolTableRecord\")",
        "                   (cons 100 \"AcDbLayerTableRecord\")",
        "                   (cons 2 name)(cons 70 0)(cons 62 col)))))",
        "",
        "(defun sld:make-style (sname fname)",
        "  (if (not (tblsearch \"STYLE\" sname))",
        "    (entmake (list (cons 0 \"STYLE\")",
        "                   (cons 100 \"AcDbSymbolTableRecord\")",
        "                   (cons 100 \"AcDbTextStyleTableRecord\")",
        "                   (cons 2 sname)(cons 70 0)(cons 40 0.0)(cons 41 1.0)(cons 3 fname)))))",
        "",
        "(defun sld:line (x1 y1 x2 y2 lay)",
        "  (entmake (list (cons 0 \"LINE\")(cons 8 lay)",
        "                 (cons 10 (list x1 y1 0.0))(cons 11 (list x2 y2 0.0)))))",
        "",
        "(defun sld:rect (x y w h lay)",
        "  (sld:line x y (+ x w) y lay)",
        "  (sld:line (+ x w) y (+ x w) (+ y h) lay)",
        "  (sld:line (+ x w) (+ y h) x (+ y h) lay)",
        "  (sld:line x (+ y h) x y lay))",
        "",
        "(defun sld:circle (cx cy r lay)",
        "  (entmake (list (cons 0 \"CIRCLE\")(cons 8 lay)(cons 10 (list cx cy 0.0))(cons 40 r))))",
        "",
        "(defun sld:arc (cx cy r a1 a2 lay)",
        "  (entmake (list (cons 0 \"ARC\")(cons 8 lay)(cons 10 (list cx cy 0.0))",
        "                 (cons 40 r)(cons 50 (* pi (/ a1 180.0)))(cons 51 (* pi (/ a2 180.0))))))",
        "",
        "(defun sld:text (s x y h lay align)",
        "  (entmake (list (cons 0 \"TEXT\")(cons 8 lay)(cons 7 \"MSJH\")(cons 40 h)(cons 1 s)",
        "                 (cons 10 (list x y 0.0))(cons 11 (list x y 0.0))",
        "                 (cons 72 align)(cons 73 (if (= align 4) 2 0)))))",
        "",
        ";; 盤體出線端子 c2 (⊘)",
        "(defun sld:term (cx cy)",
        "  (sld:circle cx cy 0.9 \"SYMBOL\")",
        "  (sld:line (- cx 0.65) (- cy 0.65) (+ cx 0.65) (+ cy 0.65) \"SYMBOL\"))",
        "",
        ";; 接地排 E8054 [o o] + 接地符號",
        "(defun sld:gndbar (xr ypos)",
        "  (sld:rect (- xr 7.5) (- ypos 1.2) 6.0 2.4 \"GROUND\")",
        "  (sld:circle (- xr 6.0) ypos 0.55 \"GROUND\")",
        "  (sld:circle (- xr 3.2) ypos 0.55 \"GROUND\")",
        "  (sld:line (- xr 1.5) ypos (+ xr 3.5) ypos \"GROUND\")",
        "  (sld:line (+ xr 3.5) ypos (+ xr 3.5) (- ypos 1.8) \"GROUND\")",
        "  (sld:line (+ xr 1.7) (- ypos 1.8) (+ xr 5.3) (- ypos 1.8) \"GROUND\")",
        "  (sld:line (+ xr 2.3) (- ypos 2.6) (+ xr 4.7) (- ypos 2.6) \"GROUND\"))",
        "",
        ";; 需用分電盤符號: 動力分盤 PDP (⊠) / 照明分盤 LDP (◢) / 電熱器 ([H])",
        "(defun sld:pdp (cx ytop)",
        "  (sld:rect (- cx 3.2) (- ytop 4.0) 6.4 4.0 \"SYMBOL\")",
        "  (sld:line (- cx 3.2) ytop (+ cx 3.2) (- ytop 4.0) \"SYMBOL\")",
        "  (sld:line (- cx 3.2) (- ytop 4.0) (+ cx 3.2) ytop \"SYMBOL\"))",
        "",
        "(defun sld:ldp (cx ytop)",
        "  (sld:rect (- cx 3.2) (- ytop 4.0) 6.4 4.0 \"SYMBOL\")",
        "  (sld:line (- cx 3.2) (- ytop 4.0) (+ cx 3.2) ytop \"SYMBOL\")",
        "  (sld:line (- cx 1.6) (- ytop 4.0) (+ cx 3.2) (- ytop 1.0) \"SYMBOL\")",
        "  (sld:line cx (- ytop 4.0) (+ cx 3.2) (- ytop 2.0) \"SYMBOL\"))",
        "",
        "(defun sld:heater (cx ytop)",
        "  (sld:rect (- cx 2.1) (- ytop 4.2) 4.2 4.2 \"SYMBOL\")",
        "  (sld:text \"H\" cx (- ytop 2.1) 2.0 \"TEXT\" 4))",
        "",
        ";; 母圖 E8015 / E8016 垂直斷路器 (NFB / ELCB)",
        "(defun sld:vbreaker (cx ytop lbl is-elcb)",
        "  (sld:circle cx (- ytop 0.4) 0.4 \"SYMBOL\")",
        "  (sld:circle cx (- ytop 3.4) 0.4 \"SYMBOL\")",
        "  (sld:arc (- cx 0.4) (- ytop 1.9) 1.65 297.0 63.0 \"SYMBOL\")",
        "  (if is-elcb",
        "    (progn",
        "      (sld:line (+ cx 0.8) (- ytop 4.3) (- cx 1.2) (- ytop 4.3) \"CONTROL\")",
        "      (sld:line (- cx 1.2) (- ytop 4.3) (+ cx 0.8) (- ytop 4.9) \"CONTROL\")",
        "      (sld:line (+ cx 0.8) (- ytop 4.9) (- cx 1.2) (- ytop 5.5) \"CONTROL\")",
        "      (sld:line (- cx 1.2) (- ytop 5.5) (+ cx 2.0) (- ytop 5.5) \"CONTROL\")",
        "      (sld:line (+ cx 2.0) (- ytop 5.5) (+ cx 2.0) (- ytop 1.9) \"CONTROL\")",
        "      (sld:line (+ cx 2.0) (- ytop 1.9) (+ cx 1.25) (- ytop 1.9) \"CONTROL\")",
        "      (sld:line cx (- ytop 3.8) cx (- ytop 6.0) \"SYMBOL\")))",
        "  (sld:text lbl (+ cx 2.4) (- ytop 1.9) 2.0 \"TEXT\" 0))",
        "",
        ";; 母圖 E8015 水平斷路器 ○⌒○",
        "(defun sld:hnfb (xl cy lbl)",
        "  (sld:circle (+ xl 0.35) cy 0.35 \"SYMBOL\")",
        "  (sld:circle (+ xl 2.95) cy 0.35 \"SYMBOL\")",
        "  (sld:arc (+ xl 1.65) (- cy 0.35) 1.40 27.0 153.0 \"SYMBOL\")",
        "  (sld:text lbl (+ xl 1.65) (+ cy 2.0) 2.0 \"TEXT\" 4))",
        "",
        ";; 雙繞組對向鋸齒 1φPTx3 (E8022_H)",
        "(defun sld:pt-double (x0 y0)",
        "  (sld:line x0 y0 (+ x0 1.6) (- y0 1.8) \"SYMBOL\")(sld:line (+ x0 1.6) (- y0 1.8) (+ x0 3.2) y0 \"SYMBOL\")",
        "  (sld:line (+ x0 3.2) y0 (+ x0 4.8) (- y0 1.8) \"SYMBOL\")(sld:line (+ x0 4.8) (- y0 1.8) (+ x0 6.4) y0 \"SYMBOL\")",
        "  (sld:line (+ x0 6.4) y0 (+ x0 8.0) (- y0 1.8) \"SYMBOL\")(sld:line (+ x0 8.0) (- y0 1.8) (+ x0 9.6) y0 \"SYMBOL\")",
        "  (sld:line x0 (- y0 4.6) (+ x0 1.6) (- y0 2.8) \"SYMBOL\")(sld:line (+ x0 1.6) (- y0 2.8) (+ x0 3.2) (- y0 4.6) \"SYMBOL\")",
        "  (sld:line (+ x0 3.2) (- y0 4.6) (+ x0 4.8) (- y0 2.8) \"SYMBOL\")(sld:line (+ x0 4.8) (- y0 2.8) (+ x0 6.4) (- y0 4.6) \"SYMBOL\")",
        "  (sld:line (+ x0 6.4) (- y0 4.6) (+ x0 8.0) (- y0 2.8) \"SYMBOL\")(sld:line (+ x0 8.0) (- y0 2.8) (+ x0 9.6) (- y0 4.6) \"SYMBOL\"))",
        "",
        "(defun C:DRAWSLD ( / old-cmdecho old-osmode)",
        "  (setq old-cmdecho (getvar \"CMDECHO\") old-osmode (getvar \"OSMODE\"))",
        "  (setvar \"CMDECHO\" 0)(setvar \"OSMODE\" 0)",
        "  (if (/= (getvar \"TILEMODE\") 0) (setvar \"TILEMODE\" 0))",
        "  (sld:make-style \"MSJH\" \"msjh.ttc\")",
        "  (sld:make-layer \"FRAME\" 7)(sld:make-layer \"PANEL_BOX\" 3)(sld:make-layer \"BUSBAR\" 1)",
        "  (sld:make-layer \"FEEDER\" 7)(sld:make-layer \"SYMBOL\" 3)(sld:make-layer \"CONTROL\" 5)",
        "  (sld:make-layer \"GROUND\" 3)(sld:make-layer \"CALC\" 4)(sld:make-layer \"TEXT\" 7)(sld:make-layer \"TITLE\" 7)",
    ]

    if tb != "none":
        th = 26.0 if tb == "v1_approved" else 24.0
        lines += [
            "  (sld:rect 0.0 0.0 420.0 297.0 \"FRAME\")",
            "  (sld:rect 12.0 8.0 400.0 281.0 \"FRAME\")",
            f"  (sld:rect 12.0 8.0 400.0 {th:.1f} \"FRAME\")",
            f"  (sld:text \"{_esc(proj.get('org_name',''))}\" 53.0 {8.0 + th * 0.72:.1f} 4.0 \"TITLE\" 4)",
            f"  (sld:text \"{_esc(proj.get('project_name',''))}\" 53.0 {8.0 + th * 0.25:.1f} 2.0 \"TEXT\" 4)",
            f"  (sld:text \"{_esc(proj.get('drawing_title',''))}\" 308.0 {8.0 + th * 0.65:.1f} 4.0 \"TITLE\" 4)",
            f"  (sld:text \"圖號: {_esc(proj.get('drawing_no',''))}  日期: {_esc(proj.get('rev_date',''))}\" 308.0 {8.0 + th * 0.18:.1f} 2.0 \"TEXT\" 4)",
        ]

    y_base = 8.0 + (26.0 if tb == "v1_approved" else (24.0 if tb == "nantai_arch" else 0.0))
    py_box = 175.0 if same_sp else 124.0
    py_field = 159.0 if same_sp else 99.0
    ph_box = 268.0 - py_box
    bus_y = 220.0 if same_sp else 216.0
    inc_x = 140.0 if proj.get("mode") == "building" else 212.0
    px_box = 16.0 if proj.get("mode") == "building" else 102.0
    pw_box = 384.0 if proj.get("mode") == "building" else 302.0

    lines += [
        f"  (sld:text \"{_esc(proj['panel_name'])} 單線系統圖 ({_esc(proj['system_phase'])} {proj['system_voltage']}V)\" 275.0 283.0 4.0 \"TITLE\" 4)",
        f"  (sld:rect {px_box:.1f} {py_box:.1f} {pw_box:.1f} {ph_box:.1f} \"PANEL_BOX\")",
        f"  (sld:gndbar {px_box + pw_box:.1f} {py_box + 6.0:.1f})",
    ]

    if proj.get("has_ats"):
        nx, ex = inc_x - 14.0, inc_x + 14.0
        lines += [
            "  ;; 雙迴路一次側 ATS (左: 台電市電 N.C / 右: 緊急發電機 G N.O + M/E連鎖)",
            f"  (sld:line {nx:.1f} 279.0 {nx:.1f} 272.0 \"FEEDER\")",
            f"  (sld:vbreaker {nx:.1f} 272.0 \"{sm['ats_poles']} {sm['main_nfb_at']}/{sm['main_nfb_af']}\" nil)",
            f"  (sld:line {nx:.1f} 268.2 {nx:.1f} 264.0 \"FEEDER\")",
            f"  (sld:circle {ex:.1f} 278.5 3.0 \"SYMBOL\")(sld:text \"G\" {ex:.1f} 278.5 2.0 \"TITLE\" 4)",
            f"  (sld:text \"發電機 {sm['dg_kw']}kW (FR耐燃)\" {ex + 4.0:.1f} 278.5 2.0 \"CONTROL\" 0)",
            f"  (sld:line {ex:.1f} 275.5 {ex:.1f} 272.0 \"FEEDER\")",
            f"  (sld:vbreaker {ex:.1f} 272.0 \"{sm['ats_poles']} {sm['main_nfb_at']}/{sm['main_nfb_af']}\" nil)",
            f"  (sld:line {ex:.1f} 268.2 {ex:.1f} 264.0 \"FEEDER\")",
            f"  (sld:rect {inc_x - 22.0:.1f} 255.0 44.0 11.5 \"CONTROL\")",
            f"  (sld:circle {nx:.1f} 263.5 0.6 \"SYMBOL\")(sld:text \"N.C\" {nx - 3.5:.1f} 263.5 2.0 \"TEXT\" 4)",
            f"  (sld:circle {ex:.1f} 263.5 0.6 \"SYMBOL\")(sld:text \"N.O\" {ex + 3.5:.1f} 263.5 2.0 \"CONTROL\" 4)",
            f"  (sld:circle {inc_x:.1f} 257.4 0.6 \"SYMBOL\")(sld:line {inc_x:.1f} 258.0 {nx + 0.5:.1f} 263.0 \"SYMBOL\")",
            f"  (sld:text \"ATS {sm['ats_poles']}P M/E連鎖\" {inc_x:.1f} 262.0 2.0 \"CONTROL\" 4)",
            f"  (sld:line {inc_x:.1f} 256.8 {inc_x:.1f} {bus_y:.1f} \"FEEDER\")",
        ]
    else:
        lines += [
            f"  (sld:line {inc_x:.1f} 276.0 {inc_x:.1f} {bus_y:.1f} \"FEEDER\")",
            f"  (sld:rect {inc_x - 7.0:.1f} 256.0 14.0 9.0 \"SYMBOL\")(sld:text \"KS 3P {sm['ks_amp']}A\" {inc_x - 16.0:.1f} 260.0 2.0 \"TEXT\" 4)",
        ]

    pt_x = inc_x + 26.5
    x_sec = pt_x + 21.0
    apfr_cx = inc_x + 26.5
    pm_cx = x_sec
    ct_y = bus_y + 7.5
    pt_y = bus_y + 29.0

    lines += [
        f"  (sld:vbreaker {inc_x:.1f} {bus_y + 26.0:.1f} \"{sm['ats_poles']} {sm['main_nfb_at']}/{sm['main_nfb_af']} {sm['main_nfb_icu']}\" nil)",
        f"  (sld:line {inc_x:.1f} {pt_y:.1f} {inc_x + 9.5:.1f} {pt_y:.1f} \"CONTROL\")",
        f"  (sld:hnfb {inc_x + 9.5:.1f} {pt_y:.1f} \"3 15/100\")",
        f"  (sld:line {inc_x + 12.8:.1f} {pt_y:.1f} {pt_x:.1f} {pt_y:.1f} \"CONTROL\")",
        f"  (sld:pt-double {pt_x:.1f} {pt_y:.1f})",
        f"  (sld:text \"1φPTx3 500VA\" {pt_x + 4.8:.1f} {pt_y + 2.6:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {pt_x + 9.6:.1f} {pt_y - 4.6:.1f} {x_sec:.1f} {pt_y - 4.6:.1f} \"CONTROL\")",
        "  ;; PT 二次側經 3-2A 接 VS/VM 並直連 APFR 與 PM",
        f"  (sld:line {x_sec:.1f} {ct_y + 28.0:.1f} {x_sec:.1f} {ct_y + 2.1:.1f} \"CONTROL\")",
        f"  (sld:rect {x_sec - 0.7:.1f} {ct_y + 5.1:.1f} 1.4 2.8 \"SYMBOL\")(sld:text \"3-2A\" {x_sec - 4.2:.1f} {ct_y + 6.5:.1f} 2.0 \"TEXT\" 4)",
        f"  (sld:line {x_sec:.1f} {ct_y + 3.6:.1f} {apfr_cx:.1f} {ct_y + 3.6:.1f} \"CONTROL\")(sld:line {apfr_cx:.1f} {ct_y + 3.6:.1f} {apfr_cx:.1f} {ct_y + 1.7:.1f} \"CONTROL\")",
        f"  (sld:line {x_sec:.1f} {ct_y + 3.6:.1f} {x_sec + 6.8:.1f} {ct_y + 3.6:.1f} \"CONTROL\")(sld:line {x_sec + 6.8:.1f} {ct_y + 3.6:.1f} {x_sec + 6.8:.1f} {ct_y + 4.9:.1f} \"CONTROL\")",
        f"  (sld:rect {x_sec + 4.6:.1f} {ct_y + 4.9:.1f} 4.4 3.2 \"CONTROL\")(sld:text \"VS\" {x_sec + 6.8:.1f} {ct_y + 6.5:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {x_sec + 9.0:.1f} {ct_y + 6.5:.1f} {x_sec + 11.2:.1f} {ct_y + 6.5:.1f} \"CONTROL\")(sld:circle {x_sec + 13.0:.1f} {ct_y + 6.5:.1f} 1.8 \"CONTROL\")(sld:text \"VM\" {x_sec + 13.0:.1f} {ct_y + 6.5:.1f} 2.0 \"CONTROL\" 4)",
        "  ;; CTx3 + AS + AM + APFR + PM",
        f"  (sld:line {inc_x + 1.5:.1f} {ct_y + 1.2:.1f} {inc_x - 1.5:.1f} {ct_y + 0.4:.1f} \"SYMBOL\")(sld:line {inc_x - 1.5:.1f} {ct_y + 0.4:.1f} {inc_x + 1.5:.1f} {ct_y - 0.4:.1f} \"SYMBOL\")",
        f"  (sld:text \"CTx3 {sm['ct_ratio']}\" {inc_x - 11.0:.1f} {ct_y:.1f} 2.0 \"TEXT\" 4)",
        f"  (sld:line {inc_x + 1.8:.1f} {ct_y:.1f} {inc_x + 8.2:.1f} {ct_y:.1f} \"CONTROL\")(sld:rect {inc_x + 8.2:.1f} {ct_y - 1.7:.1f} 4.6 3.4 \"CONTROL\")(sld:text \"AS\" {inc_x + 10.5:.1f} {ct_y:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:circle {inc_x + 16.2:.1f} {ct_y - 4.2:.1f} 1.9 \"CONTROL\")(sld:text \"AM\" {inc_x + 16.2:.1f} {ct_y - 4.2:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {inc_x + 12.8:.1f} {ct_y:.1f} {apfr_cx - 4.3:.1f} {ct_y:.1f} \"CONTROL\")(sld:rect {apfr_cx - 4.3:.1f} {ct_y - 1.7:.1f} 8.6 3.4 \"CONTROL\")(sld:text \"APFR\" {apfr_cx:.1f} {ct_y:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {apfr_cx + 4.3:.1f} {ct_y:.1f} {pm_cx - 2.1:.1f} {ct_y:.1f} \"CONTROL\")(sld:circle {pm_cx:.1f} {ct_y:.1f} 2.1 \"CONTROL\")(sld:text \"PM\" {pm_cx:.1f} {ct_y:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {px_box + 8.0:.1f} {bus_y:.1f} {px_box + pw_box - 8.0:.1f} {bus_y:.1f} \"BUSBAR\")",
    ]

    aux_rows = []
    if proj.get("aux_lighting", True):
        aux_rows.append(("2 15/100", "盤內照明 10W LEDx1"))
    if proj.get("aux_temp_humid", True):
        aux_rows.append(("2 15/100", "溫濕度控制器x1"))
    if proj.get("aux_indicator", True):
        aux_rows.append(("3 15/100", "電源指示燈 (R)"))
    if proj.get("aux_fan_heater", True):
        aux_rows.append(("2 15/100", "風扇x2及150W電熱器x1"))
    if proj.get("aux_ctrl_power", True):
        aux_rows.append(("2 15/100", "控制電源"))
    for idx, (al, ad) in enumerate(aux_rows):
        ay = ct_y + 10.2 + (len(aux_rows) - 1 - idx) * 5.0
        lines.append(f"  (sld:line {x_sec:.1f} {ay:.1f} {x_sec + 6.5:.1f} {ay:.1f} \"CONTROL\")(sld:hnfb {x_sec + 6.5:.1f} {ay:.1f} \"{al}\")(sld:text \"{_esc(ad)}\" {x_sec + 18.0:.1f} {ay:.1f} 2.0 \"TEXT\" 0)")

    n = max(len(circuits), 1)
    step_x = min((pw_box - 26.0) / n, 32.0 if proj.get("mode") == "building" else 21.0)
    for i, c in enumerate(circuits):
        cx = px_box + 16.0 + i * step_x
        if cx > px_box + pw_box - 10.0:
            break
        is_e = "T" if (not c["is_spare"] and c["breaker_type"] == "ELCB") else "nil"
        bl = "備用" if c["is_spare"] else f"{c['nfb_poles']} {c['nfb_at']}/{c['nfb_af']}"
        lines.append(f"  (sld:line {cx:.2f} {bus_y:.1f} {cx:.2f} {bus_y - 4.5:.1f} \"FEEDER\")(sld:vbreaker {cx:.2f} {bus_y - 4.5:.1f} \"{_esc(bl)}\" {is_e})")
        if not c["is_spare"]:
            cm = c.get("ctrl_modes") or ""
            load_cy = py_field + 10.5
            if "電容器組" in cm:
                lines.append(f"  (sld:line {cx:.2f} {bus_y - 9.0:.1f} {cx:.2f} {bus_y - 16.0:.1f} \"FEEDER\")(sld:rect {cx - 2.2:.2f} {bus_y - 16.0:.1f} 4.4 3.2 \"CONTROL\")(sld:text \"MC\" {cx:.2f} {bus_y - 14.4:.1f} 2.0 \"CONTROL\" 4)")
                lines.append(f"  (sld:line {apfr_cx:.2f} {ct_y - 4.5:.1f} {cx:.2f} {ct_y - 4.5:.1f} \"CONTROL\")")
            elif "插座" in cm:
                lines.append(f"  (sld:line {cx:.2f} {bus_y - 9.0:.1f} {cx:.2f} {bus_y - 15.0:.1f} \"FEEDER\")(sld:circle {cx:.2f} {bus_y - 17.0:.1f} 2.0 \"SYMBOL\")")
            else:
                lines.append(f"  (sld:line {cx:.2f} {bus_y - 9.0:.1f} {cx:.2f} {load_cy + 3.2:.1f} \"FEEDER\")(sld:term {cx:.2f} {py_box:.1f})")
                if "動力分盤" in cm:
                    lines.append(f"  (sld:pdp {cx:.2f} {load_cy + 2.0:.1f})")
                elif "照明分盤" in cm:
                    lines.append(f"  (sld:ldp {cx:.2f} {load_cy + 2.0:.1f})")
                elif "電熱器" in cm or "烘手機" in cm:
                    lines.append(f"  (sld:heater {cx:.2f} {load_cy + 2.0:.1f})")
                else:
                    lines.append(f"  (sld:circle {cx:.2f} {load_cy:.1f} 3.2 \"SYMBOL\")(sld:text \"M\" {cx:.2f} {load_cy:.1f} 2.0 \"TEXT\" 4)")
                lbl = f"\"{c['sub_panel_id']}\"" if c.get("sub_panel_id") else c["description"][:4]
                lines.append(f"  (sld:text \"{_esc(lbl)}\" {cx:.2f} {py_field + 4.2:.1f} 2.0 \"TEXT\" 4)")
                lines.append(f"  (sld:text \"{c['kva']:.2f}kVA\" {cx:.2f} {py_field + 0.8:.1f} 2.0 \"CALC\" 4)")

    if same_sp:
        sp = same_sp["sub_panel"]
        sp_rows = same_sp["circuits"]
        sp_sm = same_sp["summary"]
        lines += [
            "  ;; 同頁下方需用分電盤",
            "  (sld:rect 16.0 107.5 384.0 39.5 \"PANEL_BOX\")(sld:gndbar 400.0 112.5)",
            f"  (sld:text \"需用分電盤 {_esc(sp['panel_id'])} (接自第{sp['upstream_circuit_no']}迴路 {sp_sm['total_demand_kva']}kVA)\" 24.0 149.2 2.0 \"TITLE\" 0)",
            "  (sld:line 112.0 152.0 112.0 129.5 \"FEEDER\")(sld:line 26.0 129.5 390.0 129.5 \"BUSBAR\")",
        ]
        sp_step = min(356.0 / max(len(sp_rows), 1), 32.0)
        for j, sr in enumerate(sp_rows):
            scx = 34.0 + j * sp_step
            bl_s = "備用" if sr["is_spare"] else f"{sr['nfb_poles']} {sr['nfb_at']}/{sr['nfb_af']}"
            lines.append(f"  (sld:line {scx:.2f} 129.5 {scx:.2f} 126.5 \"FEEDER\")(sld:vbreaker {scx:.2f} 126.5 \"{_esc(bl_s)}\" nil)")
            if not sr["is_spare"]:
                lines.append(f"  (sld:line {scx:.2f} 121.0 {scx:.2f} 105.0 \"FEEDER\")(sld:term {scx:.2f} 107.5)(sld:circle {scx:.2f} 101.8 2.8 \"SYMBOL\")")
                lines.append(f"  (sld:text \"{_esc(sr['description'][:4])}\" {scx:.2f} 95.5 2.0 \"TEXT\" 4)")

    lines += [
        f"  (sld:rect 12.0 {y_base + 1.5:.1f} 398.0 {56.0 if same_sp else 60.0:.1f} \"FRAME\")",
        f"  (sld:text \"合計: {sm['total_demand_kva']}kVA / {sm['main_current_a']}A / 主NFB {sm['main_nfb_at']}AT / CT {sm['ct_ratio']} / SC {sm['sc_unit_kvar']}x{sm['sc_steps']}kVAR\" 211.0 {y_base + 8.0:.1f} 2.0 \"CALC\" 4)",
        "  (command \"_.ZOOM\" \"_EXTENTS\")",
        "  (setvar \"OSMODE\" old-osmode)(setvar \"CMDECHO\" old-cmdecho)",
        "  (princ \"\\n[OK] A3 單線圖繪製完成！\\n\")(princ))",
        "(princ \"\\n已載入 SLD 自動繪圖腳本，請輸入 DRAWSLD 執行。\\n\")(princ)",
        "",
    ]

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
