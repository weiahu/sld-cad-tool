"""AutoCAD LT 2025 pure standard AutoLISP (.lsp) generator.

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
        ";;; 模式: " + ("外站獨立設置配電盤 (第一版核定版)" if mode == "lcp" else "建築單線圖 (南臺中淨水廠)"),
        ";;; 文字規範: 圖紙空間 / 微軟正黑體 (msjh.ttc) / 內文 2.0mm / 標題 4.0mm",
        ";;; 使用方式: 在 AutoCAD LT 2025 執行 APPLOAD 載入後，輸入 DRAWSLD",
        ";;; =============================================================",
        "",
        "(defun sld:make-layer (name col)",
        "  (if (not (tblsearch \"LAYER\" name))",
        "    (entmake (list (cons 0 \"LAYER\")",
        "                   (cons 100 \"AcDbSymbolTableRecord\")",
        "                   (cons 100 \"AcDbLayerTableRecord\")",
        "                   (cons 2 name)",
        "                   (cons 70 0)",
        "                   (cons 62 col)))",
        "  )",
        ")",
        "",
        "(defun sld:make-style (sname fname)",
        "  (if (not (tblsearch \"STYLE\" sname))",
        "    (entmake (list (cons 0 \"STYLE\")",
        "                   (cons 100 \"AcDbSymbolTableRecord\")",
        "                   (cons 100 \"AcDbTextStyleTableRecord\")",
        "                   (cons 2 sname)",
        "                   (cons 70 0)",
        "                   (cons 40 0.0)",
        "                   (cons 41 1.0)",
        "                   (cons 3 fname)))",
        "  )",
        ")",
        "",
        "(defun sld:line (x1 y1 x2 y2 lay)",
        "  (entmake (list (cons 0 \"LINE\")",
        "                 (cons 8 lay)",
        "                 (cons 10 (list x1 y1 0.0))",
        "                 (cons 11 (list x2 y2 0.0))))",
        ")",
        "",
        "(defun sld:rect (x y w h lay)",
        "  (sld:line x y (+ x w) y lay)",
        "  (sld:line (+ x w) y (+ x w) (+ y h) lay)",
        "  (sld:line (+ x w) (+ y h) x (+ y h) lay)",
        "  (sld:line x (+ y h) x y lay)",
        ")",
        "",
        "(defun sld:circle (cx cy r lay)",
        "  (entmake (list (cons 0 \"CIRCLE\")",
        "                 (cons 8 lay)",
        "                 (cons 10 (list cx cy 0.0))",
        "                 (cons 40 r)))",
        ")",
        "",
        "(defun sld:text (s x y h lay align)",
        "  ;; align: 0=Left, 1=Center, 4=Middle",
        "  (entmake (list (cons 0 \"TEXT\")",
        "                 (cons 8 lay)",
        "                 (cons 7 \"MSJH\")",
        "                 (cons 40 h)",
        "                 (cons 1 s)",
        "                 (cons 10 (list x y 0.0))",
        "                 (cons 11 (list x y 0.0))",
        "                 (cons 72 align)",
        "                 (cons 73 (if (= align 4) 2 0))))",
        ")",
        "",
        "(defun C:DRAWSLD ( / old-cmdecho old-osmode)",
        "  (setq old-cmdecho (getvar \"CMDECHO\"))",
        "  (setq old-osmode  (getvar \"OSMODE\"))",
        "  (setvar \"CMDECHO\" 0)",
        "  (setvar \"OSMODE\" 0)",
        "  (if (/= (getvar \"TILEMODE\") 0)",
        "    (setvar \"TILEMODE\" 0)",
        "  )",
        "  (sld:make-style \"MSJH\" \"msjh.ttc\")",
        "  (sld:make-layer \"FRAME\" 7)",
        "  (sld:make-layer \"FRAME_THIN\" 8)",
        "  (sld:make-layer \"BUSBAR\" 1)",
        "  (sld:make-layer \"FEEDER\" 7)",
        "  (sld:make-layer \"SYMBOL\" 3)",
        "  (sld:make-layer \"CONTROL\" 5)",
        "  (sld:make-layer \"TABLE\" 7)",
        "  (sld:make-layer \"CALC\" 4)",
        "  (sld:make-layer \"TEXT\" 7)",
        "  (sld:make-layer \"TITLE\" 7)",
        "",
    ]

    # Title block
    if tb != "none":
        th = 26.0 if tb == "v1_approved" else 24.0
        lines += [
            "  ;; --- A3 圖框 (420 x 297 mm) ---",
            "  (sld:rect 0.0 0.0 420.0 297.0 \"FRAME_THIN\")",
            "  (sld:rect 12.0 8.0 400.0 281.0 \"FRAME\")",
            f"  (sld:rect 12.0 8.0 400.0 {th:.1f} \"FRAME\")",
            f"  (sld:text \"{_esc(proj.get('org_name',''))}\" 53.0 {8.0 + th * 0.72:.1f} 4.0 \"TITLE\" 4)",
            f"  (sld:text \"{_esc(proj.get('project_name',''))}\" 53.0 {8.0 + th * 0.25:.1f} 2.0 \"TEXT\" 4)",
            f"  (sld:text \"{_esc(proj.get('drawing_title',''))}\" 308.0 {8.0 + th * 0.65:.1f} 4.0 \"TITLE\" 4)",
            f"  (sld:text \"圖號: {_esc(proj.get('drawing_no',''))}\" 308.0 {8.0 + th * 0.18:.1f} 2.0 \"TEXT\" 4)",
            f"  (sld:text \"設計:{_esc(proj.get('designer',''))}  校核:{_esc(proj.get('reviewer',''))}  核准:{_esc(proj.get('approver',''))}\" 175.0 {8.0 + th * 0.5:.1f} 2.0 \"TEXT\" 4)",
            f"  (sld:text \"日期:{_esc(proj.get('rev_date',''))}  比例:NTS\" 175.0 {8.0 + th * 0.18:.1f} 2.0 \"TEXT\" 4)",
        ]

    y_base = 8.0 + (26.0 if tb == "v1_approved" else (24.0 if tb == "nantai_arch" else 0.0))
    lines += [
        f"  (sld:text \"{_esc(proj['panel_name'])} 單線系統圖 ({_esc(proj['system_phase'])} {proj['system_voltage']}V)\" 212.0 280.0 4.0 \"TITLE\" 4)",
        "  ;; --- 主配電盤與匯流排 ---",
        "  (sld:rect 112.0 102.0 294.0 166.0 \"FRAME\")",
        "  (sld:line 120.0 228.0 398.0 228.0 \"BUSBAR\")",
        f"  (sld:text \"CU BUS {_esc(sm['busbar_spec'])}  總負載 {sm['total_demand_kva']}kVA ({sm['main_current_a']}A)  主NFB {sm['main_nfb_at']}AT\" 259.0 232.0 2.0 \"TEXT\" 4)",
    ]

    # Branches
    n = max(len(circuits), 1)
    step_x = min(272.0 / n, 24.0)
    for i, c in enumerate(circuits):
        cx = 126.0 + i * step_x
        if cx > 395.0:
            break
        lines.append(f"  (sld:line {cx:.2f} 228.0 {cx:.2f} 134.0 \"FEEDER\")")
        lines.append(f"  (sld:text \"{_esc(c['circuit_no'])}\" {cx:.2f} 225.0 2.0 \"TEXT\" 4)")
        lines.append(f"  (sld:circle {cx:.2f} 126.0 4.0 \"SYMBOL\")")
        lbl = "備用" if c["is_spare"] else f"{c['kva']:.1f}"
        lines.append(f"  (sld:text \"{_esc(lbl)}\" {cx:.2f} 126.0 2.0 \"CALC\" 4)")
        lines.append(f"  (sld:text \"{_esc(c['description'][:4])}\" {cx:.2f} 116.0 2.0 \"TEXT\" 4)")

    # SC & Calculation notes
    lines += [
        "  ;; --- 容量與功因改善計算 ---",
        "  (sld:rect 304.0 130.0 98.0 28.0 \"CALC\")",
        f"  (sld:text \"SC 計算 ({proj['pf_current']:.2f} -> {proj['pf_target']:.2f}): Q={sm['sc_req_sys_kvar']}kVAR(@{proj['system_voltage']}V)\" 306.0 152.0 2.0 \"CALC\" 0)",
        f"  (sld:text \"換算@{proj['sc_rated_voltage']}V={sm['sc_req_rated_kvar']}kVAR  選用:{sm['sc_unit_kvar']}x{sm['sc_steps']}\" 306.0 146.0 2.0 \"TEXT\" 0)",
        f"  (sld:text \"TR:{sm['tr_kva']}kVA  UPS:{sm['ups_kva']}kVA  D/G:{sm['dg_kw']}kW\" 306.0 140.0 2.0 \"TEXT\" 0)",
        f"  (sld:text \"幹線壓降:{sm['main_vd_pct']:.2f}%  不平衡率:{sm['imbalance_pct']}%\" 306.0 134.0 2.0 \"CALC\" 0)",
        f"  (sld:rect 12.0 {y_base + 2.0:.1f} 398.0 60.0 \"TABLE\")",
        f"  (sld:text \"負載明細表合計: {sm['total_demand_kva']}kVA / {sm['main_current_a']}A / A:{sm['phase_a_kva']} B:{sm['phase_b_kva']} C:{sm['phase_c_kva']}\" 211.0 {y_base + 8.0:.1f} 2.0 \"CALC\" 4)",
        "  (command \"_.ZOOM\" \"_EXTENTS\")",
        "  (setvar \"OSMODE\" old-osmode)",
        "  (setvar \"CMDECHO\" old-cmdecho)",
        "  (princ \"\\n[OK] A3 單線圖繪製完成！\\n\")",
        "  (princ)",
        ")",
        "(princ \"\\n已載入 SLD 自動繪圖腳本，請輸入 DRAWSLD 執行。\\n\")",
        "(princ)",
        "",
    ]

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
