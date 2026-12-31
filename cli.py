"""CLI runner to generate DXF, AutoLISP (.lsp), and Excel (.xlsx) calculation books."""

from __future__ import annotations

import json
from pathlib import Path

from calc_engine import calculate_project, sample_building_project, sample_lcp_project
from dxf_generator import generate_dxf
from excel_generator import generate_excel
from lisp_generator import generate_lisp


def export_all(project, out_dir: Path, prefix: str):
    data = calculate_project(project)
    out_dir.mkdir(parents=True, exist_ok=True)
    dxf_p = generate_dxf(data, out_dir / f"{prefix}.dxf")
    lsp_p = generate_lisp(data, out_dir / f"{prefix}.lsp")
    xls_p = generate_excel(data, out_dir / f"{prefix}_計算書.xlsx")
    json_p = out_dir / f"{prefix}_data.json"
    json_p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return dxf_p, lsp_p, xls_p, data


def main():
    out_root = Path("/home/antigravity/sld_cad_tool/output")
    for proj, prefix in [
        (sample_lcp_project(), "LCP301_外站單線圖_A3"),
        (sample_building_project(), "南臺中淨水場_1P_建築單線圖_A3"),
    ]:
        dxf_p, lsp_p, xls_p, data = export_all(proj, out_root, prefix)
        sm = data["summary"]
        print(f"=== {prefix} ===")
        print(f"  DXF : {dxf_p}")
        print(f"  LSP : {lsp_p}")
        print(f"  XLSX: {xls_p}")
        print(
            f"  kVA={sm['total_demand_kva']}  I={sm['main_current_a']}A  "
            f"NFB={sm['main_nfb_at']}AT/{sm['main_nfb_af']}AF  "
            f"Imb={sm['imbalance_pct']}%  SC={sm['sc_unit_kvar']}x{sm['sc_steps']}kVAR  "
            f"MainVD={sm['main_vd_pct']}%  DG={sm['dg_kw']}kW"
        )


if __name__ == "__main__":
    main()
