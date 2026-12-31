"""Excel (.xlsx) electrical capacity calculation book generator with live formulas and Sub-Panel worksheets."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

FONT_NAME = "Microsoft JhengHei"
HDR_FILL = PatternFill("solid", fgColor="1E3A5F")
SUB_FILL = PatternFill("solid", fgColor="EBF2F7")
SP_FILL = PatternFill("solid", fgColor="E0F2FE")
OK_FILL = PatternFill("solid", fgColor="E6F4EA")
WARN_FILL = PatternFill("solid", fgColor="FCE8E6")
THIN = Side(border_style="thin", color="94A3B8")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _style_header(ws, row_idx: int, headers: List[str]):
    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=h)
        cell.font = Font(name=FONT_NAME, size=10, bold=True, color="FFFFFF")
        cell.fill = HDR_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER


def _write_circuit_sheet(ws, title_line: str, subtitle_line: str, panel_label: str, circuits: List[Dict], footer_vals: Dict):
    ws.merge_cells("A1:Q1")
    t = ws["A1"]
    t.value = title_line
    t.font = Font(name=FONT_NAME, size=13, bold=True, color="0F172A")
    t.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:Q2")
    ws["A2"].value = subtitle_line
    ws["A2"].font = Font(name=FONT_NAME, size=10, color="334155")
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")

    headers = [
        "迴路", "負載名稱", "額定值", "單位", "數量",
        "容量(kVA)", "需量(kVA)", "電流(A)", "A相(kVA)", "B相(kVA)", "C相(kVA)",
        "電壓/相線", "斷路器", "控制說明 / 下游分盤", "導線/配管規格", "距離(m)", "壓降(%)"
    ]
    _style_header(ws, 4, headers)
    ws.row_dimensions[4].height = 26

    start_r = 5
    for idx, c in enumerate(circuits):
        r = start_r + idx
        sp_tag = f" [連動分盤:{c['sub_panel_id']}]" if c.get("sub_panel_id") else ""
        vals = [
            c["circuit_no"],
            f"{c['description']}{sp_tag}",
            0 if c["is_spare"] else c["power_value"],
            c["power_unit"],
            c["qty"],
            0 if c["is_spare"] else c["kva"],
            0 if c["is_spare"] else c["demand_kva"],
            0 if c["is_spare"] else c["current_a"],
            0 if c["is_spare"] else c["load_a"],
            0 if c["is_spare"] else c["load_b"],
            0 if c["is_spare"] else c["load_c"],
            f"{c['voltage']}V {c['phase']}",
            "備用" if c["is_spare"] else f"{c['breaker_type']} {c['nfb_poles']}P {c['nfb_at']}AT/{c['nfb_af']}AF",
            "備用" if c["is_spare"] else (c.get("ctrl_modes") or "無"),
            c["cable_label"],
            c["distance_m"],
            0 if c["is_spare"] else c["vd_pct"],
        ]
        for ci, v in enumerate(vals, start=1):
            cell = ws.cell(row=r, column=ci, value=v)
            cell.font = Font(name=FONT_NAME, size=10, bold=bool(c.get("sub_panel_id")) and ci in (2, 6, 7))
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center" if ci not in (2, 14, 15) else "left", vertical="center")
            if c.get("sub_panel_id") and ci in (1, 2, 6, 7):
                cell.fill = SP_FILL
            if ci in (6, 7, 8, 9, 10, 11, 17):
                cell.number_format = "0.00"
            if ci == 17 and not c["is_spare"]:
                cell.fill = OK_FILL if c["vd_ok"] else WARN_FILL

    end_r = max(start_r + len(circuits) - 1, start_r)
    tot_r = end_r + 1
    ws.cell(row=tot_r, column=1, value="合計").font = Font(name=FONT_NAME, size=10, bold=True)
    ws.cell(row=tot_r, column=2, value=f"{panel_label} 總計").font = Font(name=FONT_NAME, size=10, bold=True)
    for col_idx in (6, 7, 9, 10, 11):
        col_l = get_column_letter(col_idx)
        cell = ws.cell(row=tot_r, column=col_idx, value=f"=SUM({col_l}{start_r}:{col_l}{end_r})")
        cell.number_format = "0.00"
        cell.font = Font(name=FONT_NAME, size=10, bold=True)
    ws.cell(row=tot_r, column=8, value=footer_vals["current_a"]).number_format = "0.00"
    ws.cell(row=tot_r, column=12, value=footer_vals["sys_spec"])
    ws.cell(row=tot_r, column=13, value=footer_vals["breaker_spec"])
    ws.cell(row=tot_r, column=14, value=footer_vals["ctrl_spec"])
    ws.cell(row=tot_r, column=15, value=footer_vals["cable_spec"])
    ws.cell(row=tot_r, column=17, value=footer_vals["vd_pct"]).number_format = "0.00"
    for ci in range(1, 18):
        cell = ws.cell(row=tot_r, column=ci)
        cell.fill = SUB_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center" if ci not in (2, 14, 15) else "left", vertical="center")

    widths = [7, 24, 8, 7, 6, 10, 10, 10, 10, 10, 10, 14, 21, 28, 28, 9, 9]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def generate_excel(data: Dict, output_path: str | Path) -> Path:
    proj = data["project"]
    circuits: List[Dict] = data["circuits"]
    sub_panels: List[Dict] = data.get("sub_panels", [])
    sm = data["summary"]

    wb = Workbook()

    # Sheet 1: 主配電盤負載計算總表
    ws = wb.active
    ws.title = "負載計算總表"
    _write_circuit_sheet(
        ws,
        f"{proj['org_name']} — {proj['project_name']} | {proj['panel_name']} 電氣容量計算書",
        (
            f"系統：{proj['system_phase']} {proj['system_voltage']}V   "
            f"PF：{proj['pf_current']:.2f} → {proj['pf_target']:.2f}   "
            f"D.F.：{proj['df_total']:.2f}   "
            f"需用分電盤數：{len(sub_panels)} 盤   "
            f"圖號：{proj['drawing_no']}   日期：{proj['rev_date']}"
        ),
        proj["panel_name"],
        circuits,
        {
            "current_a": sm["main_current_a"],
            "sys_spec": f"{proj['system_voltage']}V {proj['system_phase']}",
            "breaker_spec": f"NFB {sm['ats_poles']}P {sm['main_nfb_at']}AT/{sm['main_nfb_af']}AF",
            "ctrl_spec": f"CT×3 {sm['ct_ratio']} + PT/VS/VM→APFR/PM",
            "cable_spec": sm["main_cable_label"],
            "vd_pct": sm["main_vd_pct"],
        },
    )

    # Dedicated Sheets for every Sub-Distribution Panel (需用分電盤)
    for sp_entry in sub_panels:
        sp = sp_entry["sub_panel"]
        sp_rows = sp_entry["circuits"]
        sp_sm = sp_entry["summary"]
        safe_title = f"分電盤_{sp['panel_id']}"[:31]
        ws_sp = wb.create_sheet(safe_title)
        tr_info = f" | 內含降壓TR {sp_sm['tr_kva']}kVA ({sp['tr_secondary_spec']})" if sp.get("has_stepdown_tr") else ""
        _write_circuit_sheet(
            ws_sp,
            f"需用分電盤 {sp['panel_id']} — {sp['panel_title']} ({sp['location']}) 電氣容量計算表",
            (
                f"上游引接：{proj['panel_name']} 第 {sp['upstream_circuit_no']} 迴路   "
                f"分盤系統：{sp['system_phase']} {sp['system_voltage']}V{tr_info}   "
                f"幹線距離：{sp['feeder_distance_m']}m   壓降：{sp_sm['feeder_vd_pct']:.2f}%"
            ),
            sp["panel_id"],
            sp_rows,
            {
                "current_a": sp_sm["main_current_a"],
                "sys_spec": f"{sp['system_voltage']}V {sp['system_phase']}",
                "breaker_spec": f"NFB 3P {sp_sm['main_nfb_at']}AT/{sp_sm['main_nfb_af']}AF",
                "ctrl_spec": f"CU BUS {sp_sm['busbar_spec']} (不平衡率 {sp_sm['imbalance_pct']}%)",
                "cable_spec": sp_sm["feeder_cable_label"],
                "vd_pct": sp_sm["feeder_vd_pct"],
            },
        )

    # Sheet: 容量檢核與壓降
    ws2 = wb.create_sheet("容量檢核與壓降")
    _style_header(ws2, 1, ["檢核項目", "計算數值", "設計選用 / 規範標準", "檢核結果"])
    checks = [
        ("總設備容量 (kVA)", f"{sm['total_connected_kva']:.2f}", f"含下游需用分電盤 ({len(sub_panels)} 盤) 自動彙整", "INFO"),
        ("總需量容量 (kVA)", f"{sm['total_demand_kva']:.2f}", f"D.F. = {proj['df_total']:.2f}", "INFO"),
        ("主幹額定電流 (A)", f"{sm['main_current_a']:.2f}", f"CU BUS {sm['busbar_spec']}", "OK"),
        ("主斷路器 NFB", f"{sm['main_nfb_at']} AT", f"{sm['main_nfb_af']} AF / {sm['main_nfb_icu']}", "OK"),
        ("常用市電幹線電纜/管徑", sm["main_cable_label"], f"距離 {proj['feeder_distance_m']} m｜容許安培 {sm.get('main_ampacity_a', '-')}A ({sm.get('main_regulation_table', '第25條')})｜占積率 {sm.get('main_conduit_fill_pct', '-')}%", "OK"),
        ("法規選線/選管依據", sm.get("code_basis_note", "《用戶用電設備裝置規則》(115.11.04)"), "太平洋電纜外徑/電阻 + 南亞 CNS 1302 PVC管 + 表九三～二接地線", "OK"),
        ("ATS 備用發電機幹線 (FR)", sm["emg_cable_label"] if proj.get("has_ats") else "無 ATS (採用 KS 閘刀切換)", f"ATS {sm['ats_poles']}P N.C/N.O M/E連鎖" if proj.get("has_ats") else f"KS 3P {sm['ks_amp']}A", "OK"),
        ("幹線壓降 (%)", f"{sm['main_vd_pct']:.2f}%", f"上限 <= {proj['vd_limit_feeder']:.1f}%", "OK" if sm["main_vd_ok"] else "WARN"),
        ("分路最大總壓降 (%)", f"{sm['vd_total_max_pct']:.2f}%", f"幹線+分路 <= {proj['vd_limit_feeder'] + proj['vd_limit_branch']:.1f}%", "OK" if sm["vd_total_max_pct"] <= 5.0 else "WARN"),
        ("三相不平衡率 (%)", f"{sm['imbalance_pct']:.2f}%", "建議 <= 15.0%", "OK" if sm["imbalance_ok"] else "WARN"),
        ("功因改善電容器 SC (系統)", f"{sm['sc_req_sys_kvar']:.2f} kVAR", f"@{proj['system_voltage']}V (PF {proj['pf_current']:.2f}→{proj['pf_target']:.2f})", "INFO"),
        ("功因改善電容器 SC (額定)", f"{sm['sc_req_rated_kvar']:.2f} kVAR", f"選用 {sm['sc_unit_kvar']}kVAR × {sm['sc_steps']} @{proj['sc_rated_voltage']}V", "OK" if sm["sc_ok"] else "WARN"),
        ("控制變壓器 TR (kVA)", f"{sm['sub_110_kva']:.2f} kVA 負載", f"選用 {sm['tr_kva']} kVA (220/110V)", "OK"),
        ("不斷電系統 UPS (kVA)", f"{proj['ups_target_kva']:.2f} kVA 目標", f"選用 {sm['ups_kva']} kVA", "OK"),
        ("備用發電機 D/G (kW)", f"{sm['total_demand_kva'] * proj['pf_current'] * 1.25:.1f} kW 估算", f"選用 {sm['dg_kw']} kW", "OK"),
        ("16401-EE 輔助一次側分支", f"{sm['aux_kva']:.3f} kVA", "1φPT×3→5路NFB+3-2A→VS/VM直連APFR與PM", "OK"),
        ("16401-EE 備用接點端子", f"預留 {sm['spare_terminals']} 點", f"使用 {sm['used_terminals']} 點 (≥2且≥15%)", "OK"),
        ("16401-EE 匯流排/色碼", "單片 ≤10mm 鍍銀銅排", sm["spec_phase_colors"], "OK"),
        ("16401-EE 接地銅排", sm["spec_ground_busbar"], sm["spec_door_ground"], "OK"),
        ("16401-EE 控制線/箱體", sm["spec_ctrl_wire"], sm["spec_enclosure"], "OK"),
    ]
    for sp_entry in sub_panels:
        sp = sp_entry["sub_panel"]
        sp_sm = sp_entry["summary"]
        checks.append(
            (
                f"需用分電盤 {sp['panel_id']} ({sp['panel_type']})",
                f"{sp_sm['total_demand_kva']:.2f} kVA / {sp_sm['main_current_a']:.1f} A",
                f"接自第{sp['upstream_circuit_no']}迴路 | 主NFB {sp_sm['main_nfb_at']}AT | 幹線壓降 {sp_sm['feeder_vd_pct']:.2f}%",
                "OK" if sp_sm.get("feeder_vd_ok", sp_sm["feeder_vd_pct"] <= 2.0) else "WARN",
            )
        )

    for i, (k, v, spec, st) in enumerate(checks, start=2):
        ws2.cell(row=i, column=1, value=k).font = Font(name=FONT_NAME, size=10, bold=True)
        ws2.cell(row=i, column=2, value=v).font = Font(name=FONT_NAME, size=10)
        ws2.cell(row=i, column=3, value=spec).font = Font(name=FONT_NAME, size=10)
        status_cell = ws2.cell(row=i, column=4, value="符合 OK" if st == "OK" else ("請檢核" if st == "WARN" else "參考"))
        status_cell.font = Font(name=FONT_NAME, size=10, bold=True)
        status_cell.fill = OK_FILL if st == "OK" else (WARN_FILL if st == "WARN" else SUB_FILL)
        for ci in range(1, 5):
            ws2.cell(row=i, column=ci).border = BORDER
            ws2.cell(row=i, column=ci).alignment = Alignment(horizontal="center" if ci != 1 else "left", vertical="center")
    for col, w in [("A", 30), ("B", 28), ("C", 38), ("D", 14)]:
        ws2.column_dimensions[col].width = w

    # Sheet: 現場里程對照表
    ws3 = wb.create_sheet("現場里程對照表")
    _style_header(ws3, 1, ["迴路", "里程/位置", "設備說明", "至配電盤距離(m)", "壓降(%)", "備註"])
    for idx, c in enumerate([x for x in circuits if not x["is_spare"]], start=2):
        vals = [c["circuit_no"], c.get("mileage") or proj.get("panel_mileage", ""), c["description"], c["distance_m"], c["vd_pct"], c.get("remark", "")]
        for ci, v in enumerate(vals, start=1):
            cell = ws3.cell(row=idx, column=ci, value=v)
            cell.font = Font(name=FONT_NAME, size=10)
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center" if ci not in (3, 6) else "left", vertical="center")
    for col, w in [("A", 8), ("B", 16), ("C", 24), ("D", 16), ("E", 10), ("F", 24)]:
        ws3.column_dimensions[col].width = w

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
