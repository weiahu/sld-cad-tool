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
        ";;; 包含: 雙迴路一次側ATS(市電N.C+發電機N.O) / 對向鋸齒1φPTx3(E8022) / VS-VM直連APFR與PM / 盤體端子⊘ / 需用分電盤",
        ";;; 空間比例: 模型空間 (Model Space) 與 圖紙空間 (Paper Space) 採 1:1 (A3 420x297mm, 1單位=1mm)",
        ";;; 文字規範: 微軟正黑體 (msjh.ttc) / 內文 2.0mm / 標題 4.0mm",
        ";;; 使用方式: 在 AutoCAD LT 2025 執行 APPLOAD 載入後，輸入 DRAWSLD (或 SLDGEN)",
        ";;; =============================================================",
        "",
        "(defun sld:make-layer (name col)",
        "  (if (not (tblsearch \"LAYER\" name))",
        "    (entmake (list (cons 0 \"LAYER\")",
        "                   (cons 100 \"AcDbSymbolTableRecord\")",
        "                   (cons 100 \"AcDbLayerTableRecord\")",
        "                   (cons 2 name)(cons 70 0)(cons 62 col)))))",
        "",
        "(defun sld:make-nonplot-layer (name col)",
        "  (if (not (tblsearch \"LAYER\" name))",
        "    (entmake (list (cons 0 \"LAYER\")",
        "                   (cons 100 \"AcDbSymbolTableRecord\")",
        "                   (cons 100 \"AcDbLayerTableRecord\")",
        "                   (cons 2 name)(cons 70 0)(cons 62 col)(cons 290 0)))))",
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
        ";; 盤體出線端子 c2 (⊘ 放大)",
        "(defun sld:term (cx cy)",
        "  (sld:circle cx cy 1.22 \"SYMBOL\")",
        "  (sld:line (- cx 0.88) (- cy 0.88) (+ cx 0.88) (+ cy 0.88) \"SYMBOL\"))",
        "",
        ";; 接地排 E8054 [o o] + 接地符號 (放大)",
        "(defun sld:gndbar (xr ypos)",
        "  (sld:rect (- xr 8.6) (- ypos 1.5) 7.0 3.0 \"GROUND\")",
        "  (sld:circle (- xr 6.8) ypos 0.70 \"GROUND\")",
        "  (sld:circle (- xr 3.4) ypos 0.70 \"GROUND\")",
        "  (sld:line (- xr 1.6) ypos (+ xr 4.0) ypos \"GROUND\")",
        "  (sld:line (+ xr 4.0) ypos (+ xr 4.0) (- ypos 2.0) \"GROUND\")",
        "  (sld:line (+ xr 2.0) (- ypos 2.0) (+ xr 6.0) (- ypos 2.0) \"GROUND\")",
        "  (sld:line (+ xr 2.7) (- ypos 2.9) (+ xr 5.3) (- ypos 2.9) \"GROUND\"))",
        "",
        ";; 需用分電盤符號: 動力分盤 PDP (⊠) / 照明分盤 LDP (◢) / 電熱器 ([H])",
        "(defun sld:pdp (cx ytop)",
        "  (sld:rect (- cx 4.0) (- ytop 4.8) 8.0 4.8 \"SYMBOL\")",
        "  (sld:line (- cx 4.0) ytop (+ cx 4.0) (- ytop 4.8) \"SYMBOL\")",
        "  (sld:line (- cx 4.0) (- ytop 4.8) (+ cx 4.0) ytop \"SYMBOL\"))",
        "",
        "(defun sld:ldp (cx ytop)",
        "  (sld:rect (- cx 4.0) (- ytop 4.8) 8.0 4.8 \"SYMBOL\")",
        "  (sld:line (- cx 4.0) (- ytop 4.8) (+ cx 4.0) ytop \"SYMBOL\")",
        "  (sld:line (- cx 2.0) (- ytop 4.8) (+ cx 4.0) (- ytop 1.2) \"SYMBOL\")",
        "  (sld:line cx (- ytop 4.8) (+ cx 4.0) (- ytop 2.4) \"SYMBOL\"))",
        "",
        "(defun sld:heater (cx ytop)",
        "  (sld:rect (- cx 2.7) (- ytop 4.8) 5.4 4.8 \"SYMBOL\")",
        "  (sld:text \"H\" cx (- ytop 2.4) 2.0 \"TEXT\" 4))",
        "",
        ";; 母圖標準斷路器分數型式 (P  AT/AF  [kA])",
        "(defun sld:frac (xl fy poles at af icu)",
        "  (sld:text poles xl fy 2.0 \"TEXT\" 0)",
        "  (sld:line (+ xl 1.65) fy (+ xl 6.45) fy \"TEXT\")",
        "  (sld:text at (+ xl 4.05) (+ fy 1.35) 2.0 \"TEXT\" 4)",
        "  (sld:text af (+ xl 4.05) (- fy 1.35) 2.0 \"TEXT\" 4)",
        "  (if (/= icu \"\") (sld:text icu (+ xl 7.20) fy 2.0 \"TEXT\" 0)))",
        "",
        ";; 母圖 E8015 / E8016 垂直斷路器 (NFB / ELCB 放大＋分數型式)",
        "(defun sld:vbreaker (cx ytop poles at af icu is-elcb)",
        "  (sld:circle cx (- ytop 0.53) 0.53 \"SYMBOL\")",
        "  (sld:circle cx (- ytop 4.73) 0.53 \"SYMBOL\")",
        "  (sld:arc (- cx 0.53) (- ytop 2.63) 2.28 297.0 63.0 \"SYMBOL\")",
        "  (if is-elcb",
        "    (progn",
        "      (sld:line (+ cx 1.05) (- ytop 6.13) (- cx 1.75) (- ytop 6.13) \"CONTROL\")",
        "      (sld:line (- cx 1.75) (- ytop 6.13) (+ cx 1.05) (- ytop 6.83) \"CONTROL\")",
        "      (sld:line (+ cx 1.05) (- ytop 6.83) (- cx 1.75) (- ytop 7.53) \"CONTROL\")",
        "      (sld:line (- cx 1.75) (- ytop 7.53) (+ cx 2.8) (- ytop 7.53) \"CONTROL\")",
        "      (sld:line (+ cx 2.8) (- ytop 7.53) (+ cx 2.8) (- ytop 2.63) \"CONTROL\")",
        "      (sld:line (+ cx 2.8) (- ytop 2.63) (+ cx 1.75) (- ytop 2.63) \"CONTROL\")",
        "      (sld:line cx (- ytop 5.25) cx (- ytop 8.4) \"SYMBOL\")))",
        "  (if (= poles \"備用\")",
        "    (sld:text \"備用\" (+ cx 3.1) (- ytop 2.6) 2.0 \"TEXT\" 0)",
        "    (progn",
        "      (sld:frac (+ cx 3.1) (- ytop 1.85) poles at af \"\")",
        "      (if (/= icu \"\") (sld:text icu (+ cx 3.45) (- ytop 5.6) 2.0 \"TEXT\" 0))",
        "      (if is-elcb (progn (sld:text \"300mA\" (+ cx 3.45) (- ytop 7.85) 2.0 \"CONTROL\" 0)(sld:text \"0.1sec\" (+ cx 3.45) (- ytop 10.05) 2.0 \"CONTROL\" 0))))))",
        "",
        ";; 母圖 E8015 水平斷路器 ○⌒○ (放大＋分數型式)",
        "(defun sld:hnfb (xl cy poles at af icu)",
        "  (sld:circle (+ xl 0.50) cy 0.50 \"SYMBOL\")",
        "  (sld:circle (+ xl 4.40) cy 0.50 \"SYMBOL\")",
        "  (sld:arc (+ xl 2.45) (- cy 0.50) 2.12 27.0 153.0 \"SYMBOL\")",
        "  (sld:frac (+ xl 5.25) (+ cy 2.35) poles at af icu))",
        "",
        ";; 母圖 E8022 / CNS #28 標準比壓器 1φPTx3 (左右對向鋸齒 > < 串接於水平線上)",
        "(defun sld:pt-e8022 (x0 y0)",
        "  (sld:line x0 (- y0 1.26) (+ x0 1.26) (- y0 0.63) \"SYMBOL\")(sld:line (+ x0 1.26) (- y0 0.63) x0 y0 \"SYMBOL\")",
        "  (sld:line x0 y0 (+ x0 1.26) (+ y0 0.63) \"SYMBOL\")(sld:line (+ x0 1.26) (+ y0 0.63) x0 (+ y0 1.26) \"SYMBOL\")",
        "  (sld:line (+ x0 2.94) (- y0 1.26) (+ x0 1.68) (- y0 0.63) \"SYMBOL\")(sld:line (+ x0 1.68) (- y0 0.63) (+ x0 2.94) y0 \"SYMBOL\")",
        "  (sld:line (+ x0 2.94) y0 (+ x0 1.68) (+ y0 0.63) \"SYMBOL\")(sld:line (+ x0 1.68) (+ y0 0.63) (+ x0 2.94) (+ y0 1.26) \"SYMBOL\"))",
        "",
        "(defun C:DRAWSLD ( / old-cmdecho old-osmode old-clayer ss vi ve vp)",
        "  (setq old-cmdecho (getvar \"CMDECHO\") old-osmode (getvar \"OSMODE\") old-clayer (getvar \"CLAYER\"))",
        "  (setvar \"CMDECHO\" 0)(setvar \"OSMODE\" 0)",
        "  (setvar \"INSUNITS\" 4)(setvar \"MEASUREMENT\" 1)(setvar \"LTSCALE\" 1.0)(setvar \"PSLTSCALE\" 1)(setvar \"DIMSCALE\" 1.0)",
        "  ;; 1. 先於模型空間 (Model Space) 以 1:1 (1單位=1mm, A3 420x297) 繪製完整單線圖",
        "  (if (/= (getvar \"TILEMODE\") 1) (setvar \"TILEMODE\" 1))",
        "  (setvar \"LIMMIN\" '(0.0 0.0))(setvar \"LIMMAX\" '(420.0 297.0))",
        "  (sld:make-style \"MSJH\" \"msjh.ttc\")",
        "  (sld:make-nonplot-layer \"VIEWPORTS\" 8)",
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
    py_box = 176.0 if same_sp else 116.0
    py_field = 158.0 if same_sp else 91.0
    ph_box = 270.0 - py_box
    bus_y = 216.5 if same_sp else 215.5
    inc_x = 131.0 if proj.get("mode") == "building" else 212.0
    px_box = 16.0 if proj.get("mode") == "building" else 98.0
    pw_box = 388.0 if proj.get("mode") == "building" else 306.0

    lines += [
        f"  (sld:text \"{_esc(proj['panel_name'])} 單線系統圖 ({_esc(proj['system_phase'])} {proj['system_voltage']}V)\" 275.0 283.0 4.0 \"TITLE\" 4)",
        f"  (sld:rect {px_box:.1f} {py_box:.1f} {pw_box:.1f} {ph_box:.1f} \"PANEL_BOX\")",
        f"  (sld:gndbar {px_box + pw_box:.1f} {py_box + 6.0:.1f})",
    ]

    if proj.get("has_ats"):
        nx, ex = inc_x - 7.0, inc_x + 7.0
        ats_top, ats_h = 270.0, 9.2
        ats_bot = ats_top - ats_h
        lines += [
            "  ;; 雙迴路一次側 ATS (縮小版 24x9.2mm + 分數型式規格)",
            f"  (sld:line {nx:.1f} {ats_top + 11.5:.1f} {nx:.1f} {ats_top + 6.4:.1f} \"FEEDER\")",
            f"  (sld:vbreaker {nx:.1f} {ats_top + 6.4:.1f} \"{sm['ats_poles']}\" \"{sm['main_nfb_at']}\" \"{sm['main_nfb_af']}\" \"{sm['main_nfb_icu']}\" nil)",
            f"  (sld:line {nx:.1f} {ats_top + 1.2:.1f} {nx:.1f} {ats_top - 2.2:.1f} \"FEEDER\")",
            f"  (sld:circle {ex:.1f} {ats_top + 10.8:.1f} 2.8 \"SYMBOL\")(sld:text \"G\" {ex:.1f} {ats_top + 10.8:.1f} 2.0 \"TITLE\" 4)",
            f"  (sld:text \"發電機 {sm['dg_kw']}kW (FR耐燃)\" {ex + 4.2:.1f} {ats_top + 10.8:.1f} 2.0 \"CONTROL\" 0)",
            f"  (sld:line {ex:.1f} {ats_top + 8.0:.1f} {ex:.1f} {ats_top + 6.4:.1f} \"FEEDER\")",
            f"  (sld:vbreaker {ex:.1f} {ats_top + 6.4:.1f} \"{sm['ats_poles']}\" \"{sm['main_nfb_at']}\" \"{sm['main_nfb_af']}\" \"{sm['main_nfb_icu']}\" nil)",
            f"  (sld:line {ex:.1f} {ats_top + 1.2:.1f} {ex:.1f} {ats_top - 2.2:.1f} \"FEEDER\")",
            f"  (sld:rect {inc_x - 12.0:.1f} {ats_bot:.1f} 24.0 {ats_h:.1f} \"CONTROL\")",
            f"  (sld:circle {nx:.1f} {ats_top - 2.6:.1f} 0.62 \"SYMBOL\")(sld:text \"N.C\" {nx - 1.4:.1f} {ats_top - 2.6:.1f} 2.0 \"TEXT\" 2)",
            f"  (sld:circle {ex:.1f} {ats_top - 2.6:.1f} 0.62 \"SYMBOL\")(sld:text \"N.O\" {ex + 1.4:.1f} {ats_top - 2.6:.1f} 2.0 \"CONTROL\" 0)",
            f"  (sld:circle {inc_x:.1f} {ats_bot + 2.0:.1f} 0.62 \"SYMBOL\")(sld:line {inc_x:.1f} {ats_bot + 2.6:.1f} {nx + 0.5:.1f} {ats_top - 3.2:.1f} \"SYMBOL\")",
            f"  (sld:text \"M/E連鎖\" {inc_x:.1f} {ats_top - 6.8:.1f} 2.0 \"CONTROL\" 4)",
            f"  (sld:text \"ATS\" {inc_x - 27.2:.1f} {ats_bot + ats_h / 2.0:.1f} 2.0 \"TITLE\" 2)",
            f"  (sld:frac {inc_x - 26.2:.1f} {ats_bot + ats_h / 2.0:.1f} \"{sm['ats_poles']}\" \"{sm['main_nfb_at']}\" \"{sm['main_nfb_af']}\" \"\")",
            f"  (sld:text \"{sm['main_nfb_icu']}\" {inc_x - 25.8:.1f} {ats_bot + ats_h / 2.0 - 3.6:.1f} 2.0 \"TEXT\" 0)",
            f"  (sld:line {inc_x:.1f} {ats_bot + 1.4:.1f} {inc_x:.1f} {bus_y:.1f} \"FEEDER\")",
        ]
    else:
        lines += [
            f"  (sld:line {inc_x:.1f} 276.0 {inc_x:.1f} {bus_y:.1f} \"FEEDER\")",
            f"  (sld:rect {inc_x - 9.2:.1f} 254.5 18.4 12.5 \"SYMBOL\")(sld:text \"KS 3P {sm['ks_amp']}A\" {inc_x - 20.0:.1f} 260.5 2.0 \"TEXT\" 4)",
        ]

    pt_x = inc_x + 24.5
    x_sec = inc_x + 38.8
    apfr_cx = inc_x + 24.4
    pm_cx = x_sec
    ct_y = bus_y + 9.0
    pt_y = bus_y + 33.8

    lines += [
        f"  (sld:vbreaker {inc_x:.1f} {bus_y + 29.0:.1f} \"{sm['ats_poles']}\" \"{sm['main_nfb_at']}\" \"{sm['main_nfb_af']}\" \"{sm['main_nfb_icu']}\" nil)",
        f"  (sld:line {inc_x:.1f} {pt_y:.1f} {inc_x + 6.0:.1f} {pt_y:.1f} \"CONTROL\")",
        f"  (sld:hnfb {inc_x + 6.0:.1f} {pt_y:.1f} \"3\" \"15\" \"100\" \"15kA\")",
        f"  (sld:line {inc_x + 10.9:.1f} {pt_y:.1f} {inc_x + 27.6:.1f} {pt_y:.1f} \"CONTROL\")",
        f"  (sld:pt-e8022 {inc_x + 27.6:.1f} {pt_y:.1f})",
        f"  (sld:text \"1φPTx3 500VA\" {inc_x + 29.07:.1f} {pt_y + 3.4:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {inc_x + 30.54:.1f} {pt_y:.1f} {x_sec:.1f} {pt_y:.1f} \"CONTROL\")",
        "  ;; PT 二次側經 3-2A 接 VS/VM 並直連 APFR 與 PM",
        f"  (sld:line {x_sec:.1f} {pt_y + 11.0:.1f} {x_sec:.1f} {ct_y + 2.9:.1f} \"CONTROL\")",
        f"  (sld:rect {x_sec - 1.1:.1f} {ct_y + 5.4:.1f} 2.2 4.2 \"SYMBOL\")(sld:text \"3-2A\" {x_sec - 4.8:.1f} {ct_y + 7.5:.1f} 2.0 \"TEXT\" 4)",
        f"  (sld:line {x_sec:.1f} {ct_y + 4.1:.1f} {apfr_cx:.1f} {ct_y + 4.1:.1f} \"CONTROL\")(sld:line {apfr_cx:.1f} {ct_y + 4.1:.1f} {apfr_cx:.1f} {ct_y + 2.2:.1f} \"CONTROL\")",
        f"  (sld:line {x_sec:.1f} {ct_y + 4.1:.1f} {x_sec + 7.2:.1f} {ct_y + 4.1:.1f} \"CONTROL\")(sld:line {x_sec + 7.2:.1f} {ct_y + 4.1:.1f} {x_sec + 7.2:.1f} {ct_y + 5.3:.1f} \"CONTROL\")",
        f"  (sld:rect {x_sec + 4.4:.1f} {ct_y + 5.3:.1f} 5.6 4.4 \"CONTROL\")(sld:text \"VS\" {x_sec + 7.2:.1f} {ct_y + 7.5:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {x_sec + 10.0:.1f} {ct_y + 7.5:.1f} {x_sec + 12.4:.1f} {ct_y + 7.5:.1f} \"CONTROL\")(sld:circle {x_sec + 14.9:.1f} {ct_y + 7.5:.1f} 2.5 \"CONTROL\")(sld:text \"VM\" {x_sec + 14.9:.1f} {ct_y + 7.5:.1f} 2.0 \"CONTROL\" 4)",
        "  ;; CTx3 + AS + AM + APFR + PM (放大)",
        f"  (sld:line {inc_x + 2.3:.1f} {ct_y + 2.3:.1f} {inc_x - 2.3:.1f} {ct_y + 1.15:.1f} \"SYMBOL\")(sld:line {inc_x - 2.3:.1f} {ct_y + 1.15:.1f} {inc_x + 2.3:.1f} {ct_y:.1f} \"SYMBOL\")(sld:line {inc_x + 2.3:.1f} {ct_y:.1f} {inc_x - 2.3:.1f} {ct_y - 1.15:.1f} \"SYMBOL\")(sld:line {inc_x - 2.3:.1f} {ct_y - 1.15:.1f} {inc_x + 2.3:.1f} {ct_y - 2.3:.1f} \"SYMBOL\")",
        f"  (sld:text \"CTx3 {sm['ct_ratio']}\" {inc_x - 11.5:.1f} {ct_y:.1f} 2.0 \"TEXT\" 4)",
        f"  (sld:line {inc_x + 2.3:.1f} {ct_y:.1f} {inc_x + 7.6:.1f} {ct_y:.1f} \"CONTROL\")(sld:rect {inc_x + 7.6:.1f} {ct_y - 2.2:.1f} 6.0 4.4 \"CONTROL\")(sld:text \"AS\" {inc_x + 10.6:.1f} {ct_y:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:circle {inc_x + 16.9:.1f} {ct_y - 5.1:.1f} 2.5 \"CONTROL\")(sld:text \"AM\" {inc_x + 16.9:.1f} {ct_y - 5.1:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {inc_x + 13.6:.1f} {ct_y:.1f} {apfr_cx - 5.2:.1f} {ct_y:.1f} \"CONTROL\")(sld:rect {apfr_cx - 5.2:.1f} {ct_y - 2.2:.1f} 10.4 4.4 \"CONTROL\")(sld:text \"APFR\" {apfr_cx:.1f} {ct_y:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {apfr_cx + 5.2:.1f} {ct_y:.1f} {pm_cx - 2.9:.1f} {ct_y:.1f} \"CONTROL\")(sld:circle {pm_cx:.1f} {ct_y:.1f} 2.9 \"CONTROL\")(sld:text \"PM\" {pm_cx:.1f} {ct_y:.1f} 2.0 \"CONTROL\" 4)",
        f"  (sld:line {px_box + 6.0:.1f} {bus_y:.1f} {px_box + pw_box - 6.0:.1f} {bus_y:.1f} \"BUSBAR\")",
    ]

    aux_rows = []
    if proj.get("aux_lighting", True):
        aux_rows.append(("2", "盤內照明 10W LEDx1"))
    if proj.get("aux_temp_humid", True):
        aux_rows.append(("2", "溫濕度控制器x1"))
    if proj.get("aux_indicator", True):
        aux_rows.append(("3", "電源指示燈 (R)"))
    if proj.get("aux_fan_heater", True):
        aux_rows.append(("2", "風扇x2及150W電熱器x1"))
    if proj.get("aux_ctrl_power", True):
        aux_rows.append(("2", "控制電源"))
    for idx, (ap, ad) in enumerate(aux_rows):
        ay = ct_y + 11.4 + (len(aux_rows) - 1 - idx) * 6.0
        lines.append(f"  (sld:line {x_sec:.1f} {ay:.1f} {x_sec + 6.5:.1f} {ay:.1f} \"CONTROL\")(sld:hnfb {x_sec + 6.5:.1f} {ay:.1f} \"{ap}\" \"15\" \"100\" \"15kA\")(sld:text \"{_esc(ad)}\" {x_sec + 27.0:.1f} {ay:.1f} 2.0 \"TEXT\" 0)")

    n = max(len(circuits), 1)
    step_x = min((pw_box - 26.0) / n, 32.0 if proj.get("mode") == "building" else 21.0)
    for i, c in enumerate(circuits):
        cx = px_box + 16.0 + i * step_x
        if cx > px_box + pw_box - 10.0:
            break
        is_e = "T" if (not c["is_spare"] and c["breaker_type"] == "ELCB") else "nil"
        if c["is_spare"]:
            lines.append(f"  (sld:line {cx:.2f} {bus_y:.1f} {cx:.2f} {bus_y - 4.5:.1f} \"FEEDER\")(sld:vbreaker {cx:.2f} {bus_y - 4.5:.1f} \"備用\" \"\" \"\" \"\" nil)")
        else:
            lines.append(f"  (sld:line {cx:.2f} {bus_y:.1f} {cx:.2f} {bus_y - 4.5:.1f} \"FEEDER\")(sld:vbreaker {cx:.2f} {bus_y - 4.5:.1f} \"{c['nfb_poles']}\" \"{c['nfb_at']}\" \"{c['nfb_af']}\" \"{c.get('nfb_icu', '15kA')}\" {is_e})")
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
            if sr["is_spare"]:
                lines.append(f"  (sld:line {scx:.2f} 129.5 {scx:.2f} 126.5 \"FEEDER\")(sld:vbreaker {scx:.2f} 126.5 \"備用\" \"\" \"\" \"\" nil)")
            else:
                lines.append(f"  (sld:line {scx:.2f} 129.5 {scx:.2f} 126.5 \"FEEDER\")(sld:vbreaker {scx:.2f} 126.5 \"{sr['nfb_poles']}\" \"{sr['nfb_at']}\" \"{sr['nfb_af']}\" \"{sr.get('nfb_icu', '15kA')}\" nil)")
            if not sr["is_spare"]:
                lines.append(f"  (sld:line {scx:.2f} 121.0 {scx:.2f} 105.0 \"FEEDER\")(sld:term {scx:.2f} 107.5)(sld:circle {scx:.2f} 101.8 2.8 \"SYMBOL\")")
                lines.append(f"  (sld:text \"{_esc(sr['description'][:4])}\" {scx:.2f} 95.5 2.0 \"TEXT\" 4)")

    lines += [
        f"  (sld:rect 12.0 {y_base + 1.5:.1f} 398.0 {56.0 if same_sp else 60.0:.1f} \"FRAME\")",
        f"  (sld:text \"合計: {sm['total_demand_kva']}kVA / {sm['main_current_a']}A / 主NFB {sm['main_nfb_at']}AT / CT {sm['ct_ratio']} / SC {sm['sc_unit_kvar']}x{sm['sc_steps']}kVAR\" 211.0 {y_base + 8.0:.1f} 2.0 \"CALC\" 4)",
        "  (command \"_.ZOOM\" \"_EXTENTS\")",
        "  ;; 2. 切換至圖紙空間 (Paper Space) 建立 A3 (420x297) 1:1 鎖定視埠，對應模型空間 (0,0)-(420,297)",
        "  (setvar \"TILEMODE\" 0)",
        "  (if (> (getvar \"CVPORT\") 1) (command \"_.PSPACE\"))",
        "  (setvar \"PLIMMIN\" '(0.0 0.0))(setvar \"PLIMMAX\" '(420.0 297.0))",
        "  (setq ss (ssget \"_X\" (list (cons 0 \"VIEWPORT\") (cons 410 (getvar \"CTAB\")))))",
        "  (if ss (progn (setq vi 0) (while (< vi (sslength ss)) (setq ve (ssname ss vi)) (if (> (cdr (assoc 69 (entget ve))) 1) (entdel ve)) (setq vi (1+ vi)))))",
        "  (setvar \"CLAYER\" \"VIEWPORTS\")",
        "  (command \"_.MVIEW\" '(0.0 0.0) '(420.0 297.0))",
        "  (setq vp (entlast))",
        "  (setvar \"CLAYER\" old-clayer)",
        "  (command \"_.MSPACE\")",
        "  (command \"_.ZOOM\" \"_C\" '(210.0 148.5) 297.0)",
        "  (command \"_.PSPACE\")",
        "  (if vp (command \"_.MVIEW\" \"_LOCK\" \"_ON\" vp \"\"))",
        "  (command \"_.ZOOM\" \"_EXTENTS\")",
        "  (setvar \"OSMODE\" old-osmode)(setvar \"CMDECHO\" old-cmdecho)",
        "  (princ \"\\n[OK] A3 單線圖繪製完成（模型空間與圖紙空間均為 1:1）！\\n\")(princ))",
        "(defun C:SLDGEN () (C:DRAWSLD))",
        "(princ \"\\n已載入 SLD 自動繪圖腳本（模型/圖紙空間 1:1），請輸入 DRAWSLD 或 SLDGEN 執行。\\n\")(princ)",
        "",
    ]

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
