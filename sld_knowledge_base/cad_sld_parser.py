#!/usr/bin/env python3
"""
可重複執行之 AutoCAD (.dwg / .dxf) 與向量單線圖 (.pdf) 自動解析器 (AutoCADSLDParser)

用途：
當未來新增任何單線圖 `.dwg`、`.dxf` 或具備內嵌文字/向量層之 `.pdf` 圖檔時，
可直接呼叫本模組將圖層、圖塊幾何、視埠配置、欄位直齊式負載表、斷路器屬性圖塊 (E8211/E8216)
與現場引接里程對照表自動解析為 AI 可讀之結構化 JSON。
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def clean_cad_text(s: str) -> str:
    """正規化 AutoCAD 控制碼（如 %%O30%%O -> 30mm², %%C -> φ, %%P -> ±）。"""
    s = re.sub(r"%%[Oo]([^%]+)%%[Oo]", r"\1mm²", s)
    s = (
        s.replace("%%C", "φ")
        .replace("%%c", "φ")
        .replace("%%P", "±")
        .replace("%%p", "±")
        .replace("%%D", "°")
    )
    return s.strip()


class AutoCADSLDParser:
    """AutoCAD DWG/DXF 與向量單線圖 PDF 結構化解析器。"""

    def __init__(self, dwg2dxf_bin: Optional[str] = None) -> None:
        self.dwg2dxf_bin = (
            dwg2dxf_bin
            or shutil.which("dwg2dxf")
            or ("/tmp/libredwg_build/libredwg-0.15/programs/dwg2dxf"
                if Path("/tmp/libredwg_build/libredwg-0.15/programs/dwg2dxf").exists()
                else None)
        )

    def parse_file(self, path: str | Path) -> Dict[str, Any]:
        p = Path(path)
        ext = p.suffix.lower()
        if ext == ".dxf":
            return self.parse_dxf(p, source_name=p.name)
        if ext == ".dwg":
            return self.parse_dwg(p)
        if ext == ".pdf":
            return self.parse_pdf(p)
        raise ValueError(f"Unsupported file extension: {ext}")

    def parse_dwg(self, dwg_path: str | Path) -> Dict[str, Any]:
        p = Path(dwg_path)
        if not self.dwg2dxf_bin:
            raise RuntimeError(
                "dwg2dxf binary not found. Install LibreDWG or pass dwg2dxf_bin to AutoCADSLDParser."
            )
        with tempfile.TemporaryDirectory(prefix="sld_dwg_") as tmpdir:
            out_dxf = Path(tmpdir) / f"{p.stem}.dxf"
            subprocess.run(
                [self.dwg2dxf_bin, "-y", "-o", str(out_dxf), str(p)],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if not out_dxf.exists():
                raise RuntimeError(f"Failed to convert DWG to DXF: {p}")
            return self.parse_dxf(out_dxf, source_name=p.name)

    def parse_dxf(self, dxf_path: str | Path, source_name: Optional[str] = None) -> Dict[str, Any]:
        from ezdxf import recover

        p = Path(dxf_path)
        doc, auditor = recover.readfile(str(p))
        msp = doc.modelspace()

        # 1. Layers
        layer_counts = collections.Counter(e.dxf.layer for e in msp)
        layers = [
            {
                "name": lay.dxf.name,
                "aci_color": lay.color,
                "linetype": lay.dxf.linetype,
                "lineweight": lay.dxf.lineweight,
                "modelspace_entity_count": layer_counts.get(lay.dxf.name, 0),
            }
            for lay in doc.layers
        ]

        # 2. Named Block Definitions & Primitives
        blocks_out: Dict[str, Any] = {}
        for blk in doc.blocks:
            if blk.name.startswith("*"):
                continue
            prims: List[Dict[str, Any]] = []
            for e in blk:
                t = e.dxftype()
                rec: Dict[str, Any] = {"type": t, "layer": e.dxf.layer}
                if t == "LINE":
                    rec["start"] = [round(float(e.dxf.start.x), 4), round(float(e.dxf.start.y), 4)]
                    rec["end"] = [round(float(e.dxf.end.x), 4), round(float(e.dxf.end.y), 4)]
                elif t == "CIRCLE":
                    rec["center"] = [round(float(e.dxf.center.x), 4), round(float(e.dxf.center.y), 4)]
                    rec["radius"] = round(float(e.dxf.radius), 4)
                elif t == "ARC":
                    rec["center"] = [round(float(e.dxf.center.x), 4), round(float(e.dxf.center.y), 4)]
                    rec["radius"] = round(float(e.dxf.radius), 4)
                    rec["start_angle"] = round(float(e.dxf.start_angle), 2)
                    rec["end_angle"] = round(float(e.dxf.end_angle), 2)
                elif t == "LWPOLYLINE":
                    rec["closed"] = bool(e.closed)
                    rec["points"] = [
                        [round(float(pt[0]), 4), round(float(pt[1]), 4), round(float(pt[4]), 4)]
                        for pt in e.get_points()
                    ]
                elif t == "TEXT":
                    rec["text"] = clean_cad_text(e.dxf.text)
                    rec["insert"] = [round(float(e.dxf.insert.x), 4), round(float(e.dxf.insert.y), 4)]
                    rec["height"] = round(float(e.dxf.height), 4)
                elif t == "ATTDEF":
                    rec["tag"] = e.dxf.tag
                    rec["default_text"] = clean_cad_text(e.dxf.text)
                    rec["insert"] = [round(float(e.dxf.insert.x), 4), round(float(e.dxf.insert.y), 4)]
                    rec["height"] = round(float(e.dxf.height), 4)
                elif t == "INSERT":
                    rec["block_name"] = e.dxf.name
                    rec["insert"] = [round(float(e.dxf.insert.x), 4), round(float(e.dxf.insert.y), 4)]
                    rec["scale"] = [round(float(e.dxf.xscale), 4), round(float(e.dxf.yscale), 4)]
                    rec["rotation"] = round(float(e.dxf.rotation), 2)
                prims.append(rec)
            blocks_out[blk.name] = {"entity_count": len(prims), "primitives": prims}

        # 3. Paper Space Layouts & Viewports
        layouts_info: Dict[str, Any] = {}
        for lay in doc.layouts:
            if lay.name == "Model":
                continue
            vps = []
            for vp in lay.query("VIEWPORT"):
                if vp.dxf.id != 1:
                    scale = vp.dxf.height / vp.dxf.view_height if vp.dxf.view_height else 1.0
                    vps.append({
                        "paper_center": [round(float(vp.dxf.center.x), 3), round(float(vp.dxf.center.y), 3)],
                        "paper_size": [round(float(vp.dxf.width), 3), round(float(vp.dxf.height), 3)],
                        "model_center": [
                            round(float(vp.dxf.view_center_point.x), 3),
                            round(float(vp.dxf.view_center_point.y), 3),
                        ],
                        "model_size": [round(float(vp.dxf.width / scale), 3), round(float(vp.dxf.view_height), 3)],
                        "scale_factor": round(float(scale), 6),
                    })
            txts = [clean_cad_text(e.dxf.text) for e in lay.query("TEXT") if e.dxf.text.strip()]
            mtxts = [e.plain_text().strip() for e in lay.query("MTEXT") if e.plain_text().strip()]
            layouts_info[lay.name] = {
                "layout_name": lay.name,
                "viewports": vps,
                "texts": txts,
                "revision_notes": mtxts,
            }

        # 4. Detect SLD Panels in Model Space or Paper Space via 'CIRCUIT NO.' anchors
        target_space = msp if len(msp) > 0 else doc.layouts.get("Layout1")
        sld_panels = self._extract_aligned_sld_tables(target_space, layouts_info)

        return {
            "source_file": source_name or p.name,
            "dxf_version": doc.dxfversion,
            "audit_error_count": len(auditor.errors),
            "modelspace_entity_count": len(msp),
            "layer_count": len(layers),
            "layers": layers,
            "named_block_count": len(blocks_out),
            "cad_blocks": blocks_out,
            "paper_space_layouts": layouts_info,
            "detected_sld_panels": sld_panels,
        }

    def _extract_aligned_sld_tables(
        self,
        space: Any,
        layouts_info: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        all_texts: List[Tuple[float, float, float, str, str]] = [
            (
                float(e.dxf.insert.x),
                float(e.dxf.insert.y),
                round(float(e.dxf.rotation), 1),
                e.dxf.text,
                clean_cad_text(e.dxf.text),
            )
            for e in space.query("TEXT")
            if e.dxf.text.strip()
        ]
        all_inserts = [
            (
                float(e.dxf.insert.x),
                float(e.dxf.insert.y),
                e.dxf.name,
                {a.dxf.tag: clean_cad_text(a.dxf.text) for a in e.attribs},
            )
            for e in space.query("INSERT")
        ]

        # Main panel load tables contain 'CIRCUIT NO.' and multiple circuit columns to the right
        anchors = sorted(
            [t for t in all_texts if t[4].upper() == "CIRCUIT NO."],
            key=lambda r: (-round(r[1], 0), r[0]),
        )
        panels: List[Dict[str, Any]] = []
        for tx_lbl, ty_ckt, _, _, _ in anchors:
            col_hdrs = sorted(
                [t for t in all_texts if tx_lbl + 2.0 < t[0] < tx_lbl + 68.0 and abs(t[1] - ty_ckt) < 0.3],
                key=lambda t: t[0],
            )
            # Filter out tiny 1-column WH meter mini-tables
            if len(col_hdrs) < 3 or col_hdrs[0][4].strip('"').upper().startswith("WH"):
                continue

            x0, x1 = tx_lbl - 18.0, col_hdrs[-1][0] + 6.0
            y0, y1 = ty_ckt - 14.0, ty_ckt + 35.0
            ctexts = [t for t in all_texts if x0 <= t[0] <= x1 and y0 <= t[1] <= y1]
            cinserts = [ins for ins in all_inserts if x0 <= ins[0] <= x1 and y0 <= ins[1] <= y1]

            row_headers = {
                t[4]: t[1]
                for t in ctexts
                if abs(t[0] - tx_lbl) < 3.5 and (ty_ckt - 7.0) <= t[1] <= (ty_ckt + 0.4)
            }
            circuits = []
            for ci, ch in enumerate(col_hdrs):
                cx = ch[0]
                lb = (col_hdrs[ci - 1][0] + cx) / 2.0 if ci > 0 else cx - 1.5
                rb = (cx + col_hdrs[ci + 1][0]) / 2.0 if ci + 1 < len(col_hdrs) else cx + 2.0

                def _val(y_row: Optional[float]) -> str:
                    if y_row is None:
                        return ""
                    return " ".join(
                        t[4] for t in ctexts if lb <= t[0] < rb and abs(t[1] - y_row) <= 0.28
                    ).strip()

                y_cap = row_headers.get("CAPACITY(KVA)", ty_ckt - 1.43)
                desc = "".join(
                    t[4]
                    for t in sorted(
                        [t for t in ctexts if lb <= t[0] < rb and (y_cap + 0.22) < t[1] < (ty_ckt - 0.22)],
                        key=lambda r: -r[1],
                    )
                ).strip()

                cb_sym = None
                cb_rat = None
                for ix, iy, bname, atts in cinserts:
                    if (lb - 0.4) <= ix <= (rb + 0.4) and (ty_ckt + 6.0) <= iy <= (ty_ckt + 22.0):
                        if bname in ("E8015", "E8016"):
                            cb_sym = "ELCB" if bname == "E8016" else "NFB"
                        elif bname == "E8211" and atts:
                            vals = list(atts.values())
                            cb_rat = {"poles": vals[0], "AT": vals[1], "AF": vals[2]} if len(vals) >= 3 else atts

                circuits.append({
                    "circuit_no": ch[4].strip('"'),
                    "description": desc,
                    "capacity_kva": _val(row_headers.get("CAPACITY(KVA)")),
                    "current_a": _val(row_headers.get("CURRENT(A)")),
                    "voltage_v": _val(row_headers.get("VOLTAGE(V)")),
                    "phase": _val(row_headers.get("PHASE")),
                    "breaker_symbol": cb_sym,
                    "breaker_rating": cb_rat,
                })

            matched_layout = None
            for lname, linfo in layouts_info.items():
                for vp in linfo["viewports"]:
                    vx, vy = vp["model_center"]
                    if x0 <= vx <= x1 and y0 <= vy <= y1:
                        matched_layout = lname

            panels.append({
                "table_anchor": [round(tx_lbl, 2), round(ty_ckt, 2)],
                "matched_paper_layout": matched_layout,
                "circuit_column_count": len(circuits),
                "circuits": circuits,
            })
        return panels

    def parse_pdf(self, pdf_path: str | Path) -> Dict[str, Any]:
        import pymupdf

        p = Path(pdf_path)
        doc = pymupdf.open(str(p))
        pages = []
        for idx, page in enumerate(doc):
            blocks = sorted(page.get_text("blocks"), key=lambda b: (round(b[1], 1), round(b[0], 1)))
            text_blocks = [
                {
                    "bbox": [round(b[0], 1), round(b[1], 1), round(b[2], 1), round(b[3], 1)],
                    "text": b[4].strip(),
                }
                for b in blocks
                if b[6] == 0 and b[4].strip()
            ]
            draw_cnt = len(page.get_drawings())
            img_cnt = len(page.get_images())
            mode = (
                "vector_with_text"
                if (len(text_blocks) > 25 and draw_cnt > 100)
                else ("vector_shx_strokes" if draw_cnt > 100 else "raster_scan")
            )
            pages.append({
                "page_no": idx + 1,
                "size_pt": [round(page.rect.width, 1), round(page.rect.height, 1)],
                "encoding_mode": mode,
                "vector_path_count": draw_cnt,
                "raster_image_count": img_cnt,
                "text_block_count": len(text_blocks),
                "text_blocks": text_blocks,
            })
        return {
            "source_file": p.name,
            "page_count": len(doc),
            "pages": pages,
        }


def _main() -> None:
    ap = argparse.ArgumentParser(description="Parse AutoCAD DWG/DXF or SLD PDF into AI-readable JSON")
    ap.add_argument("input_file", help="Path to .dwg, .dxf, or .pdf single-line diagram")
    ap.add_argument("-o", "--output", help="Output JSON path (prints summary if omitted)")
    args = ap.parse_args()

    parser = AutoCADSLDParser()
    data = parser.parse_file(args.input_file)
    if args.output:
        Path(args.output).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved parsed SLD structure to {args.output}")
    else:
        summary = {k: v for k, v in data.items() if not isinstance(v, (list, dict))}
        print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _main()
