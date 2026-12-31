"""Taiwan electrical SLD capacity calculation engine with Multi-Panel (Main + Sub-Panels) hierarchy.

Upgraded with official structured databases in `electrical_specs/`:
- 太平洋電線電纜 (PEWC) 600V IV / VVF / VV / CV(XLPE) / FR(耐燃) & 15kV/25kV XLPE 完成外徑與 20°C 導體直流電阻
- 南亞塑膠 CNS 1302 硬質聚氯乙烯電線導管 (UPVC) 內外徑規格表
- 台灣《用戶用電設備裝置規則》(民國 115 年 11 月 4 日修正版)：
  * 第 7 條：幹線/分路電壓降檢核與自動放大線徑
  * 第 19 條：低壓分路最小線徑 (>=3.5mm² 絞線；16401-EE 控制信號分路 >=2.0mm²) 與電動機 1.25 倍係數
  * 第 22 條：大電流幹線 >=50mm² 多管並聯規定
  * 第 23 條第 4 款 & 第 25 條：表二五～二/三/四/五 法定安培容量、多導線折減(含諧波中性線)與表二五～七周溫修正
  * 第 79 條：過電流保護裝置 (AT) 協調與小線徑保護上限 (2.0mm²<=15A, 3.5mm²<=20A, 5.5mm²<=30A)
  * 第 93 條：表九三～二 依斷路器 AT 自動選定設備接地導線 (E) 線徑
  * 第 328 / 343 條：表三二八～八 (53%/31%/40%)、表三四三～四 (PVC管) 與表三二八～六 (RSG金屬管) 占積率選管
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from electrical_specs.sld_spec_lookup import ElectricalSpecDB

_SPEC_DB = ElectricalSpecDB(Path(__file__).resolve().parent / "electrical_specs")

STANDARD_AT = [15, 20, 30, 40, 50, 60, 75, 100, 125, 150, 175, 200, 225, 250, 300, 400, 500, 600, 800, 1000, 1200, 1600]
STANDARD_AF = [50, 100, 100, 100, 100, 100, 100, 100, 225, 225, 225, 225, 225, 250, 400, 400, 600, 600, 800, 1000, 1200, 1600]

CTRL_OPTIONS = [
    "無(一般動力/直接供電)",
    "需用分電盤(動力分盤 PDP ⊠)",
    "需用分電盤(照明分盤 LDP ◢)",
    "電動閥門(PLC+手動CS+分路CT/AS)",
    "排水泵(液位61F+手動CS+PLC)",
    "高燈照明(時控T+光控LS+手動CS+SPD)",
    "電磁接觸器(MC)+定時器(T)/溫控",
    "電熱器/烘手機專用迴路([H])",
    "一般照明(現場手動開關)",
    "220V專用插座",
    "110V插座",
    "PLC遠端+現場手動(CS)",
    "PLC監控信號(傳訊器/儀表)",
    "電容器組(APFR自動功因投入)",
]

BUSBAR_TABLE = [
    (100, "12mm×2mm×1"),
    (160, "20mm×3mm×1"),
    (250, "20mm×5mm×1"),
    (400, "30mm×5mm×1"),
    (630, "40mm×5mm×1"),
    (800, "50mm×5mm×1"),
    (1000, "60mm×6mm×1"),
    (1600, "60mm×6mm×2"),
]

SC_UNIT_OPTIONS = [2.5, 5, 10, 15, 20, 25, 30, 50]
STD_TR_KVA = [1, 2, 3, 5, 7.5, 10, 15, 20, 25, 30, 50, 75, 100, 150, 200, 300]
STD_UPS_KVA = [1, 1.5, 2, 2.4, 3, 5, 7.5, 10, 15, 20, 30]
STD_DG_KW = [10, 15, 20, 30, 45, 60, 75, 100, 125, 150, 200, 250, 300, 400, 500]
STD_CT_PRIMARY = [15, 20, 30, 40, 50, 75, 100, 150, 200, 250, 300, 400, 500, 600, 800, 1000, 1200, 1600]

# 20°C 導體直流電阻後備表 (Ω/km) 與管路感抗表 (Ω/km)
_R20_FALLBACK = {
    2.0: 9.24, 3.5: 5.20, 5.5: 3.33, 8.0: 2.31, 14.0: 1.30, 22.0: 0.824,
    30.0: 0.623, 38.0: 0.487, 50.0: 0.378, 60.0: 0.303, 80.0: 0.229,
    100.0: 0.180, 125.0: 0.144, 150.0: 0.118, 200.0: 0.0922, 250.0: 0.0722,
    325.0: 0.0565, 400.0: 0.0454, 500.0: 0.0373,
}
_REACTANCE_OHM_KM = {
    2.0: 0.15, 3.5: 0.14, 5.5: 0.13, 8.0: 0.12, 14.0: 0.115, 22.0: 0.11,
    30.0: 0.105, 38.0: 0.10, 50.0: 0.098, 60.0: 0.095, 80.0: 0.093,
    100.0: 0.091, 125.0: 0.090, 150.0: 0.088, 200.0: 0.086, 250.0: 0.085,
    325.0: 0.084, 400.0: 0.083, 500.0: 0.082,
}


@dataclass
class CircuitInput:
    circuit_no: str
    description: str
    power_value: float
    power_unit: str = "kVA"  # kVA, kW, HP
    qty: int = 1
    voltage: int = 220
    phase: str = "3φ-3W"
    pf: float = 0.85
    df: float = 1.0
    distance_m: float = 20.0
    mileage: str = ""
    breaker_type: str = "ELCB"  # NFB, ELCB, SPARE
    leakage: str = "300mA 0.1sec"
    cable_type: str = "XLPE"    # XLPE(CV), PVC(IV), VV, CVV, FR
    conduit_type: str = "PVC"   # PVC (CNS 1302), RSG (厚金屬導線管)
    remark: str = ""
    forced_phase: str = ""
    is_spare: bool = False
    is_control_sub: bool = False
    ctrl_modes: str = "無(一般動力/直接供電)"
    sub_panel_id: str = ""


@dataclass
class SubPanelInput:
    panel_id: str
    panel_title: str
    panel_type: str = "LDP"
    upstream_circuit_no: str = "8"
    system_voltage: int = 190
    system_phase: str = "3φ-4W"
    has_stepdown_tr: bool = True
    tr_primary_v: int = 380
    tr_secondary_spec: str = "380/110-190V"
    feeder_distance_m: float = 25.0
    location: str = "管理棟"
    circuits: List[CircuitInput] = field(default_factory=list)


@dataclass
class ProjectInput:
    mode: str = "lcp"
    subpanel_layout: str = "same_sheet"
    title_block: str = "v1_approved"
    org_name: str = "經濟部水利署北區水資源分署"
    project_name: str = "石門水庫至新竹聯通管 - 跨河放水段工程"
    drawing_title: str = "電力系統單線圖(LCP301)"
    drawing_no: str = "J-003"
    panel_name: str = "LCP301"
    meter_box_name: str = "WH301"
    designer: str = "陳建盛"
    reviewer: str = "陳建興"
    approver: str = "黃世樑"
    contractor: str = "國統國際股份有限公司"
    subcontractor: str = "巨廷工程顧問股份有限公司"
    rev_date: str = "114/8"
    system_voltage: int = 220
    system_phase: str = "3φ-3W"
    pf_current: float = 0.85
    pf_target: float = 0.95
    df_total: float = 1.0
    sc_rated_voltage: int = 280
    has_generator: bool = True
    has_ats: bool = False
    has_ups: bool = True
    ups_target_kva: float = 1.5
    has_tr_110: bool = True
    use_tr_max_for_sub: bool = False
    tr_secondary_v: int = 110
    feeder_distance_m: float = 35.0
    vd_limit_feeder: float = 2.0
    vd_limit_branch: float = 3.0
    panel_mileage: str = "3K+188.55"
    font_name: str = "Microsoft JhengHei"
    text_height_body: float = 2.0
    text_height_title: float = 4.0
    aux_lighting: bool = True
    aux_temp_humid: bool = True
    aux_indicator: bool = True
    aux_fan_heater: bool = True
    aux_ctrl_power: bool = True
    # 《用戶用電設備裝置規則》(115.11.04) 計算環境參數
    ambient_temp_c: float = 35.0
    terminal_temp_limit_c: int = 75   # 75: 端子75°C限制(表二五～三); 90: 全額90°C(表二五～四); 60: PVC管60°C嚴格限制(表二五～五)
    has_harmonics: bool = False       # 第25條第6款：3φ-4W / 1φ-3W 中性線含諧波時計入載流導線
    circuits: List[CircuitInput] = field(default_factory=list)
    sub_panels: List[SubPanelInput] = field(default_factory=list)


def convert_to_kva(value: float, unit: str, pf: float = 0.85) -> float:
    u = unit.strip().lower()
    if value <= 0:
        return 0.0
    if u == "kva":
        return value
    if u == "kw":
        return value / max(pf, 0.5)
    if u == "hp":
        return value * 1.0
    if u == "w":
        return (value / 1000.0) / max(pf, 0.5)
    return value


def is_three_phase(phase: str) -> bool:
    return "3φ" in phase or "3Φ" in phase or "3P" in phase.upper()


def _phase_to_code(phase: str) -> str:
    if "4W" in phase:
        return "3P4W"
    if is_three_phase(phase):
        return "3P3W"
    if "3W" in phase:
        return "1P3W"
    return "1P2W"


def _circuit_conductor_count(phase: str) -> int:
    if "4W" in phase:
        return 4
    if is_three_phase(phase) or "3W" in phase:
        return 3
    return 2


def calc_current_a(kva: float, voltage: int, phase: str) -> float:
    if kva <= 0 or voltage <= 0:
        return 0.0
    if is_three_phase(phase):
        return (kva * 1000.0) / (math.sqrt(3) * voltage)
    return (kva * 1000.0) / voltage


def select_nfb(current_a: float, is_motor: bool = False) -> Tuple[int, int, str]:
    factor = 1.25 if is_motor else 1.15
    target = max(current_a * factor, 15.0)
    for af, at in zip(STANDARD_AF, STANDARD_AT):
        if at >= target:
            icu = "15kA" if af <= 100 else ("25kA" if af <= 250 else "35kA")
            return af, at, icu
    return 1600, 1600, "50kA"


def _fmt_area(area: float) -> str:
    return f"{area:.1f}" if area in (2.0, 3.5, 5.5) else f"{int(area)}"


def _normalize_db_cable_type(cable_type: str) -> str:
    ct = (cable_type or "XLPE").strip().upper()
    if ct in ("XLPE", "CV"):
        return "CV"
    if ct in ("PVC", "IV"):
        return "IV"
    if ct in ("VV", "CVV"):
        return "VV"
    if ct == "FR":
        return "FR"
    return "CV"


def _select_rsg_conduit(items: List[Dict[str, Any]]) -> Tuple[int, float]:
    """依《用戶用電設備裝置規則》表三二八～六及表三二八～八選定厚金屬導線管 (RSG) 最小管徑。"""
    total_cnt = sum(int(i["count"]) for i in items)
    total_area = sum(math.pi * (float(i["outer_dia_mm"]) / 2.0) ** 2 * int(i["count"]) for i in items)
    fill_limit = 0.53 if total_cnt == 1 else (0.31 if total_cnt == 2 else 0.40)

    rsg_rows = _SPEC_DB.code["lv_tables"].get("table_328_6_rsg_metal_conduit_official_area", [])
    for r in rsg_rows:
        tot_a = float(r["approx_total_area_mm2"])
        allow = float(r["area_40pct_mm2"]) if math.isclose(fill_limit, 0.40) else tot_a * fill_limit
        if total_area <= allow:
            return int(r["nominal_conduit_mm"]), round((total_area / tot_a) * 100.0, 2)
    return 104, round((total_area / 8885.0) * 100.0, 2)


def select_code_compliant_cable(
    *,
    load_current_a: float,
    design_amp: float,
    nfb_at: int,
    voltage: int,
    phase: str,
    distance_m: float,
    pf: float,
    vd_limit_pct: float,
    cable_type: str = "XLPE",
    conduit_type: str = "PVC",
    prefer_multicore: bool = True,
    allow_2mm2_control: bool = False,
    is_motor: bool = False,
    ambient_temp_c: float = 35.0,
    terminal_temp_limit_c: int = 75,
    has_harmonics: bool = False,
) -> Dict[str, Any]:
    """
    整合太平洋電線電纜型錄、南亞 CNS 1302 PVC 管與《用戶用電設備裝置規則》(115.11.04) 全自動選線與選管：
    1. 設備接地線 E 依第 93 條（表九三～二）由斷路器 nfb_at 決定。
    2. 安培容量依第 23 條第 4 款及第 25 條查表（含多導線/諧波中性線與表二五～七周溫修正）。
    3. 遵守第 19 條最小線徑 (>=3.5mm²；控制副迴路 15AT 得用 2.0mm²) 及第 79 條過電流保護協調。
    4. 依太平洋 20°C 導體電阻換算運轉溫度阻抗檢核第 7 條壓降，超標自動放大線徑。
    5. 單管超過 500mm² 時自動依第 22 條以 >=50mm² 分管並聯。
    6. 依相線+中性線+接地線真實完成外徑查表三四三～四(PVC)或表三二八～六(RSG)及表三二八～八選出導管管徑。
    """
    db_ct = _normalize_db_cable_type(cable_type)
    cond_t = (conduit_type or "PVC").strip().upper()
    ph_code = _phase_to_code(phase)
    n_circuit_wires = _circuit_conductor_count(phase)
    n_cc = _SPEC_DB.count_current_carrying_conductors(ph_code, circuits_in_conduit=1, has_harmonics=has_harmonics)

    # 配線法與溫度上限映射
    if db_ct in ("IV", "VV"):
        wm = "pvc_conduit_strict" if cond_t == "PVC" else "metal_conduit_or_cable"
        term_limit: Optional[int] = 60
    else:
        if terminal_temp_limit_c <= 60 and cond_t == "PVC":
            wm = "pvc_conduit_strict"
            term_limit = 60
        else:
            wm = "metal_conduit_or_cable"
            term_limit = None if terminal_temp_limit_c >= 90 else 75

    # 表九三～二 設備接地導線
    egc_row = _SPEC_DB.select_equipment_grounding_conductor(nfb_at)
    egc_area = float(egc_row["copper_stranded_mm2"])
    egc_str = _fmt_area(egc_area)
    egc_spec = _SPEC_DB.get_lv_wire("IV", cores=1, nominal_area_mm2=egc_area)

    # 候選截面積清單 (2.0mm² 僅供 15AT 控制信號迴路，一般分路依第19條由 3.5mm² 起跳)
    base_areas = [3.5, 5.5, 8.0, 14.0, 22.0, 30.0, 38.0, 50.0, 60.0, 80.0, 100.0, 125.0, 150.0, 200.0, 250.0, 325.0, 400.0, 500.0]
    if allow_2mm2_control and nfb_at <= 15:
        candidate_areas = [2.0] + base_areas
    else:
        candidate_areas = base_areas

    small_caps = {2.0: 15, 3.5: 20, 5.5: 30}
    chosen = None
    best_fallback = None

    for parallel_sets in range(1, 7):
        for area in candidate_areas:
            if parallel_sets > 1 and area < 50.0:
                continue
            if parallel_sets == 1 and area in small_caps and nfb_at > small_caps[area]:
                continue

            # 判斷採用多芯電纜 (2C/3C/4C) 或單芯 (1C)
            use_mc = False
            wire_spec = None
            if prefer_multicore and parallel_sets == 1 and db_ct != "IV":
                try:
                    wire_spec = _SPEC_DB.get_lv_wire(
                        db_ct,
                        cores=n_circuit_wires,
                        nominal_area_mm2=area,
                        conductor_type="compressed_circular" if (db_ct == "FR" and area >= 8.0) else None,
                    )
                    use_mc = True
                except LookupError:
                    use_mc = False

            if not use_mc:
                try:
                    wire_spec = _SPEC_DB.get_lv_wire(
                        db_ct if db_ct != "VV" else "CV",
                        cores=1,
                        nominal_area_mm2=area,
                        conductor_type="compressed_circular" if (db_ct == "FR" and area >= 8.0) else None,
                    )
                except LookupError:
                    continue

            # 法規安培容量計算 (2.0mm² 絞線不在表二五～二至五絞線欄，對應單線2.0mm / 絞線過渡保守值)
            if math.isclose(area, 2.0):
                amp_info = _SPEC_DB.get_lv_ampacity(
                    db_ct,
                    solid_dia_mm=2.0,
                    wiring_method=wm,
                    current_carrying_conductors=n_cc,
                    ambient_temp_c=ambient_temp_c,
                    terminal_temp_limit_c=term_limit,
                )
            else:
                amp_info = _SPEC_DB.get_lv_ampacity(
                    db_ct,
                    nominal_area_mm2=area,
                    wiring_method=wm,
                    current_carrying_conductors=n_cc,
                    ambient_temp_c=ambient_temp_c,
                    terminal_temp_limit_c=term_limit,
                )

            total_amp = round(amp_info["allowable_ampacity_a"] * parallel_sets, 2)
            if total_amp < design_amp:
                continue

            # 第 79 條斷路器保護協調：非電動機迴路原則須 導線安培容量 >= 斷路器 AT
            # （僅於 325mm² 以上大線徑遇標準斷路器級距跳躍 <=800A 時，始動用第79條第1項第2款高一級例外）
            if not is_motor and nfb_at > total_amp:
                if area < 325.0 or nfb_at > 800:
                    continue
                prev_std = max((b for b in STANDARD_AT if b < nfb_at), default=0)
                if total_amp <= prev_std:
                    continue

            r20 = (
                wire_spec.get("max_dc_resistance_20c_ohm_per_km")
                or wire_spec.get("conductor_resistance_20c_ohm_per_km")
                or _R20_FALLBACK[area]
            )
            op_temp = float(amp_info["effective_temp_rating_c"])
            r_eff = round(r20 * (1.0 + 0.00393 * (op_temp - 20.0)), 4)
            x_km = _REACTANCE_OHM_KM[area]
            vd_pct = round(
                calc_voltage_drop_pct(
                    load_current_a, voltage, phase, distance_m, r_eff / parallel_sets, x_km / parallel_sets, pf
                ),
                2,
            )

            cand_tuple = (parallel_sets, area, use_mc, wire_spec, amp_info, total_amp, r_eff, x_km, vd_pct)
            best_fallback = cand_tuple
            if vd_pct <= vd_limit_pct or distance_m <= 0:
                chosen = cand_tuple
                break
        if chosen is not None:
            break

    if chosen is None:
        chosen = best_fallback

    parallel_sets, area, use_mc, wire_spec, amp_info, total_amp, r_eff, x_km, vd_pct = chosen
    cond_str = _fmt_area(area)

    # 導線管選型 (每並聯管獨立穿線 + 獨立一條設備接地線 E)
    if use_mc:
        items = [
            {"outer_dia_mm": wire_spec["approx_outer_dia_mm"], "count": 1},
            {"outer_dia_mm": egc_spec["approx_outer_dia_mm"], "count": 1},
        ]
        cores_prefix = f"{n_circuit_wires}C"
    else:
        items = [
            {"outer_dia_mm": wire_spec["approx_outer_dia_mm"], "count": n_circuit_wires},
            {"outer_dia_mm": egc_spec["approx_outer_dia_mm"], "count": 1},
        ]
        cores_prefix = f"{n_circuit_wires}-1C"

    if cond_t == "PVC":
        pvc_res = _SPEC_DB.recommend_pvc_conduit(items)
        raw_code = pvc_res["recommended_conduit"]["code"]
        conduit_mm = 200 if raw_code == "E200" else int(raw_code)
        fill_pct = pvc_res["actual_fill_percent"]
    else:
        conduit_mm, fill_pct = _select_rsg_conduit(items)

    ct_display = (cable_type or "XLPE").strip().upper()
    base_lbl = f"({cores_prefix} {ct_display} {cond_str}, E{egc_str}) {cond_t} φ{conduit_mm}"
    full_lbl = f"{parallel_sets}×{base_lbl}" if parallel_sets > 1 else base_lbl

    return {
        "cable_mm2": cond_str if parallel_sets == 1 else f"{parallel_sets}×{cond_str}",
        "single_cable_mm2": cond_str,
        "parallel_sets": parallel_sets,
        "cores_prefix": cores_prefix,
        "ground_mm2": egc_str,
        "conduit_mm": conduit_mm,
        "cable_label": full_lbl,
        "ampacity_a": total_amp,
        "regulation_table": amp_info["regulation_table"],
        "cable_outer_dia_mm": wire_spec["approx_outer_dia_mm"],
        "ground_outer_dia_mm": egc_spec["approx_outer_dia_mm"],
        "conduit_fill_pct": fill_pct,
        "r_ohm_km": round(r_eff / parallel_sets, 4),
        "x_ohm_km": round(x_km / parallel_sets, 4),
        "vd_pct": vd_pct,
    }


def select_cable(design_amp: float, cable_type: str = "XLPE", conduit_type: str = "PVC"):
    """Backward-compatible helper delegating to the Taiwan Electrical Code + PEWC/CNS1302 engine."""
    est_at = int(round_std(max(design_amp, 15.0), [float(x) for x in STANDARD_AT]))
    res = select_code_compliant_cable(
        load_current_a=design_amp,
        design_amp=design_amp,
        nfb_at=est_at,
        voltage=220,
        phase="3φ-3W",
        distance_m=0.0,
        pf=0.85,
        vd_limit_pct=3.0,
        cable_type=cable_type,
        conduit_type=conduit_type,
        prefer_multicore=False,
    )
    return res["single_cable_mm2"], res["ground_mm2"], res["conduit_mm"], res["r_ohm_km"], res["x_ohm_km"]


def select_busbar(amp: float) -> str:
    for max_a, spec in BUSBAR_TABLE:
        if max_a >= amp:
            return spec
    return "60mm×6mm×2"


def calc_voltage_drop_pct(
    current_a: float,
    voltage: int,
    phase: str,
    distance_m: float,
    r_ohm_km: float,
    x_ohm_km: float,
    pf: float = 0.85,
) -> float:
    if current_a <= 0 or distance_m <= 0 or voltage <= 0:
        return 0.0
    sin_phi = math.sqrt(max(0.0, 1.0 - pf * pf))
    z_eff = r_ohm_km * pf + x_ohm_km * sin_phi
    l_km = distance_m / 1000.0
    k = math.sqrt(3) if is_three_phase(phase) else 2.0
    vd_v = k * current_a * z_eff * l_km
    return (vd_v / voltage) * 100.0


def format_cable_label(phase: str, cable_type: str, cond: str, gnd: str, conduit_type: str, cond_d: int) -> str:
    ct = cable_type.upper()
    n_w = _circuit_conductor_count(phase)
    cores = f"{n_w}-1C" if ct in ("PVC", "IV") else f"{n_w}C"
    return f"({cores} {ct} {cond}, E{gnd}) {conduit_type.upper()} φ{cond_d}"


def round_std(val: float, choices: List[float]) -> float:
    for c in choices:
        if c >= val:
            return c
    return choices[-1]


def ctrl_terminal_points(ctrl_desc: str) -> int:
    s = ctrl_desc or ""
    if "電動閥門" in s:
        return 12
    if "排水泵" in s or "61F" in s:
        return 10
    if "高燈" in s or ("時控" in s and "光控" in s):
        return 8
    if "MC" in s or ("PLC" in s and "手動" in s):
        return 6
    if any(k in s for k in ("PLC", "手動", "時控", "光控", "APFR")):
        return 4
    return 2


def infer_chinese_ctrl(name: str, voltage: int = 220, is_spare: bool = False) -> str:
    if is_spare:
        return "無(一般動力/直接供電)"
    if any(k in name for k in ("照明分盤", "電燈分盤", "1R", "2R", "3R", "LP")):
        return "需用分電盤(照明分盤 LDP ◢)"
    if any(k in name for k in ("分盤", "分電盤", "1P1", "2P", "3P", "4P", "LCP", "EP", "KP")):
        return "需用分電盤(動力分盤 PDP ⊠)"
    if any(k in name for k in ("蝶閥", "減壓閥", "控制閥", "電動閥")):
        return "電動閥門(PLC+手動CS+分路CT/AS)"
    if any(k in name for k in ("排水泵", "抽水", "污水")):
        return "排水泵(液位61F+手動CS+PLC)"
    if any(k in name for k in ("高燈", "路燈")):
        return "高燈照明(時控T+光控LS+手動CS+SPD)"
    if any(k in name for k in ("烘手機", "電熱", "加熱器", "飲水機")):
        return "電熱器/烘手機專用迴路([H])"
    if "插座" in name:
        return "110V插座" if voltage == 110 or "110" in name else "220V專用插座"
    if "照明" in name or "燈" in name:
        return "一般照明(現場手動開關)"
    if any(k in name for k in ("壓力計", "流量計", "水量計", "傳訊", "PLC")):
        return "PLC監控信號(傳訊器/儀表)"
    if "電容" in name or "SC" in name.upper():
        return "電容器組(APFR自動功因投入)"
    return "無(一般動力/直接供電)"


def _calc_circuit_list(
    circuits: List[CircuitInput],
    sys_phase: str,
    vd_limit_branch: float,
    ambient_temp_c: float = 35.0,
    terminal_temp_limit_c: int = 75,
    has_harmonics: bool = False,
) -> Tuple[List[Dict], Dict[str, float], float, float, float]:
    results = []
    phase_loads = {"A": 0.0, "B": 0.0, "C": 0.0}
    total_connected_kva = 0.0
    total_demand_kva = 0.0
    sub_110_kva = 0.0

    for c in circuits:
        cm = c.ctrl_modes if c.ctrl_modes else infer_chinese_ctrl(c.description, c.voltage, c.is_spare)
        if c.is_spare or c.power_value <= 0:
            poles = 3 if is_three_phase(c.phase) else (2 if c.voltage >= 190 else 1)
            results.append(
                {
                    **asdict(c),
                    "ctrl_modes": "無(一般動力/直接供電)",
                    "kva": 0.0,
                    "demand_kva": 0.0,
                    "current_a": 0.0,
                    "load_a": 0.0,
                    "load_b": 0.0,
                    "load_c": 0.0,
                    "phase_tag": "-",
                    "nfb_poles": poles,
                    "nfb_af": 100,
                    "nfb_at": 15,
                    "nfb_icu": "15kA",
                    "cable_mm2": "-",
                    "ground_mm2": "-",
                    "conduit_mm": 0,
                    "cable_label": "備用 (SPARE)",
                    "ampacity_a": 0.0,
                    "regulation_table": "-",
                    "conduit_fill_pct": 0.0,
                    "vd_pct": 0.0,
                    "vd_ok": True,
                }
            )
            continue

        is_cap = "電容器組" in cm
        unit_kva = convert_to_kva(c.power_value, c.power_unit, c.pf)
        kva = round(unit_kva * c.qty, 3)
        demand_kva = round(kva * c.df, 3)
        current_a = round(calc_current_a(kva, c.voltage, c.phase), 2)
        if not is_cap:
            total_connected_kva += kva
            total_demand_kva += demand_kva
        if c.voltage == 110 and "4W" not in sys_phase or c.is_control_sub:
            sub_110_kva += kva

        la = lb = lc = 0.0
        ptag = "ABC"
        if is_three_phase(c.phase):
            each = round(kva / 3.0, 3)
            la = each
            lb = each
            lc = round(kva - 2 * each, 3)
            ptag = "ABC"
        else:
            fp = c.forced_phase.strip().upper()
            target = fp if fp in ("A", "B", "C") else min(phase_loads, key=lambda k: phase_loads[k])
            if target == "A":
                la = kva
                ptag = "AN" if "4W" in sys_phase else "AB"
            elif target == "B":
                lb = kva
                ptag = "BN" if "4W" in sys_phase else "BC"
            else:
                lc = kva
                ptag = "CN" if "4W" in sys_phase else "CA"

        if not is_cap:
            phase_loads["A"] = round(phase_loads["A"] + la, 3)
            phase_loads["B"] = round(phase_loads["B"] + lb, 3)
            phase_loads["C"] = round(phase_loads["C"] + lc, 3)

        is_motor = c.power_unit.strip().lower() == "hp" or any(
            kw in c.description for kw in ("泵", "馬達", "蝶閥", "閥", "抽水", "風扇", "壓縮機", "主機")
        )
        is_sub_feeder = bool(c.sub_panel_id) or "需用分電盤" in cm
        allow_ctrl_2mm2 = bool(c.is_control_sub or "PLC監控信號" in cm)

        af, at, icu = select_nfb(current_a * (1.35 if is_cap else 1.0), is_motor=is_motor)
        design_amp = current_a * (1.35 if is_cap else (1.25 if is_motor else 1.15))

        cb_sel = select_code_compliant_cable(
            load_current_a=current_a,
            design_amp=design_amp,
            nfb_at=at,
            voltage=c.voltage,
            phase=c.phase,
            distance_m=c.distance_m,
            pf=c.pf,
            vd_limit_pct=vd_limit_branch,
            cable_type=c.cable_type,
            conduit_type=c.conduit_type,
            prefer_multicore=not is_sub_feeder,
            allow_2mm2_control=allow_ctrl_2mm2,
            is_motor=is_motor,
            ambient_temp_c=ambient_temp_c,
            terminal_temp_limit_c=terminal_temp_limit_c,
            has_harmonics=has_harmonics,
        )
        vd_pct = cb_sel["vd_pct"]
        vd_ok = vd_pct <= vd_limit_branch
        poles = 3 if is_three_phase(c.phase) else (1 if ("4W" in sys_phase and c.voltage <= 120) else 2)

        results.append(
            {
                **asdict(c),
                "ctrl_modes": cm,
                "kva": kva,
                "demand_kva": demand_kva,
                "current_a": current_a,
                "load_a": round(la, 3),
                "load_b": round(lb, 3),
                "load_c": round(lc, 3),
                "phase_tag": ptag,
                "nfb_poles": poles,
                "nfb_af": af,
                "nfb_at": at,
                "nfb_icu": icu,
                "cable_mm2": cb_sel["cable_mm2"],
                "ground_mm2": cb_sel["ground_mm2"],
                "conduit_mm": cb_sel["conduit_mm"],
                "cable_label": cb_sel["cable_label"],
                "ampacity_a": cb_sel["ampacity_a"],
                "regulation_table": cb_sel["regulation_table"],
                "conduit_fill_pct": cb_sel["conduit_fill_pct"],
                "vd_pct": vd_pct,
                "vd_ok": vd_ok,
            }
        )

    return results, phase_loads, total_connected_kva, total_demand_kva, sub_110_kva


def calculate_sub_panel(
    sp: SubPanelInput,
    vd_limit_branch: float = 3.0,
    vd_limit_feeder: float = 2.0,
    ambient_temp_c: float = 35.0,
    terminal_temp_limit_c: int = 75,
    has_harmonics: bool = False,
) -> Dict:
    rows, ph, conn_kva, dem_kva, _ = _calc_circuit_list(
        sp.circuits,
        sp.system_phase,
        vd_limit_branch,
        ambient_temp_c=ambient_temp_c,
        terminal_temp_limit_c=terminal_temp_limit_c,
        has_harmonics=has_harmonics,
    )
    conn_kva = round(conn_kva, 2)
    dem_kva = round(dem_kva, 2)
    main_amp = round(calc_current_a(dem_kva, sp.system_voltage, sp.system_phase), 2)
    af, at, icu = select_nfb(main_amp, False)

    feeder_v = sp.tr_primary_v if sp.has_stepdown_tr else sp.system_voltage
    feeder_amp = round(calc_current_a(dem_kva, feeder_v, sp.system_phase), 2)
    _, f_at, _ = select_nfb(feeder_amp, False)
    feeder_cb = select_code_compliant_cable(
        load_current_a=feeder_amp,
        design_amp=feeder_amp * 1.15,
        nfb_at=f_at,
        voltage=feeder_v,
        phase=sp.system_phase,
        distance_m=sp.feeder_distance_m,
        pf=0.85,
        vd_limit_pct=vd_limit_feeder,
        cable_type="XLPE",
        conduit_type="PVC",
        prefer_multicore=False,
        ambient_temp_c=ambient_temp_c,
        terminal_temp_limit_c=terminal_temp_limit_c,
        has_harmonics=has_harmonics,
    )
    vd_pct = feeder_cb["vd_pct"]
    bus_spec = select_busbar(at)
    vals = [ph["A"], ph["B"], ph["C"]]
    avg = sum(vals) / 3.0 if sum(vals) > 0 else 1.0
    imb = round((max(abs(v - avg) for v in vals) / avg) * 100.0, 2)
    tr_kva = round_std(max(dem_kva * 1.2, 10.0), STD_TR_KVA) if sp.has_stepdown_tr else 0
    return {
        "sub_panel": asdict(sp),
        "circuits": rows,
        "summary": {
            "total_connected_kva": conn_kva,
            "total_demand_kva": dem_kva,
            "upstream_kva": tr_kva if sp.has_stepdown_tr else dem_kva,
            "tr_kva": tr_kva,
            "main_current_a": main_amp,
            "main_nfb_af": af,
            "main_nfb_at": at,
            "main_nfb_icu": icu,
            "busbar_spec": bus_spec,
            "feeder_cable_label": feeder_cb["cable_label"],
            "feeder_vd_pct": vd_pct,
            "feeder_vd_ok": vd_pct <= vd_limit_feeder,
            "phase_a_kva": ph["A"],
            "phase_b_kva": ph["B"],
            "phase_c_kva": ph["C"],
            "imbalance_pct": imb,
        },
    }


def calculate_project(project: ProjectInput) -> dict:
    # 1. Calculate all sub-panels first and auto-sync their total kVA into upstream main panel feeders!
    sub_results: List[Dict] = []
    sub_map: Dict[str, Dict] = {}
    for sp in project.sub_panels:
        sr = calculate_sub_panel(
            sp,
            vd_limit_branch=project.vd_limit_branch,
            vd_limit_feeder=project.vd_limit_feeder,
            ambient_temp_c=project.ambient_temp_c,
            terminal_temp_limit_c=project.terminal_temp_limit_c,
            has_harmonics=project.has_harmonics,
        )
        sub_results.append(sr)
        sub_map[sp.panel_id] = sr
        if sp.upstream_circuit_no:
            sub_map[f"NO:{sp.upstream_circuit_no}"] = sr

    synced_circuits: List[CircuitInput] = []
    for c in project.circuits:
        cc = CircuitInput(**asdict(c))
        matched_sp = sub_map.get(cc.sub_panel_id) or sub_map.get(f"NO:{cc.circuit_no}")
        if matched_sp:
            sp_info = matched_sp["sub_panel"]
            sp_sm = matched_sp["summary"]
            cc.sub_panel_id = sp_info["panel_id"]
            cc.power_value = sp_sm["total_demand_kva"]
            cc.power_unit = "kVA"
            cc.qty = 1
            cc.ctrl_modes = (
                "需用分電盤(照明分盤 LDP ◢)" if sp_info["panel_type"] == "LDP" else "需用分電盤(動力分盤 PDP ⊠)"
            )
        synced_circuits.append(cc)

    results, phase_loads, total_connected_kva, total_demand_kva, sub_110_kva = _calc_circuit_list(
        synced_circuits,
        project.system_phase,
        project.vd_limit_branch,
        ambient_temp_c=project.ambient_temp_c,
        terminal_temp_limit_c=project.terminal_temp_limit_c,
        has_harmonics=project.has_harmonics,
    )

    tr_kva = (
        round_std(max(sub_110_kva * 1.25, 3.0), STD_TR_KVA)
        if (project.has_tr_110 and sub_110_kva > 0)
        else (3.0 if project.has_tr_110 else 0.0)
    )
    if project.use_tr_max_for_sub and project.has_tr_110 and sub_110_kva > 0:
        delta = max(0.0, tr_kva - sub_110_kva)
        total_connected_kva += delta
        total_demand_kva += delta

    total_connected_kva = round(total_connected_kva, 2)
    total_demand_kva = round(total_demand_kva * project.df_total, 2)
    main_current_a = round(calc_current_a(total_demand_kva, project.system_voltage, project.system_phase), 2)
    main_af, main_at, main_icu = select_nfb(main_current_a, is_motor=False)
    ks_amp = 100 if main_at <= 100 else int(round_std(main_at, [100, 150, 200, 300, 400, 600, 800, 1200, 1600]))
    ct_primary = int(round_std(max(main_current_a * 1.25, float(main_at)), STD_CT_PRIMARY))

    main_cb = select_code_compliant_cable(
        load_current_a=main_current_a,
        design_amp=main_current_a * 1.15,
        nfb_at=main_at,
        voltage=project.system_voltage,
        phase=project.system_phase,
        distance_m=project.feeder_distance_m,
        pf=project.pf_current,
        vd_limit_pct=project.vd_limit_feeder,
        cable_type="XLPE",
        conduit_type="PVC",
        prefer_multicore=False,
        ambient_temp_c=project.ambient_temp_c,
        terminal_temp_limit_c=project.terminal_temp_limit_c,
        has_harmonics=project.has_harmonics,
    )
    emg_cb = select_code_compliant_cable(
        load_current_a=main_current_a,
        design_amp=main_current_a * 1.15,
        nfb_at=main_at,
        voltage=project.system_voltage,
        phase=project.system_phase,
        distance_m=project.feeder_distance_m,
        pf=project.pf_current,
        vd_limit_pct=project.vd_limit_feeder,
        cable_type="FR",
        conduit_type="RSG",
        prefer_multicore=False,
        ambient_temp_c=project.ambient_temp_c,
        terminal_temp_limit_c=project.terminal_temp_limit_c,
        has_harmonics=project.has_harmonics,
    )

    main_vd_pct = main_cb["vd_pct"]
    busbar_spec = select_busbar(main_at)

    vals = [phase_loads["A"], phase_loads["B"], phase_loads["C"]]
    avg_load = sum(vals) / 3.0 if sum(vals) > 0 else 1.0
    max_dev = max(abs(v - avg_load) for v in vals)
    imbalance_pct = round((max_dev / avg_load) * 100.0, 2)

    pf1 = min(max(project.pf_current, 0.5), 0.99)
    pf2 = min(max(project.pf_target, pf1 + 0.01), 0.99)
    tan_diff = math.tan(math.acos(pf1)) - math.tan(math.acos(pf2))
    sc_req_sys_kvar = round(total_demand_kva * pf1 * tan_diff, 2)
    ratio_sq = (project.sc_rated_voltage / float(project.system_voltage)) ** 2
    sc_req_rated_kvar = round(sc_req_sys_kvar * ratio_sq, 2)
    unit_target = sc_req_rated_kvar / 2.0
    sc_unit_kvar = round_std(unit_target, SC_UNIT_OPTIONS) if sc_req_rated_kvar > 0 else 5.0
    sc_steps = 2
    sc_total_rated_kvar = round(sc_unit_kvar * sc_steps, 2)
    sc_equiv_sys_kvar = round(sc_total_rated_kvar / ratio_sq, 2)
    sc_ok = sc_equiv_sys_kvar >= sc_req_sys_kvar

    ups_kva = round_std(max(project.ups_target_kva, sub_110_kva * 0.5), STD_UPS_KVA) if project.has_ups else 0
    dg_req_kw = total_demand_kva * pf1 * 1.25
    dg_kw = round_std(max(dg_req_kw, 10.0), STD_DG_KW) if (project.has_generator or project.has_ats) else 0

    aux_kva = round(
        (0.015 if project.aux_lighting else 0.0)
        + (0.02 if project.aux_temp_humid else 0.0)
        + (0.01 if project.aux_indicator else 0.0)
        + (0.19 if project.aux_fan_heater else 0.0)
        + (0.50 if project.aux_ctrl_power else 0.0),
        3,
    )
    active_circuits = sum(1 for r in results if not r["is_spare"])
    ctrl_pts = sum(ctrl_terminal_points(r.get("ctrl_modes", "")) for r in results if not r["is_spare"])
    used_terminals = max(active_circuits * 4 + ctrl_pts, 12)
    spare_terminals = max(2, math.ceil(used_terminals * 0.15))
    tr_nfb_at = int(round_std(max((tr_kva * 1000.0 / 110.0) * 1.15, 30.0), STANDARD_AT)) if tr_kva > 0 else 30
    cores_str = "3-1C" if "3W" in project.system_phase else "4-1C"
    p_prefix = f"{main_cb['parallel_sets']}×" if main_cb["parallel_sets"] > 1 else ""
    ep_prefix = f"{emg_cb['parallel_sets']}×" if emg_cb["parallel_sets"] > 1 else ""

    return {
        "project": asdict(project),
        "circuits": results,
        "sub_panels": sub_results,
        "summary": {
            "total_connected_kva": total_connected_kva,
            "total_demand_kva": total_demand_kva,
            "main_current_a": main_current_a,
            "main_nfb_af": main_af,
            "main_nfb_at": main_at,
            "main_nfb_icu": main_icu,
            "ats_poles": 3 if "3W" in project.system_phase else 4,
            "ks_amp": ks_amp,
            "ct_ratio": f"{ct_primary}/5A",
            "tr_nfb_at": tr_nfb_at,
            "main_cable_mm2": main_cb["cable_mm2"],
            "main_ground_mm2": main_cb["ground_mm2"],
            "main_conduit_mm": main_cb["conduit_mm"],
            "main_ampacity_a": main_cb["ampacity_a"],
            "main_regulation_table": main_cb["regulation_table"],
            "main_conduit_fill_pct": main_cb["conduit_fill_pct"],
            "main_cable_label": f"{p_prefix}({cores_str} XLPE {main_cb['single_cable_mm2']}, E{main_cb['ground_mm2']}) φ{main_cb['conduit_mm']}",
            "emg_cable_label": f"{ep_prefix}({cores_str} FR {emg_cb['single_cable_mm2']}, E{emg_cb['ground_mm2']}) RSG φ{emg_cb['conduit_mm']}",
            "main_vd_pct": main_vd_pct,
            "main_vd_ok": main_vd_pct <= project.vd_limit_feeder,
            "busbar_spec": busbar_spec,
            "phase_a_kva": round(phase_loads["A"], 3),
            "phase_b_kva": round(phase_loads["B"], 3),
            "phase_c_kva": round(phase_loads["C"], 3),
            "imbalance_pct": imbalance_pct,
            "imbalance_ok": imbalance_pct <= 15.0,
            "tan_diff": round(tan_diff, 3),
            "sc_req_sys_kvar": sc_req_sys_kvar,
            "sc_req_rated_kvar": sc_req_rated_kvar,
            "sc_unit_kvar": sc_unit_kvar,
            "sc_steps": sc_steps,
            "sc_total_rated_kvar": sc_total_rated_kvar,
            "sc_equiv_sys_kvar": sc_equiv_sys_kvar,
            "sc_ok": sc_ok,
            "sub_110_kva": round(sub_110_kva, 3),
            "tr_kva": tr_kva,
            "ups_kva": ups_kva,
            "dg_kw": dg_kw,
            "vd_total_max_pct": round(main_vd_pct + max((r["vd_pct"] for r in results), default=0.0), 2),
            "aux_kva": aux_kva,
            "used_terminals": used_terminals,
            "spare_terminals": spare_terminals,
            "code_basis_note": f"《用戶用電設備裝置規則》(115.11.04) 第25/79/93/343條｜周溫 {project.ambient_temp_c:g}°C｜端子上限 {project.terminal_temp_limit_c}°C",
            "spec_ground_busbar": "50mm×6mm 鍍銀銅排 (接 38~100mm² 綠色PVC地線)",
            "spec_door_ground": "≥22mm² 軟銅帶接地線",
            "spec_ctrl_wire": "600V SIS 灰 ≥2.0mm² (PT≥3.5mm² / CT≥5.5mm²)",
            "spec_phase_colors": "R紅 / S黑 / T藍 / N白",
            "spec_enclosure": "SUS 316 (板2.0mm/架3.0mm/塗裝60μm)",
        },
    }


def sample_lcp_project() -> ProjectInput:
    return ProjectInput(
        mode="lcp",
        title_block="v1_approved",
        org_name="經濟部水利署北區水資源分署",
        project_name="石門水庫至新竹聯通管 - 跨河放水段工程",
        drawing_title="電力系統單線圖(LCP301)",
        drawing_no="J-003",
        panel_name="LCP301",
        meter_box_name="WH301",
        system_voltage=220,
        system_phase="3φ-3W",
        pf_current=0.85,
        pf_target=0.95,
        sc_rated_voltage=280,
        has_generator=True,
        has_ups=True,
        ups_target_kva=1.5,
        has_tr_110=True,
        feeder_distance_m=36.45,
        panel_mileage="3K+188.55",
        circuits=[
            CircuitInput("1", "電動蝶閥", 3.5, "kW", 1, 220, "3φ-3W", 0.85, 1.0, 36.45, "3K+225.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "屬機械設備", ctrl_modes="電動閥門(PLC+手動CS+分路CT/AS)"),
            CircuitInput("2", "減壓閥", 3.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 41.45, "3K+230.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "屬機械設備", ctrl_modes="電動閥門(PLC+手動CS+分路CT/AS)"),
            CircuitInput("3.1", "蝶閥窨井排水泵", 1.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 36.45, "3K+225.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "含電極棒", ctrl_modes="排水泵(液位61F+手動CS+PLC)"),
            CircuitInput("3.2", "蝶閥窨井照明", 0.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 36.45, "3K+225.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "", ctrl_modes="一般照明(現場手動開關)"),
            CircuitInput("4.1", "減壓閥窨井排水泵", 1.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 41.45, "3K+230.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "含電極棒", ctrl_modes="排水泵(液位61F+手動CS+PLC)"),
            CircuitInput("4.2", "減壓閥窨井照明", 0.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 41.45, "3K+230.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "", ctrl_modes="一般照明(現場手動開關)"),
            CircuitInput("5.1", "可撓管窨井排水泵", 1.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 46.92, "3K+235.47", "ELCB", "300mA 0.1s", "XLPE", "PVC", "含電極棒", ctrl_modes="排水泵(液位61F+手動CS+PLC)"),
            CircuitInput("5.2", "可撓管窨井照明", 0.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 46.92, "3K+235.47", "ELCB", "300mA 0.1s", "XLPE", "PVC", "", ctrl_modes="一般照明(現場手動開關)"),
            CircuitInput("6", "監控站高燈", 0.12, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 10.0, "3K+188.55", "ELCB", "300mA 0.1s", "XLPE", "PVC", "時控/光控", ctrl_modes="高燈照明(時控T+光控LS+手動CS+SPD)"),
            CircuitInput("7", "220V盤內插座", 1.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", "", ctrl_modes="220V專用插座"),
            CircuitInput("8-1", "壓力計", 0.5, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 12.0, "3K+188.55", "ELCB", "300mA 0.1s", "CVV", "PVC", "TR 110V", is_control_sub=True, ctrl_modes="PLC監控信號(傳訊器/儀表)"),
            CircuitInput("8-2", "網路設備電源", 0.5, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", "", is_control_sub=True, ctrl_modes="無(一般動力/直接供電)"),
            CircuitInput("8-3", "110V盤內插座", 0.36, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", "", is_control_sub=True, ctrl_modes="110V插座"),
            CircuitInput("8-4", "PLC電源", 0.5, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", "", is_control_sub=True, ctrl_modes="PLC監控信號(傳訊器/儀表)"),
            CircuitInput("9", "電容器(SC)", 3.1, "kVA", 1, 220, "3φ-3W", 0.95, 0.0, 2.0, "3K+188.55", "NFB", "", "XLPE", "PVC", "5kVAR×2", ctrl_modes="電容器組(APFR自動功因投入)"),
            CircuitInput("10", "備用", 0, "kVA", 1, 220, "3φ-3W", breaker_type="SPARE", is_spare=True),
        ],
    )


def sample_building_project() -> ProjectInput:
    """Sample building SLD matching 南台中淨水廠建築單線圖.pdf (1P Main Panel + 1R Sub-Panel + 2P Sub-Panel + 2-circuit ATS)."""
    return ProjectInput(
        mode="building",
        subpanel_layout="same_sheet",
        title_block="nantai_arch",
        org_name="台灣自來水公司",
        project_name="南臺中淨水場新建工程",
        drawing_title="建築電氣單線系統圖(一)",
        drawing_no="AE1-04",
        panel_name="1P",
        meter_box_name="MOF/KWH",
        designer="設計單位",
        reviewer="黎明工程顧問",
        approver="核定主管",
        contractor="承攬廠商",
        subcontractor="黎明工程顧問股份有限公司",
        rev_date="115.03",
        system_voltage=380,
        system_phase="3φ-4W",
        pf_current=0.85,
        pf_target=0.95,
        sc_rated_voltage=440,
        has_generator=True,
        has_ats=True,
        has_ups=False,
        has_tr_110=True,
        feeder_distance_m=28.0,
        panel_mileage="1F 電氣室",
        circuits=[
            CircuitInput("1", "烘手機", 1.5, "kW", 1, 220, "1φ-2W", 0.90, 1.0, 18.0, "", "ELCB", "30mA 0.1s", "PVC", "PVC", "", ctrl_modes="電熱器/烘手機專用迴路([H])"),
            CircuitInput("2", "烘手機", 1.5, "kW", 1, 220, "1φ-2W", 0.90, 1.0, 22.0, "", "ELCB", "30mA 0.1s", "PVC", "PVC", "", ctrl_modes="電熱器/烘手機專用迴路([H])"),
            CircuitInput("3", "電梯分盤(1P1)", 4.0, "kW", 1, 380, "3φ-4W", 0.85, 1.0, 30.0, "", "NFB", "", "XLPE", "PVC", "警衛室", ctrl_modes="需用分電盤(動力分盤 PDP ⊠)"),
            CircuitInput("4", "空調分盤(2P)", 20.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 35.0, "", "NFB", "", "XLPE", "PVC", "管理棟", ctrl_modes="需用分電盤(動力分盤 PDP ⊠)", sub_panel_id="2P"),
            CircuitInput("5", "設備分盤(4P)", 28.0, "kW", 1, 380, "3φ-4W", 0.85, 1.0, 32.0, "", "NFB", "", "XLPE", "PVC", "管理棟", ctrl_modes="需用分電盤(動力分盤 PDP ⊠)"),
            CircuitInput("6", "照明分盤(1R)", 12.6, "kVA", 1, 380, "3φ-4W", 0.85, 1.0, 15.0, "", "NFB", "", "XLPE", "PVC", "380/110-190V", ctrl_modes="需用分電盤(照明分盤 LDP ◢)", sub_panel_id="1R"),
            CircuitInput("7", "消防泵(FP)", 10.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 28.0, "", "NFB", "", "FR", "RSG", "耐燃電纜", ctrl_modes="PLC遠端+現場手動(CS)"),
            CircuitInput("8", "電容器組(SC)", 22.38, "kVA", 1, 380, "3φ-4W", 0.95, 0.0, 3.0, "", "NFB", "", "XLPE", "PVC", "5kVAR@440V×6", ctrl_modes="電容器組(APFR自動功因投入)"),
            CircuitInput("9", "備用", 0, "kVA", 1, 380, "3φ-4W", breaker_type="SPARE", is_spare=True),
        ],
        sub_panels=[
            SubPanelInput(
                panel_id="1R",
                panel_title="管理棟照明分電盤 (1R)",
                panel_type="LDP",
                upstream_circuit_no="6",
                system_voltage=190,
                system_phase="3φ-4W",
                has_stepdown_tr=True,
                tr_primary_v=380,
                tr_secondary_spec="380/110-190V",
                feeder_distance_m=15.0,
                location="管理棟 1F",
                circuits=[
                    CircuitInput("1", "一般插座", 0.6, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 15.0, "", "ELCB", "30mA", "PVC", "PVC", "", ctrl_modes="110V插座"),
                    CircuitInput("2", "飲水機專插", 1.5, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 18.0, "", "ELCB", "30mA", "PVC", "PVC", "", ctrl_modes="電熱器/烘手機專用迴路([H])"),
                    CircuitInput("3", "咖啡機專插", 1.5, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 18.0, "", "ELCB", "30mA", "PVC", "PVC", "", ctrl_modes="110V插座"),
                    CircuitInput("4", "機房空調溫控", 1.2, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 20.0, "", "NFB", "", "PVC", "PVC", "", ctrl_modes="電磁接觸器(MC)+定時器(T)/溫控"),
                    CircuitInput("5", "弱電照明迴路", 1.8, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 22.0, "", "NFB", "", "PVC", "PVC", "", ctrl_modes="一般照明(現場手動開關)"),
                    CircuitInput("6", "2F照明分盤(2R)", 9.93, "kVA", 1, 190, "3φ-4W", 0.9, 1.0, 25.0, "", "NFB", "", "XLPE", "PVC", "", ctrl_modes="需用分電盤(照明分盤 LDP ◢)"),
                    CircuitInput("7", "備用", 0, "kVA", 1, 190, "3φ-4W", breaker_type="SPARE", is_spare=True),
                ],
            ),
            SubPanelInput(
                panel_id="2P",
                panel_title="管理棟空調動力分電盤 (2P)",
                panel_type="PDP",
                upstream_circuit_no="4",
                system_voltage=380,
                system_phase="3φ-4W",
                has_stepdown_tr=False,
                feeder_distance_m=35.0,
                location="管理棟 2F",
                circuits=[
                    CircuitInput("1", "冰水主機#1", 10.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 18.0, "", "NFB", "", "XLPE", "PVC", "", ctrl_modes="PLC遠端+現場手動(CS)"),
                    CircuitInput("2", "冰水主機#2", 10.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 20.0, "", "NFB", "", "XLPE", "PVC", "", ctrl_modes="PLC遠端+現場手動(CS)"),
                    CircuitInput("3", "空調箱送風機", 1.5, "kW", 2, 220, "1φ-2W", 0.85, 1.0, 22.0, "", "ELCB", "30mA", "PVC", "PVC", "", ctrl_modes="電磁接觸器(MC)+定時器(T)/溫控"),
                    CircuitInput("4", "備用", 0, "kVA", 1, 380, "3φ-4W", breaker_type="SPARE", is_spare=True),
                ],
            ),
        ],
    )
