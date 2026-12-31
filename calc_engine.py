"""Taiwan electrical SLD capacity calculation engine with Multi-Panel hierarchy, Auto-VD Cable Upsizing, and Custom Overrides."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple

STANDARD_AT = [15, 20, 30, 40, 50, 60, 75, 100, 125, 150, 175, 200, 225, 250, 300, 400, 500, 600, 800, 1000]
STANDARD_AF = [50, 100, 100, 100, 100, 100, 100, 100, 225, 225, 225, 225, 225, 250, 400, 400, 600, 600, 800, 1000]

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

CABLE_TABLE = [
    (18, "2.0", "2.0", 16, 16, 9.24, 0.16),
    (25, "3.5", "2.0", 20, 16, 5.20, 0.15),
    (36, "5.5", "3.5", 28, 22, 3.33, 0.14),
    (50, "8", "8", 41, 28, 2.31, 0.13),
    (68, "14", "8", 41, 28, 1.32, 0.12),
    (90, "22", "8", 41, 36, 0.84, 0.115),
    (115, "30", "14", 52, 36, 0.62, 0.11),
    (138, "38", "14", 52, 42, 0.49, 0.105),
    (165, "50", "14", 52, 42, 0.387, 0.10),
    (195, "60", "22", 65, 54, 0.312, 0.098),
    (235, "80", "22", 65, 54, 0.233, 0.095),
    (280, "100", "30", 80, 70, 0.183, 0.093),
    (325, "125", "38", 80, 70, 0.148, 0.091),
    (370, "150", "38", 100, 82, 0.124, 0.090),
    (440, "200", "50", 100, 82, 0.094, 0.088),
    (510, "250", "60", 100, 104, 0.075, 0.086),
]

BUSBAR_TABLE = [
    (100, "12mm×2mm×1"),
    (160, "20mm×3mm×1"),
    (250, "20mm×5mm×1"),
    (400, "30mm×5mm×1"),
    (630, "40mm×5mm×1"),
    (800, "50mm×5mm×1"),
    (1000, "60mm×6mm×1"),
]

SC_UNIT_OPTIONS = [2.5, 5, 10, 15, 20, 25, 30, 50]
STD_TR_KVA = [1, 2, 3, 5, 7.5, 10, 15, 20, 25, 30, 50, 75, 100, 150, 200, 300]
STD_UPS_KVA = [1, 1.5, 2, 2.4, 3, 5, 7.5, 10, 15, 20, 30]
STD_DG_KW = [10, 15, 20, 30, 45, 60, 75, 100, 125, 150, 200, 250, 300, 400, 500]
STD_CT_PRIMARY = [15, 20, 30, 40, 50, 75, 100, 150, 200, 250, 300, 400, 500, 600, 800, 1000]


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
    cable_type: str = "XLPE"
    conduit_type: str = "PVC"
    custom_cable_label: str = ""  # Optional user override for cable/conduit spec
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
    load_table_mode: str = "v1_aligned"  # "v1_aligned" (核定版直欄對齊格式) or "separate_page" (橫列明細表獨立A3頁)
    title_block: str = "v1_approved"
    org_name: str = "經濟部水利署北區水資源分署"
    project_name: str = "石門水庫至新竹聯通管 - 跨河放水段工程"
    drawing_title: str = "電力系統單線圖(LCP301)"
    drawing_no: str = "J-003"
    panel_name: str = "LCP301"
    meter_box_name: str = "WH301"
    show_wh_box: Optional[bool] = None  # None -> True for lcp, False for building
    wh_poles: int = 3
    wh_at: int = 0  # 0 -> auto sync main NFB AT
    wh_af: int = 0  # 0 -> auto sync main NFB AF
    wh_icu: str = "20kA"
    wh_meter_label: str = "WH"
    wh_inlet_spec: str = "φ80×2"
    wh_ground_spec: str = ""
    wh_cable_label: str = ""
    show_site_table: Optional[bool] = None  # None -> True for lcp, False for building
    site_table_rows: List[Dict[str, str]] = field(default_factory=list)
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
    auto_upsize_vd: bool = True
    panel_mileage: str = "3K+188.55"
    font_name: str = "Microsoft JhengHei"
    text_height_body: float = 2.0
    text_height_title: float = 4.0
    aux_lighting: bool = True
    aux_temp_humid: bool = True
    aux_indicator: bool = True
    aux_fan_heater: bool = True
    aux_ctrl_power: bool = True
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
    return 1000, 1000, "50kA"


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


def select_cable_with_vd(
    design_amp: float,
    actual_amp: float,
    voltage: int,
    phase: str,
    distance_m: float,
    pf: float = 0.85,
    vd_limit: float = 3.0,
    conduit_type: str = "PVC",
    auto_upsize: bool = True,
):
    """Select cable & conduit by ampacity, then automatically upsize wire & conduit if voltage drop exceeds vd_limit."""
    base_idx = len(CABLE_TABLE) - 1
    for i, row in enumerate(CABLE_TABLE):
        if row[0] >= design_amp:
            base_idx = i
            break

    idx = base_idx
    while True:
        _, cond, gnd, pvc_d, rsg_d, r_km, x_km = CABLE_TABLE[idx]
        vd = calc_voltage_drop_pct(actual_amp, voltage, phase, distance_m, r_km, x_km, pf)
        if not auto_upsize or vd <= vd_limit or idx >= len(CABLE_TABLE) - 1:
            cond_d = pvc_d if conduit_type.upper() == "PVC" else rsg_d
            return cond, gnd, cond_d, r_km, x_km, round(vd, 2), (idx > base_idx)
        idx += 1


def parse_custom_cable_impedance(custom_lbl: str) -> Optional[Tuple[str, float, float]]:
    """Extract wire mm² from a custom cable string so voltage drop recalculates accurately."""
    if not custom_lbl:
        return None
    # Remove E-ground and φ-conduit tokens before matching main conductor mm²
    cleaned = re.sub(r"E\s*\d+(?:\.\d+)?", "", custom_lbl, flags=re.IGNORECASE)
    cleaned = re.sub(r"[φΦ]\s*\d+", "", cleaned)
    cleaned = re.sub(r"\b[234]\s*[-/]?[1C]+\b", "", cleaned, flags=re.IGNORECASE)
    for _, cond, _, _, _, r_km, x_km in reversed(CABLE_TABLE):
        pat = rf"(?<![\d.]){re.escape(cond)}(?![\d.])"
        if cond == "2.0":
            pat = r"(?<![\d.])2(?:\.0)?(?![\d.])"
        if re.search(pat, cleaned):
            return cond, r_km, x_km
    return None


def select_busbar(amp: float) -> str:
    for max_a, spec in BUSBAR_TABLE:
        if max_a >= amp:
            return spec
    return "60mm×6mm×2"


def format_cable_label(phase: str, cable_type: str, cond: str, gnd: str, conduit_type: str, cond_d: int) -> str:
    cores = "4C" if "4W" in phase else ("3C" if is_three_phase(phase) else "2C")
    ct = cable_type.upper()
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
    auto_upsize_vd: bool = True,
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
                    "branch_ct_ratio": "15/5A",
                    "cable_mm2": "-",
                    "ground_mm2": "-",
                    "conduit_mm": 0,
                    "auto_cable_label": "備用 (SPARE)",
                    "cable_label": "備用 (SPARE)",
                    "vd_upsized": False,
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
            kw in c.description for kw in ("泵", "馬達", "蝶閥", "閥", "抽水", "風扇", "壓縮機")
        )
        af, at, icu = select_nfb(current_a * (1.35 if is_cap else 1.0), is_motor=is_motor)
        design_amp = max(current_a * (1.35 if is_cap else (1.25 if is_motor else 1.0)), float(at) * 0.8)
        cond, gnd, cond_d, r_km, x_km, vd_pct, vd_upsized = select_cable_with_vd(
            design_amp, current_a, c.voltage, c.phase, c.distance_m, c.pf, vd_limit_branch, c.conduit_type, auto_upsize_vd
        )
        auto_lbl = format_cable_label(c.phase, c.cable_type, cond, gnd, c.conduit_type, cond_d)
        custom_lbl = (c.custom_cable_label or "").strip()
        if custom_lbl:
            cable_lbl = custom_lbl
            parsed_imp = parse_custom_cable_impedance(custom_lbl)
            if parsed_imp:
                cond, cr, cx_imp = parsed_imp
                vd_pct = round(calc_voltage_drop_pct(current_a, c.voltage, c.phase, c.distance_m, cr, cx_imp, c.pf), 2)
        else:
            cable_lbl = auto_lbl

        vd_ok = vd_pct <= vd_limit_branch
        poles = 3 if is_three_phase(c.phase) else (1 if ("4W" in sys_phase and c.voltage <= 120) else 2)
        b_ct = int(round_std(max(current_a * 1.35, 15.0), STD_CT_PRIMARY))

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
                "branch_ct_ratio": f"{b_ct}/5A",
                "cable_mm2": cond,
                "ground_mm2": gnd,
                "conduit_mm": cond_d,
                "auto_cable_label": auto_lbl,
                "cable_label": cable_lbl,
                "vd_upsized": vd_upsized and not bool(custom_lbl),
                "vd_pct": vd_pct,
                "vd_ok": vd_ok,
            }
        )

    return results, phase_loads, total_connected_kva, total_demand_kva, sub_110_kva


def calculate_sub_panel(
    sp: SubPanelInput,
    vd_limit_branch: float = 3.0,
    vd_limit_feeder: float = 2.0,
    auto_upsize_vd: bool = True,
) -> Dict:
    rows, ph, conn_kva, dem_kva, _ = _calc_circuit_list(sp.circuits, sp.system_phase, vd_limit_branch, auto_upsize_vd)
    conn_kva = round(conn_kva, 2)
    dem_kva = round(dem_kva, 2)
    main_amp = round(calc_current_a(dem_kva, sp.system_voltage, sp.system_phase), 2)
    af, at, icu = select_nfb(main_amp, False)
    up_v = sp.tr_primary_v if sp.has_stepdown_tr else sp.system_voltage
    up_amp = round(calc_current_a(dem_kva, up_v, sp.system_phase), 2)
    cond, gnd, cond_d, _, _, vd_pct, vd_up = select_cable_with_vd(
        max(up_amp * 1.15, 20.0), up_amp, up_v, sp.system_phase, sp.feeder_distance_m, 0.85, vd_limit_feeder, "PVC", auto_upsize_vd
    )
    bus_spec = select_busbar(at)
    vals = [ph["A"], ph["B"], ph["C"]]
    avg = sum(vals) / 3.0 if sum(vals) > 0 else 1.0
    imb = round((max(abs(v - avg) for v in vals) / avg) * 100.0, 2)
    tr_kva = round_std(max(dem_kva * 1.2, 10.0), STD_TR_KVA) if sp.has_stepdown_tr else 0
    cores = "4-1C" if "4W" in sp.system_phase else "3-1C"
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
            "feeder_cable_label": f"({cores} XLPE {cond}, E{gnd}) PVC φ{cond_d}",
            "feeder_vd_pct": vd_pct,
            "feeder_vd_ok": vd_pct <= vd_limit_feeder,
            "feeder_vd_upsized": vd_up,
            "phase_a_kva": ph["A"],
            "phase_b_kva": ph["B"],
            "phase_c_kva": ph["C"],
            "imbalance_pct": imb,
        },
    }


def calculate_project(project: ProjectInput) -> dict:
    sub_results: List[Dict] = []
    sub_map: Dict[str, Dict] = {}
    for sp in project.sub_panels:
        sr = calculate_sub_panel(sp, project.vd_limit_branch, project.vd_limit_feeder, project.auto_upsize_vd)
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
        synced_circuits, project.system_phase, project.vd_limit_branch, project.auto_upsize_vd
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
    ks_amp = 100 if main_at <= 100 else int(round_std(main_at, [100, 150, 200, 300, 400, 600, 800]))
    ct_primary = int(round_std(max(main_current_a * 1.25, float(main_at)), STD_CT_PRIMARY))
    main_cond, main_gnd, main_cond_d, _, _, main_vd_pct, main_vd_upsized = select_cable_with_vd(
        max(main_current_a * 1.1, main_at),
        main_current_a,
        project.system_voltage,
        project.system_phase,
        project.feeder_distance_m,
        project.pf_current,
        project.vd_limit_feeder,
        "PVC",
        project.auto_upsize_vd,
    )
    emg_cond, emg_gnd, emg_cond_d, _, _, _, _ = select_cable_with_vd(
        max(main_current_a * 1.1, main_at),
        main_current_a,
        project.system_voltage,
        project.system_phase,
        project.feeder_distance_m,
        project.pf_current,
        project.vd_limit_feeder,
        "RSG",
        project.auto_upsize_vd,
    )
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
    main_cable_lbl = f"({cores_str} XLPE {main_cond}, E{main_gnd}) φ{main_cond_d}"

    show_wh = project.show_wh_box if project.show_wh_box is not None else (project.mode == "lcp")
    show_site = project.show_site_table if project.show_site_table is not None else (project.mode == "lcp")
    site_rows = project.site_table_rows or [
        {
            "mileage": r.get("mileage") or project.panel_mileage,
            "equipment": r["description"][:7],
            "distance_m": f"{r['distance_m']:.1f}",
            "vd_or_note": f"{r['vd_pct']:.2f}%",
        }
        for r in results
        if not r["is_spare"]
    ][:6]

    proj_dict = asdict(project)
    proj_dict["show_wh_box"] = show_wh
    proj_dict["show_site_table"] = show_site
    proj_dict["site_table_rows"] = site_rows

    return {
        "project": proj_dict,
        "circuits": results,
        "sub_panels": sub_results,
        "summary": {
            "total_connected_kva": total_connected_kva,
            "total_demand_kva": total_demand_kva,
            "main_current_a": main_current_a,
            "main_nfb_af": main_af,
            "main_nfb_at": main_at,
            "main_nfb_icu": main_icu,
            "wh_poles": project.wh_poles or (3 if "3W" in project.system_phase else 4),
            "wh_at": project.wh_at or main_at,
            "wh_af": project.wh_af or main_af,
            "wh_icu": project.wh_icu or "20kA",
            "wh_meter_label": project.wh_meter_label or "WH",
            "wh_inlet_spec": project.wh_inlet_spec or "φ80×2",
            "wh_ground_spec": project.wh_ground_spec or f"E{main_gnd}(R<10Ω)",
            "wh_cable_label": project.wh_cable_label or main_cable_lbl,
            "ats_poles": 3 if "3W" in project.system_phase else 4,
            "ks_amp": ks_amp,
            "ct_ratio": f"{ct_primary}/5A",
            "tr_nfb_at": tr_nfb_at,
            "main_cable_mm2": main_cond,
            "main_ground_mm2": main_gnd,
            "main_conduit_mm": main_cond_d,
            "main_cable_label": main_cable_lbl,
            "emg_cable_label": f"({cores_str} FR {emg_cond}, E{emg_gnd}) RSG φ{emg_cond_d}",
            "main_vd_pct": main_vd_pct,
            "main_vd_ok": main_vd_pct <= project.vd_limit_feeder,
            "main_vd_upsized": main_vd_upsized,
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
        load_table_mode="v1_aligned",
        title_block="v1_approved",
        org_name="經濟部水利署北區水資源分署",
        project_name="石門水庫至新竹聯通管 - 跨河放水段工程",
        drawing_title="電力系統單線圖(LCP301)",
        drawing_no="J-003",
        panel_name="LCP301",
        meter_box_name="WH301",
        show_wh_box=True,
        show_site_table=True,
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
            CircuitInput("1", "電動蝶閥", 3.5, "kW", 1, 220, "3φ-3W", 0.85, 1.0, 36.45, "3K+225.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", remark="屬機械設備", ctrl_modes="電動閥門(PLC+手動CS+分路CT/AS)"),
            CircuitInput("2", "減壓閥", 3.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 41.45, "3K+230.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", remark="屬機械設備", ctrl_modes="電動閥門(PLC+手動CS+分路CT/AS)"),
            CircuitInput("3.1", "蝶閥窨井排水泵", 1.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 36.45, "3K+225.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", remark="含電極棒", ctrl_modes="排水泵(液位61F+手動CS+PLC)"),
            CircuitInput("3.2", "蝶閥窨井照明", 0.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 36.45, "3K+225.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", remark="", ctrl_modes="一般照明(現場手動開關)"),
            CircuitInput("4.1", "減壓閥窨井排水泵", 1.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 41.45, "3K+230.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", remark="含電極棒", ctrl_modes="排水泵(液位61F+手動CS+PLC)"),
            CircuitInput("4.2", "減壓閥窨井照明", 0.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 41.45, "3K+230.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", remark="", ctrl_modes="一般照明(現場手動開關)"),
            CircuitInput("5.1", "可撓管窨井排水泵", 1.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 46.92, "3K+235.47", "ELCB", "300mA 0.1s", "XLPE", "PVC", remark="含電極棒", ctrl_modes="排水泵(液位61F+手動CS+PLC)"),
            CircuitInput("5.2", "可撓管窨井照明", 0.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 46.92, "3K+235.47", "ELCB", "300mA 0.1s", "XLPE", "PVC", remark="", ctrl_modes="一般照明(現場手動開關)"),
            CircuitInput("6", "監控站高燈", 0.12, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 10.0, "3K+188.55", "ELCB", "300mA 0.1s", "XLPE", "PVC", remark="時控/光控", ctrl_modes="高燈照明(時控T+光控LS+手動CS+SPD)"),
            CircuitInput("7", "220V盤內插座", 1.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", remark="", ctrl_modes="220V專用插座"),
            CircuitInput("8-1", "壓力計", 0.5, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 12.0, "3K+188.55", "ELCB", "300mA 0.1s", "CVV", "PVC", remark="TR 110V", is_control_sub=True, ctrl_modes="PLC監控信號(傳訊器/儀表)"),
            CircuitInput("8-2", "網路設備電源", 0.5, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", remark="", is_control_sub=True, ctrl_modes="無(一般動力/直接供電)"),
            CircuitInput("8-3", "110V盤內插座", 0.36, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", remark="", is_control_sub=True, ctrl_modes="110V插座"),
            CircuitInput("8-4", "PLC電源", 0.5, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", remark="", is_control_sub=True, ctrl_modes="PLC監控信號(傳訊器/儀表)"),
            CircuitInput("9", "電容器(SC)", 3.1, "kVA", 1, 220, "3φ-3W", 0.95, 0.0, 2.0, "3K+188.55", "NFB", "", "XLPE", "PVC", remark="5kVAR×2", ctrl_modes="電容器組(APFR自動功因投入)"),
            CircuitInput("10", "備用", 0, "kVA", 1, 220, "3φ-3W", breaker_type="SPARE", is_spare=True),
        ],
    )


def sample_building_project() -> ProjectInput:
    """Sample building SLD matching 南台中淨水廠建築單線圖.pdf (1P Main Panel + 1R Sub-Panel + 2P Sub-Panel + 2-circuit ATS)."""
    return ProjectInput(
        mode="building",
        subpanel_layout="same_sheet",
        load_table_mode="v1_aligned",
        title_block="nantai_arch",
        org_name="台灣自來水公司",
        project_name="南臺中淨水場新建工程",
        drawing_title="建築電氣單線系統圖(一)",
        drawing_no="AE1-04",
        panel_name="1P",
        meter_box_name="MOF/KWH",
        show_wh_box=False,
        show_site_table=False,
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
            CircuitInput("1", "烘手機", 1.5, "kW", 1, 220, "1φ-2W", 0.90, 1.0, 18.0, "", "ELCB", "30mA 0.1s", "PVC", "PVC", remark="", ctrl_modes="電熱器/烘手機專用迴路([H])"),
            CircuitInput("2", "烘手機", 1.5, "kW", 1, 220, "1φ-2W", 0.90, 1.0, 22.0, "", "ELCB", "30mA 0.1s", "PVC", "PVC", remark="", ctrl_modes="電熱器/烘手機專用迴路([H])"),
            CircuitInput("3", "電梯分盤(1P1)", 4.0, "kW", 1, 380, "3φ-4W", 0.85, 1.0, 30.0, "", "NFB", "", "XLPE", "PVC", remark="警衛室", ctrl_modes="需用分電盤(動力分盤 PDP ⊠)"),
            CircuitInput("4", "空調分盤(2P)", 20.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 35.0, "", "NFB", "", "XLPE", "PVC", remark="管理棟", ctrl_modes="需用分電盤(動力分盤 PDP ⊠)", sub_panel_id="2P"),
            CircuitInput("5", "設備分盤(4P)", 28.0, "kW", 1, 380, "3φ-4W", 0.85, 1.0, 32.0, "", "NFB", "", "XLPE", "PVC", remark="管理棟", ctrl_modes="需用分電盤(動力分盤 PDP ⊠)"),
            CircuitInput("6", "照明分盤(1R)", 12.6, "kVA", 1, 380, "3φ-4W", 0.85, 1.0, 15.0, "", "NFB", "", "XLPE", "PVC", remark="380/110-190V", ctrl_modes="需用分電盤(照明分盤 LDP ◢)", sub_panel_id="1R"),
            CircuitInput("7", "消防泵(FP)", 10.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 28.0, "", "NFB", "", "FR", "RSG", remark="耐燃電纜", ctrl_modes="PLC遠端+現場手動(CS)"),
            CircuitInput("8", "電容器組(SC)", 22.38, "kVA", 1, 380, "3φ-4W", 0.95, 0.0, 3.0, "", "NFB", "", "XLPE", "PVC", remark="5kVAR@440V×6", ctrl_modes="電容器組(APFR自動功因投入)"),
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
                    CircuitInput("1", "一般插座", 0.6, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 15.0, "", "ELCB", "30mA", "PVC", "PVC", remark="", ctrl_modes="110V插座"),
                    CircuitInput("2", "飲水機專插", 1.5, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 18.0, "", "ELCB", "30mA", "PVC", "PVC", remark="", ctrl_modes="電熱器/烘手機專用迴路([H])"),
                    CircuitInput("3", "咖啡機專插", 1.5, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 18.0, "", "ELCB", "30mA", "PVC", "PVC", remark="", ctrl_modes="110V插座"),
                    CircuitInput("4", "機房空調溫控", 1.2, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 20.0, "", "NFB", "", "PVC", "PVC", remark="", ctrl_modes="電磁接觸器(MC)+定時器(T)/溫控"),
                    CircuitInput("5", "弱電照明迴路", 1.8, "kVA", 1, 110, "1φ-2W", 0.9, 1.0, 22.0, "", "NFB", "", "PVC", "PVC", remark="", ctrl_modes="一般照明(現場手動開關)"),
                    CircuitInput("6", "2F照明分盤(2R)", 9.93, "kVA", 1, 190, "3φ-4W", 0.9, 1.0, 25.0, "", "NFB", "", "XLPE", "PVC", remark="", ctrl_modes="需用分電盤(照明分盤 LDP ◢)"),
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
                    CircuitInput("1", "冰水主機#1", 10.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 18.0, "", "NFB", "", "XLPE", "PVC", remark="", ctrl_modes="PLC遠端+現場手動(CS)"),
                    CircuitInput("2", "冰水主機#2", 10.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 20.0, "", "NFB", "", "XLPE", "PVC", remark="", ctrl_modes="PLC遠端+現場手動(CS)"),
                    CircuitInput("3", "空調箱送風機", 1.5, "kW", 2, 220, "1φ-2W", 0.85, 1.0, 22.0, "", "ELCB", "30mA", "PVC", "PVC", remark="", ctrl_modes="電磁接觸器(MC)+定時器(T)/溫控"),
                    CircuitInput("4", "備用", 0, "kVA", 1, 380, "3φ-4W", breaker_type="SPARE", is_spare=True),
                ],
            ),
        ],
    )
