"""AutoCAD LT 2025 pure standard AutoLISP (.lsp) generator with J-003-008.dwg symbols.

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
    sm = data["summary"]
    tb = proj.get("title_block", "v1_approved")
    mode = proj.get("mode", "lcp")

    lines: List[str] = [
        ";;; =============================================================",
        f";;; AutoCAD LT 2025 A3 單線圖自動繪製腳本 ({proj['panel_name']})",
        ";;; 圖例依據: J-003-008_電力系統單線圖.dwg + 第 16401 章低壓配電盤規範",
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
        ";; 母圖 E8015 / E8016 垂直斷路器 (NFB / ELCB)",
        "(defun sld:vbreaker (cx ytop lbl is-elcb)",
        "  (sld:circle cx (- ytop 0.4) 0.4 \"SYMBOL\")",
        "  (sld:circle cx (- ytop 3.6) 0.4 \"SYMBOL\")",
        "  (sld:arc (- cx 0.4) (- ytop 2.0) 1.75 297.0 63.0 \"SYMBOL\")",
        "  (if is-elcb",
        "    (progn",
        "      (sld:line (+ cx 0.8) (- ytop 4.6) (- cx 1.3) (- ytop 4.6) \"CONTROL\")",
        "      (sld:line (- cx 1.3) (- ytop 4.6) (+ cx 0.8) (- ytop 5.2) \"CONTROL\")",
        "      (sld:line (+ cx 0.8) (- ytop 5.2) (- cx 1.3) (- ytop 5.8) \"CONTROL\")",
        "      (sld:line (- cx 1.3) (- ytop 5.8) (+ cx 2.1) (- ytop 5.8) \"CONTROL\")",
        "      (sld:line (+ cx 2.1) (- ytop 5.8) (+ cx 2.1) (- ytop 2.0) \"CONTROL\")",
        "      (sld:line (+ cx 2.1) (- ytop 2.0) (+ cx 1.3) (- ytop 2.0) \"CONTROL\")",
        "      (sld:line cx (- ytop 4.0) cx (- ytop 6.4) \"SYMBOL\")))",
        "  (sld:text lbl (+ cx 2.5) (- ytop 2.0) 2.0 \"TEXT\" 0))",
        "",
        ";; 母圖 E8015 水平斷路器 ○⌒○",
        "(defun sld:hnfb (xl cy lbl)",
        "  (sld:circle (+ xl 0.35) cy 0.35 \"SYMBOL\")",
        "  (sld:circle (+ xl 3.05) cy 0.35 \"SYMBOL\")",
        "  (sld:arc (+ xl 1.70) (- cy 0.35) 1.45 27.0 153.0 \"SYMBOL\")",
        "  (sld:text lbl (+ xl 1.7) (+ cy 2.0) 2.0 \"TEXT\" 4))",
        "",
        "(defun C:DRAWSLD ( / old-cmdecho old-osmode)",
        "  (setq old-cmdecho (getvar \"CMDECHO\") old-osmode (getvar \"OSMODE\"))",
        "  (setvar \"CMDECHO\" 0)(setvar \"OSMODE\" 0)",
        "  (if (/= (getvar \"TILEMODE\") 0) (setvar \"TILEMODE\" 0))",
        "  (sld:make-style \"MSJH\" \"msjh.ttc\")",
        "  (sld:make-layer \"FRAME\" 7)(sld:make-layer \"BUSBAR\" 1)(sld:make-layer \"FEEDER\" 7)",
        "  (sld:make-layer \"SYMBOL\" 3)(sld:make-layer \"CONTROL\" 5)(sld:make-layer \"CALC\" 4)",
        "  (sld:make-layer \"TEXT\" 7)(sld:make-layer \"TITLE\" 7)",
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
    lines += [
        f"  (sld:text \"{_esc(proj['panel_name'])} 單線系統圖 ({_esc(proj['system_phase'])} {proj['system_voltage']}V)\" 212.0 282.0 4.0 \"TITLE\" 4)",
        "  (sld:rect 104.0 98.0 306.0 176.0 \"FRAME\")",
        "  ;; 主幹進線 + 一次側 NFB + 1φPTx3 鋸齒繞組 + 5路水平 NFB + CTx3/AS/AM/APFR/PM",
        "  (sld:line 222.0 280.0 222.0 216.0 \"FEEDER\")",
        f"  (sld:vbreaker 222.0 242.0 \"3 {sm['main_nfb_at']}/{sm['main_nfb_af']} {sm['main_nfb_icu']}\" nil)",
        "  (sld:hnfb 228.0 246.0 \"3 15/100 15kA\")",
        "  ;; 1φ PTx3 鋸齒繞組",
        "  (sld:line 236.0 246.0 237.5 244.5 \"SYMBOL\")(sld:line 237.5 244.5 239.0 246.0 \"SYMBOL\")",
        "  (sld:line 239.0 246.0 240.5 244.5 \"SYMBOL\")(sld:line 240.5 244.5 242.0 246.0 \"SYMBOL\")",
        "  (sld:text \"1φPTx3 220-110V 500VA\" 239.0 249.0 2.0 \"CONTROL\" 4)",
        "  (sld:line 242.0 246.0 248.0 246.0 \"CONTROL\")(sld:line 248.0 262.0 248.0 230.0 \"CONTROL\")",
        "  ;; CTx3 鋸齒繞組 + AS + AM + APFR + PM",
        "  (sld:line 223.5 227.0 220.5 226.0 \"SYMBOL\")(sld:line 220.5 226.0 223.5 225.0 \"SYMBOL\")(sld:line 223.5 225.0 220.5 224.0 \"SYMBOL\")",
        f"  (sld:text \"CTx3 {sm['ct_ratio']} 15VA\" 212.0 225.5 2.0 \"TEXT\" 4)",
        "  (sld:line 223.5 225.5 230.0 225.5 \"CONTROL\")(sld:rect 230.0 223.7 4.6 3.6 \"CONTROL\")(sld:text \"AS\" 232.3 225.5 2.0 \"CONTROL\" 4)",
        "  (sld:circle 238.0 221.0 2.0 \"CONTROL\")(sld:text \"AM\" 238.0 221.0 2.0 \"CONTROL\" 4)",
        "  (sld:rect 243.0 223.7 8.2 3.6 \"CONTROL\")(sld:text \"APFR\" 247.1 225.5 2.0 \"CONTROL\" 4)",
        "  (sld:circle 261.0 225.5 2.2 \"CONTROL\")(sld:text \"PM\" 261.0 225.5 2.0 \"CONTROL\" 4)",
        "  ;; 主匯流排",
        "  (sld:line 112.0 216.0 402.0 216.0 \"BUSBAR\")",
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
        aux_rows.append(("2 15/100", "控制電源 (VS/VM)"))
    for idx, (al, ad) in enumerate(aux_rows):
        ay = 262.0 - idx * 6.0
        lines.append(f"  (sld:line 248.0 {ay:.1f} 253.0 {ay:.1f} \"CONTROL\")(sld:hnfb 253.0 {ay:.1f} \"{al}\")(sld:text \"{_esc(ad)}\" 264.0 {ay:.1f} 2.0 \"TEXT\" 0)")

    n = max(len(circuits), 1)
    step_x = min(280.0 / n, 21.0)
    for i, c in enumerate(circuits):
        cx = 118.0 + i * step_x
        if cx > 400.0:
            break
        is_e = "T" if (not c["is_spare"] and c["breaker_type"] == "ELCB") else "nil"
        bl = "備用" if c["is_spare"] else f"{c['nfb_poles']} {c['nfb_at']}/{c['nfb_af']}"
        lines.append(f"  (sld:line {cx:.2f} 216.0 {cx:.2f} 211.0 \"FEEDER\")(sld:vbreaker {cx:.2f} 211.0 \"{_esc(bl)}\" {is_e})")
        if not c["is_spare"]:
            lines.append(f"  (sld:line {cx:.2f} 204.0 {cx:.2f} 122.0 \"FEEDER\")(sld:circle {cx:.2f} 118.0 3.6 \"SYMBOL\")")
            lines.append(f"  (sld:text \"{_esc(c['description'][:4])}\" {cx:.2f} 109.0 2.0 \"TEXT\" 4)")

    lines += [
        f"  (sld:rect 12.0 {y_base + 1.5:.1f} 398.0 60.0 \"FRAME\")",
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
