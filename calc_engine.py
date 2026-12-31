"""Taiwan electrical SLD capacity calculation engine & NL parser (with 16401-EE & J-003-008 DWG rules)."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from typing import List, Tuple

STANDARD_AT = [15, 20, 30, 40, 50, 60, 75, 100, 125, 150, 175, 200, 225, 250, 300, 400, 500, 600, 800, 1000]
STANDARD_AF = [50, 100, 100, 100, 100, 100, 100, 100, 225, 225, 225, 225, 225, 250, 400, 400, 600, 600, 800, 1000]

# Standard Chinese control options (matching J-003-008_電力系統單線圖.dwg composite blocks)
CTRL_OPTIONS = [
    "無(一般迴路/分盤/備用)",
    "電動閥門(PLC+手動CS+分路CT/AS)",
    "排水泵(液位61F+手動CS+PLC)",
    "高燈照明(時控T+光控LS+手動CS+SPD)",
    "一般照明(現場手動控制)",
    "220V專用插座",
    "110V插座",
    "PLC遠端+現場手動(CS)",
    "PLC監控信號(傳訊器/儀表)",
    "時控(T)+手動(CS)",
    "光控(LS)+手動(CS)",
    "現場手動控制(CS)",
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
    remark: str = ""
    forced_phase: str = ""
    is_spare: bool = False
    is_control_sub: bool = False
    ctrl_modes: str = "無(一般迴路/分盤/備用)"


@dataclass
class ProjectInput:
    mode: str = "lcp"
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
    use_tr_max_for_sub: bool = False  # DWG Rev-2 option: count 110V sub-bus using full TR kVA
    tr_secondary_v: int = 110
    feeder_distance_m: float = 35.0
    vd_limit_feeder: float = 2.0
    vd_limit_branch: float = 3.0
    panel_mileage: str = "3K+188.55"
    font_name: str = "Microsoft JhengHei"
    text_height_body: float = 2.0
    text_height_title: float = 4.0
    # 16401-EE auxiliary primary branch (upper-right)
    aux_lighting: bool = True
    aux_temp_humid: bool = True
    aux_indicator: bool = True
    aux_fan_heater: bool = True
    aux_ctrl_power: bool = True
    # Project-level default control modes
    ctrl_plc: bool = True
    ctrl_manual: bool = True
    ctrl_timer: bool = False
    ctrl_light: bool = False
    ctrl_level: bool = False
    circuits: List[CircuitInput] = field(default_factory=list)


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


def select_cable(design_amp: float, cable_type: str = "XLPE", conduit_type: str = "PVC"):
    for max_a, cond, gnd, pvc_d, rsg_d, r_km, x_km in CABLE_TABLE:
        if max_a >= design_amp:
            cond_d = pvc_d if conduit_type.upper() == "PVC" else rsg_d
            return cond, gnd, cond_d, r_km, x_km
    last = CABLE_TABLE[-1]
    return last[1], last[2], (last[3] if conduit_type.upper() == "PVC" else last[4]), last[5], last[6]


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
    if "PLC" in s and "手動" in s:
        return 6
    if any(k in s for k in ("PLC", "手動", "時控", "光控", "APFR")):
        return 4
    return 2


def infer_chinese_ctrl(name: str, voltage: int = 220, is_spare: bool = False) -> str:
    if is_spare:
        return "無(一般迴路/分盤/備用)"
    if any(k in name for k in ("蝶閥", "減壓閥", "控制閥", "電動閥")):
        return "電動閥門(PLC+手動CS+分路CT/AS)"
    if "排水泵" in name or "抽水" in name or "污水" in name:
        return "排水泵(液位61F+手動CS+PLC)"
    if "高燈" in name or "路燈" in name:
        return "高燈照明(時控T+光控LS+手動CS+SPD)"
    if "插座" in name:
        return "110V插座" if voltage == 110 or "110" in name else "220V專用插座"
    if "照明" in name or "燈" in name:
        return "一般照明(現場手動控制)"
    if any(k in name for k in ("壓力計", "流量計", "水量計", "傳訊", "PLC")):
        return "PLC監控信號(傳訊器/儀表)"
    if "電容" in name or "SC" in name.upper():
        return "電容器組(APFR自動功因投入)"
    return "無(一般迴路/分盤/備用)"


def calculate_project(project: ProjectInput) -> dict:
    results = []
    phase_loads = {"A": 0.0, "B": 0.0, "C": 0.0}
    total_connected_kva = 0.0
    total_demand_kva = 0.0
    sub_110_kva = 0.0

    for c in project.circuits:
        cm = c.ctrl_modes if c.ctrl_modes else infer_chinese_ctrl(c.description, c.voltage, c.is_spare)
        if c.is_spare or c.power_value <= 0:
            poles = 3 if is_three_phase(c.phase) else (2 if c.voltage >= 110 else 1)
            results.append(
                {
                    **asdict(c),
                    "ctrl_modes": "無(一般迴路/分盤/備用)",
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
                    "vd_pct": 0.0,
                    "vd_ok": True,
                }
            )
            continue

        unit_kva = convert_to_kva(c.power_value, c.power_unit, c.pf)
        kva = round(unit_kva * c.qty, 3)
        demand_kva = round(kva * c.df, 3)
        current_a = round(calc_current_a(kva, c.voltage, c.phase), 2)
        total_connected_kva += kva
        total_demand_kva += demand_kva
        if c.voltage == 110 or c.is_control_sub:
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
                ptag = "AN" if "4W" in project.system_phase else "AB"
            elif target == "B":
                lb = kva
                ptag = "BN" if "4W" in project.system_phase else "BC"
            else:
                lc = kva
                ptag = "CN" if "4W" in project.system_phase else "CA"

        phase_loads["A"] = round(phase_loads["A"] + la, 3)
        phase_loads["B"] = round(phase_loads["B"] + lb, 3)
        phase_loads["C"] = round(phase_loads["C"] + lc, 3)

        is_motor = c.power_unit.strip().lower() == "hp" or any(
            kw in c.description for kw in ("泵", "馬達", "蝶閥", "閥", "抽水", "風扇", "壓縮機")
        )
        af, at, icu = select_nfb(current_a, is_motor=is_motor)
        design_amp = max(current_a * (1.25 if is_motor else 1.0), float(at) * 0.8)
        cond, gnd, cond_d, r_km, x_km = select_cable(design_amp, c.cable_type, c.conduit_type)
        vd_pct = round(calc_voltage_drop_pct(current_a, c.voltage, c.phase, c.distance_m, r_km, x_km, c.pf), 2)
        vd_ok = vd_pct <= project.vd_limit_branch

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
                "nfb_poles": 3 if is_three_phase(c.phase) else 2,
                "nfb_af": af,
                "nfb_at": at,
                "nfb_icu": icu,
                "cable_mm2": cond,
                "ground_mm2": gnd,
                "conduit_mm": cond_d,
                "cable_label": format_cable_label(c.phase, c.cable_type, cond, gnd, c.conduit_type, cond_d),
                "vd_pct": vd_pct,
                "vd_ok": vd_ok,
            }
        )

    tr_kva = round_std(max(sub_110_kva * 1.25, 3.0), STD_TR_KVA) if (project.has_tr_110 and sub_110_kva > 0) else (3.0 if project.has_tr_110 else 0.0)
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
    main_cond, main_gnd, main_cond_d, main_r, main_x = select_cable(max(main_current_a * 1.1, main_at), "XLPE", "PVC")
    main_vd_pct = round(
        calc_voltage_drop_pct(
            main_current_a, project.system_voltage, project.system_phase, project.feeder_distance_m, main_r, main_x, project.pf_current
        ),
        2,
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
    dg_kw = round_std(max(dg_req_kw, 10.0), STD_DG_KW) if project.has_generator else 0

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

    return {
        "project": asdict(project),
        "circuits": results,
        "summary": {
            "total_connected_kva": total_connected_kva,
            "total_demand_kva": total_demand_kva,
            "main_current_a": main_current_a,
            "main_nfb_af": main_af,
            "main_nfb_at": main_at,
            "main_nfb_icu": main_icu,
            "ks_amp": ks_amp,
            "ct_ratio": f"{ct_primary}/5A",
            "tr_nfb_at": tr_nfb_at,
            "main_cable_mm2": main_cond,
            "main_ground_mm2": main_gnd,
            "main_conduit_mm": main_cond_d,
            "main_cable_label": f"(3-1C XLPE {main_cond}, E{main_gnd}) φ{main_cond_d}"
            if "3W" in project.system_phase
            else f"(4-1C XLPE {main_cond}, E{main_gnd}) φ{main_cond_d}",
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
            "spec_ground_busbar": "50mm×6mm 鍍銀銅排 (接 38~100mm² 綠色PVC地線)",
            "spec_door_ground": "≥22mm² 軟銅帶接地線",
            "spec_ctrl_wire": "600V SIS 灰 ≥2.0mm² (PT≥3.5mm² / CT≥5.5mm²)",
            "spec_phase_colors": "R紅 / S黑 / T藍 / N白",
            "spec_enclosure": "SUS 316 (板2.0mm/架3.0mm/塗裝60μm)",
        },
    }


def parse_natural_language(text: str) -> List[CircuitInput]:
    items: List[CircuitInput] = []
    tokens = [t.strip() for t in re.split(r"[，,；;\n、]+", text) if t.strip()]
    idx = 1
    for raw in tokens:
        if any(k in raw.upper() for k in ("備用", "SPARE")):
            items.append(CircuitInput(str(idx), "備用", 0, "kVA", breaker_type="SPARE", is_spare=True))
            idx += 1
            continue
        pm = re.search(r"(\d+(?:\.\d+)?)\s*(kVA|kW|HP)", raw, re.IGNORECASE)
        if not pm:
            continue
        val = float(pm.group(1))
        u_raw = pm.group(2).lower()
        unit = "kW" if u_raw == "kw" else ("HP" if u_raw == "hp" else "kVA")
        qm = re.search(r"[×xX*]\s*(\d+)", raw)
        qty = int(qm.group(1)) if qm else 1
        dm = re.search(r"(\d+(?:\.\d+)?)\s*m\b", raw, re.IGNORECASE)
        dist = float(dm.group(1)) if dm else 20.0
        name = re.sub(r"[×xX*]\s*\d+", "", raw.replace(pm.group(0), ""))
        name = re.sub(r"\d+(?:\.\d+)?\s*m\b", "", name, flags=re.IGNORECASE).strip(" ：:") or f"設備{idx}"
        is_110 = any(k in raw.upper() for k in ("110", "PLC", "網路", "壓力計"))
        is_3p = any(k in name for k in ("蝶閥", "減壓閥", "泵", "馬達")) or unit == "HP" or (unit == "kW" and val >= 2.2)
        voltage = 110 if is_110 else 220
        phase = "1φ-2W" if (is_110 or not is_3p) else "3φ-3W"
        items.append(
            CircuitInput(
                circuit_no=str(idx),
                description=name,
                power_value=val,
                power_unit=unit,
                qty=qty,
                voltage=voltage,
                phase=phase,
                distance_m=dist,
                is_control_sub=is_110,
                breaker_type="ELCB" if any(k in name for k in ("泵", "閥", "照明", "燈", "插座")) else "NFB",
                ctrl_modes=infer_chinese_ctrl(name, voltage, False),
            )
        )
        idx += 1
    return items


def sample_lcp_project() -> ProjectInput:
    """Sample remote monitoring station matching J-003-008_電力系統單線圖.dwg (LCP301 / CB8)."""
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
            CircuitInput("3.1", "蝶閥窨井排水泵", 1.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 36.45, "3K+225.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "含電極棒、控制信號", ctrl_modes="排水泵(液位61F+手動CS+PLC)"),
            CircuitInput("3.2", "蝶閥窨井照明", 0.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 36.45, "3K+225.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "", ctrl_modes="一般照明(現場手動控制)"),
            CircuitInput("4.1", "減壓閥窨井排水泵", 1.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 41.45, "3K+230.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "含電極棒、控制信號", ctrl_modes="排水泵(液位61F+手動CS+PLC)"),
            CircuitInput("4.2", "減壓閥窨井照明", 0.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 41.45, "3K+230.00", "ELCB", "300mA 0.1s", "XLPE", "PVC", "", ctrl_modes="一般照明(現場手動控制)"),
            CircuitInput("5.1", "可撓管窨井排水泵", 1.0, "HP", 1, 220, "3φ-3W", 0.85, 1.0, 46.92, "3K+235.47", "ELCB", "300mA 0.1s", "XLPE", "PVC", "含電極棒、控制信號", ctrl_modes="排水泵(液位61F+手動CS+PLC)"),
            CircuitInput("5.2", "可撓管窨井照明", 0.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 46.92, "3K+235.47", "ELCB", "300mA 0.1s", "XLPE", "PVC", "", ctrl_modes="一般照明(現場手動控制)"),
            CircuitInput("6", "監控站高燈", 0.12, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 10.0, "3K+188.55", "ELCB", "300mA 0.1s", "XLPE", "PVC", "時控/光控", ctrl_modes="高燈照明(時控T+光控LS+手動CS+SPD)"),
            CircuitInput("7", "220V盤內插座", 1.5, "kVA", 1, 220, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", "", ctrl_modes="220V專用插座"),
            CircuitInput("8-1", "壓力計", 0.5, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 12.0, "3K+188.55", "ELCB", "300mA 0.1s", "CVV", "PVC", "TR 110V", is_control_sub=True, ctrl_modes="PLC監控信號(傳訊器/儀表)"),
            CircuitInput("8-2", "網路設備電源", 0.5, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", "含管制門", is_control_sub=True, ctrl_modes="無(一般迴路/分盤/備用)"),
            CircuitInput("8-3", "110V盤內插座", 0.36, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", "", is_control_sub=True, ctrl_modes="110V插座"),
            CircuitInput("8-4", "PLC電源", 0.5, "kVA", 1, 110, "1φ-2W", 0.90, 1.0, 2.0, "3K+188.55", "NFB", "", "PVC", "PVC", "經UPS供電", is_control_sub=True, ctrl_modes="PLC監控信號(傳訊器/儀表)"),
            CircuitInput("9", "電容器(SC)", 3.1, "kVA", 1, 220, "3φ-3W", 0.95, 0.0, 2.0, "3K+188.55", "NFB", "", "XLPE", "PVC", "5kVAR@280V×2", ctrl_modes="電容器組(APFR自動功因投入)"),
            CircuitInput("10", "備用", 0, "kVA", 1, 220, "3φ-3W", breaker_type="SPARE", is_spare=True),
        ],
    )


def sample_building_project() -> ProjectInput:
    return ProjectInput(
        mode="building",
        title_block="nantai_arch",
        org_name="台灣自來水公司",
        project_name="南臺中淨水場新建工程",
        drawing_title="建築電氣單線系統圖(一)",
        drawing_no="AE1-04",
        panel_name="1P",
        meter_box_name="MOF/FATS",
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
        has_generator=False,
        has_ats=True,
        has_ups=False,
        has_tr_110=True,
        feeder_distance_m=28.0,
        panel_mileage="1F 電氣室",
        circuits=[
            CircuitInput("1", "烘手機", 1.5, "kW", 1, 220, "1φ-2W", 0.90, 1.0, 18.0, "", "ELCB", "30mA 0.1s", "PVC", "PVC", "", ctrl_modes="現場手動控制(CS)"),
            CircuitInput("2", "烘手機", 1.5, "kW", 1, 220, "1φ-2W", 0.90, 1.0, 22.0, "", "ELCB", "30mA 0.1s", "PVC", "PVC", "", ctrl_modes="現場手動控制(CS)"),
            CircuitInput("3", "烘手機", 1.5, "kW", 1, 220, "1φ-2W", 0.90, 1.0, 25.0, "", "ELCB", "30mA 0.1s", "PVC", "PVC", "", ctrl_modes="現場手動控制(CS)"),
            CircuitInput("4", "電梯(1P1)", 4.0, "kW", 1, 380, "3φ-4W", 0.85, 1.0, 30.0, "", "NFB", "", "XLPE", "PVC", "動力分盤", ctrl_modes="無(一般迴路/分盤/備用)"),
            CircuitInput("5", "冰水機(2P)", 20.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 35.0, "", "NFB", "", "XLPE", "PVC", "空調分盤", ctrl_modes="PLC遠端+現場手動(CS)"),
            CircuitInput("6", "空調分盤(3P)", 10.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 26.0, "", "NFB", "", "XLPE", "PVC", "", ctrl_modes="時控(T)+手動(CS)"),
            CircuitInput("7", "設備分盤(4P)", 28.0, "kW", 1, 380, "3φ-4W", 0.85, 1.0, 32.0, "", "NFB", "", "XLPE", "PVC", "", ctrl_modes="無(一般迴路/分盤/備用)"),
            CircuitInput("8", "照明變壓器(1R)", 50.0, "kVA", 1, 380, "3φ-4W", 0.85, 0.85, 15.0, "", "NFB", "", "XLPE", "PVC", "380/110-190V", ctrl_modes="時控(T)+手動(CS)"),
            CircuitInput("9", "消防泵(FP)", 10.0, "HP", 1, 380, "3φ-4W", 0.85, 1.0, 28.0, "", "NFB", "", "FR", "RSG", "耐燃電纜", ctrl_modes="PLC遠端+現場手動(CS)"),
            CircuitInput("10", "備用", 0, "kVA", 1, 380, "3φ-4W", breaker_type="SPARE", is_spare=True),
        ],
    )
