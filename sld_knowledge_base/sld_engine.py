#!/usr/bin/env python3
"""
單線圖與 AutoCAD 圖檔 AI 結構化程式引擎 (SLDKnowledgeDB)

整合雲端資料夾「單線圖自動生成工具參考資料」全部 11 份工程圖檔（1 份 AutoCAD R2018 DWG + 10 份單線圖 PDF，共 180 頁圖面/視埠）：
1. cad_dwg_J003_008.json       — 巨廷工程顧問《石門水庫至新竹聯通管》J-003-008.dwg + 第一版核定版.pdf (28圖層、39圖塊幾何、16組單線圖分區)
2. sld_nantai_water_plant.json — 黎明工程顧問《南臺中淨水場新建工程》AE1-04~06 (15面建築配電盤、156條分路)
3. sld_niaozuitan_lake.json    — 中興工程顧問《烏溪鳥嘴潭人工湖工程》36頁完整圖集 (53圖例、44面單線圖盤、41面負載與壓降分析表)
4. sld_hydro_plants_01_07.json — 南寧工程《台電小水力發電第一期：石圳聯通管與集集南岸6站》7冊共125頁 (226符號/ANSI電驛、11.4kV/6.6kV併網發電、交直流/UPS/昇位圖)

核心能力：
- 跨四大工程顧問公司（巨廷、黎明、中興、南寧）統一配電盤與分路 Python 物件模型 (NormalizedPanel / NormalizedCircuit)
- 台灣工程 CAD 管線標示萬用語法解析器 (parse_taiwan_cable_notation)
- 真實 AutoCAD 圖塊向量幾何一鍵注入 ezdxf (register_authentic_dwg_blocks)
- 電源上下游拓樸樹 (DAG) 自動推導 (get_power_tree)
- 無縫對接 sld-cad-tool 計算與出圖引擎 (to_calc_engine_project -> calc_engine / dxf_generator)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

KB_DIR = Path(__file__).resolve().parent
REPO_ROOT = KB_DIR.parent


# ==============================================================================
# 1. 台灣四大工程顧問 CAD 電纜與導管標示萬用語法解析器
# ==============================================================================

@dataclass
class ParsedCableConduit:
    raw: str
    voltage_class: str = "600V"          # "600V", "15kV", "25kV", "control/signal"
    cable_type: str = ""                 # "XLPE" (CV), "FR", "PVC" (IV), "VV", "CVV", "CVV-SB"
    parallel_sets: int = 1               # 並聯組數 (如 2-4/C 或 8-1/C 換算)
    cores_or_wires: int = 0              # 芯數或條數 (如 3, 4, 16)
    is_single_core_bundle: bool = False  # True 如 3-1C 或 1CX4
    phase_size_mm2: Optional[float] = None
    neutral_size_mm2: Optional[float] = None
    ground_size_mm2: Optional[float] = None
    conduit_type: str = ""               # "PVC", "EMT", "RSG", "SS" (不銹鋼)
    conduit_size_mm: Optional[int] = None
    conduit_count: int = 1


def parse_taiwan_cable_notation(spec: str) -> ParsedCableConduit:
    """
    解析台灣工程單線圖常見的四大顧問公司管線標示語法：
    - 巨廷格式: `(3-1C XLPE 30mm²,E14mm²)∮52`、`3/C 3.5mm² XLPE(1E),∮28`、`(16C CVV 2.0mm²,2C CVV-SB 2.0mm²),∮41`
    - 黎明格式: `XLPE250 1CX4 E50 (100P)`、`5.5X2 (16P) E2.0`、`FR CABLE 5.5X4 (E39) E5.5`、`150X4 (80P) E14`
    - 中興格式: `4/C 30SQ XLPE, 1-8SQ(E), 80φ`、`4-1/C 150SQ XLPE, 1-30SQ(E), 1-100φ`、`3-5.5SQ, 1-3.5SQ(E), G28`、`A25 10S`
    - 南寧格式: `15kV XLPE 325mm² 1/C`、`25kV XLPE 250mm² 1/C`、`600V XLPE 3-1/C 100mm², E-22mm²`
    """
    raw = (spec or "").strip()
    res = ParsedCableConduit(raw=raw)
    if not raw:
        return res

    s = re.sub(r"%%[Oo]([^%]+)%%[Oo]", r"\1mm²", raw)
    s_up = s.upper()

    # Voltage class
    if "25KV" in s_up:
        res.voltage_class = "25kV"
    elif "15KV" in s_up:
        res.voltage_class = "15kV"
    elif "CVV" in s_up:
        res.voltage_class = "control/signal"

    # Cable type detection
    if "CVV-SB" in s_up:
        res.cable_type = "CVV-SB"
    elif "CVV" in s_up:
        res.cable_type = "CVV"
    elif "FR" in s_up:
        res.cable_type = "FR"
    elif "XLPE" in s_up or "CV" in re.findall(r"\bCV\b", s_up):
        res.cable_type = "XLPE"
    elif "VV" in s_up:
        res.cable_type = "VV"
    else:
        res.cable_type = "PVC"

    # Ground wire extraction: E50, E5.5, E14mm², E-22mm², 1-8SQ(E), 1-3.5SQ(E), 1-14(E)
    m_gnd = (
        re.search(r"1-\s*(\d+(?:\.\d+)?)\s*(?:SQ|MM²|MM2)?\s*\(\s*E\s*\)", s_up)
        or re.search(r"\bE[-=]?\s*(\d+(?:\.\d+)?)\s*(?:MM²|MM2|SQ)?(?![0-9A-Z])", s_up)
    )
    if m_gnd:
        # Avoid matching EMT conduit `(E39)` as ground wire: check if inside `(E\d+)`
        span = m_gnd.span()
        prefix_char = s_up[span[0] - 1] if span[0] > 0 else ""
        suffix_char = s_up[span[1]] if span[1] < len(s_up) else ""
        if not (prefix_char == "(" and suffix_char == ")"):
            res.ground_size_mm2 = float(m_gnd.group(1))
        else:
            # Search remaining string after (E39)
            rem = s_up[span[1]:]
            m_gnd2 = re.search(r"\bE[-=]?\s*(\d+(?:\.\d+)?)", rem)
            if m_gnd2:
                res.ground_size_mm2 = float(m_gnd2.group(1))

    # Conduit extraction:
    # 1) `(100P)`, `(16P)` -> PVC; `(E39)`, `(E19)` -> EMT; `(G28)` or `, G28` -> RSG; `A25 10S` -> SS
    # 2) `∮52`, `80φ`, `1-100φ`, `2-80φ`, `φ80*2`, `PVC 28`
    m_p_cond = re.search(r"\((\d+)\s*P\)", s_up)
    m_e_cond = re.search(r"\(E\s*(\d+)\)", s_up)
    m_g_cond = re.search(r"(?:^|[\s,(])G\s*(\d+)\b", s_up)
    m_ss_cond = re.search(r"\bA\s*(\d+)\s+10S\b", s_up)
    m_phi_after = re.search(r"(?:(\d+)\s*-\s*)?(\d+)\s*[Φ∮φ]", s)
    m_phi_before = re.search(r"[Φ∮φ]\s*(\d+)(?:\s*[*×X]\s*(\d+))?", s_up)
    m_rsg_word = re.search(r"\b(RSG|PVC|EMT)\s*[Φ∮]?\s*(\d+)", s_up)

    if m_p_cond:
        res.conduit_type = "PVC"
        res.conduit_size_mm = int(m_p_cond.group(1))
    elif m_e_cond:
        res.conduit_type = "EMT"
        res.conduit_size_mm = int(m_e_cond.group(1))
    elif m_g_cond:
        res.conduit_type = "RSG"
        res.conduit_size_mm = int(m_g_cond.group(1))
    elif m_ss_cond:
        res.conduit_type = "SS"
        res.conduit_size_mm = int(m_ss_cond.group(1))
    elif m_rsg_word:
        res.conduit_type = m_rsg_word.group(1)
        res.conduit_size_mm = int(m_rsg_word.group(2))
    elif m_phi_after:
        res.conduit_type = "PVC"
        if m_phi_after.group(1):
            res.conduit_count = int(m_phi_after.group(1))
        res.conduit_size_mm = int(m_phi_after.group(2))
    elif m_phi_before:
        res.conduit_type = "PVC"
        res.conduit_size_mm = int(m_phi_before.group(1))
        if m_phi_before.group(2):
            res.conduit_count = int(m_phi_before.group(2))

    # Phase conductor extraction across all 4 styles:
    # Style A (中興): `8-1/C 100SQ`, `4-1/C 150SQ`, `2-4/C 30SQ`, `4/C 30SQ`, `3-5.5SQ`
    m_zx_1c = re.search(r"(\d+)\s*-\s*1\s*/?\s*C\s+(\d+(?:\.\d+)?)\s*(?:SQ|MM²|MM2)?", s_up)
    m_zx_mc = re.search(r"(?:(\d+)\s*-\s*)?(\d+)\s*/\s*C\s+(\d+(?:\.\d+)?)\s*(?:SQ|MM²|MM2)?", s_up)
    m_zx_pvc = re.search(r"(?<!\d)(\d+)\s*-\s*(\d+(?:\.\d+)?)\s*SQ\b", s_up)
    # Style B (巨廷): `3-1C XLPE 30mm²`, `4C XLPE 5.5mm²`, `16C CVV 2.0mm²`
    m_jt_1c = re.search(r"(\d+)\s*-\s*1C\s+[A-Z-]+\s+(\d+(?:\.\d+)?)", s_up)
    m_jt_mc = re.search(r"(\d+)\s*/?C\s+[A-Z-]+\s+(\d+(?:\.\d+)?)", s_up)
    # Style C (黎明): `XLPE250 1CX4`, `5.5X2`, `60X4`, `50X3`
    m_lm_1c = re.search(r"(?:XLPE|CV|FR)?\s*(\d+(?:\.\d+)?)\s+1C\s*[*×X]\s*(\d+)", s_up)
    m_lm_mx = re.search(r"(?<![A-Z0-9])(\d+(?:\.\d+)?)\s*[*×X]\s*(\d+)\b", s_up)
    # Style D (南寧 HV): `15KV XLPE 325MM² 1/C`
    m_nn_hv = re.search(r"XLPE\s+(\d+(?:\.\d+)?)\s*(?:MM²|MM2|SQ)\s*(\d+)\s*/\s*C", s_up)

    if m_zx_1c:
        res.is_single_core_bundle = True
        res.cores_or_wires = int(m_zx_1c.group(1))
        res.phase_size_mm2 = float(m_zx_1c.group(2))
    elif m_jt_1c:
        res.is_single_core_bundle = True
        res.cores_or_wires = int(m_jt_1c.group(1))
        res.phase_size_mm2 = float(m_jt_1c.group(2))
    elif m_lm_1c:
        res.is_single_core_bundle = True
        res.phase_size_mm2 = float(m_lm_1c.group(1))
        res.cores_or_wires = int(m_lm_1c.group(2))
    elif m_nn_hv:
        res.phase_size_mm2 = float(m_nn_hv.group(1))
        res.cores_or_wires = int(m_nn_hv.group(2))
        res.is_single_core_bundle = res.cores_or_wires == 1
    elif m_zx_mc:
        if m_zx_mc.group(1):
            res.parallel_sets = int(m_zx_mc.group(1))
        res.cores_or_wires = int(m_zx_mc.group(2))
        res.phase_size_mm2 = float(m_zx_mc.group(3))
    elif m_jt_mc:
        res.cores_or_wires = int(m_jt_mc.group(1))
        res.phase_size_mm2 = float(m_jt_mc.group(2))
    elif m_zx_pvc:
        res.cores_or_wires = int(m_zx_pvc.group(1))
        res.phase_size_mm2 = float(m_zx_pvc.group(2))
    elif m_lm_mx:
        res.phase_size_mm2 = float(m_lm_mx.group(1))
        res.cores_or_wires = int(m_lm_mx.group(2))

    return res


# ==============================================================================
# 2. 跨專案統一單線圖物件模型 (NormalizedPanel / NormalizedCircuit)
# ==============================================================================

@dataclass
class NormalizedCircuit:
    circuit_no: str
    description: str
    breaker_type: str = "NFB"           # "NFB", "ELCB", "ACB", "GCB", "FUSE", "SPARE"
    poles: Optional[int] = None
    at: Optional[int] = None
    af: Optional[int] = None
    icu_ka: str = ""
    elcb_spec: str = ""
    voltage_str: str = ""
    phase_str: str = ""
    capacity_str: str = ""
    current_a: Optional[float] = None
    cable_conduit_raw: str = ""
    parsed_cable: Optional[ParsedCableConduit] = None
    target_panel_id: str = ""
    control_accessories: str = ""
    is_spare: bool = False
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class NormalizedPanel:
    project_key: str                    # "dwg_j003_008", "nantai", "niaozuitan", "hydro"
    archetype: str
    panel_id: str
    panel_title: str
    drawing_no: str = ""
    location: str = ""
    stage: str = "final"
    system_voltage_phase: str = ""
    upstream_source: str = ""
    incoming_feeder_raw: str = ""
    main_breaker_summary: str = ""
    busbar_spec: str = ""
    grounding_spec: str = ""
    circuits: List[NormalizedCircuit] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)


def _safe_int(val: Any) -> Optional[int]:
    if val is None or val == "":
        return None
    m = re.search(r"\d+", str(val))
    return int(m.group(0)) if m else None


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val in ("", "-"):
        return None
    m = re.search(r"\d+(?:\.\d+)?", str(val))
    return float(m.group(0)) if m else None


# ==============================================================================
# 3. SLDKnowledgeDB 核心引擎
# ==============================================================================

class SLDKnowledgeDB:
    """雲端單線圖與 CAD 檔案統一查詢、圖塊注入與自動設計轉換引擎。"""

    def __init__(self, kb_dir: Path = KB_DIR) -> None:
        self.kb_dir = Path(kb_dir)
        self.index = json.loads((self.kb_dir / "sld_corpus_index.json").read_text(encoding="utf-8"))
        self.dwg = json.loads((self.kb_dir / "cad_dwg_J003_008.json").read_text(encoding="utf-8"))
        self.nantai = json.loads((self.kb_dir / "sld_nantai_water_plant.json").read_text(encoding="utf-8"))
        self.niaozuitan = json.loads((self.kb_dir / "sld_niaozuitan_lake.json").read_text(encoding="utf-8"))
        self.hydro = json.loads((self.kb_dir / "sld_hydro_plants_01_07.json").read_text(encoding="utf-8"))
        self._panels_cache: Optional[List[NormalizedPanel]] = None

    # --------------------------------------------------------------------------
    # 總覽與專案查詢
    # --------------------------------------------------------------------------
    def summary(self) -> Dict[str, Any]:
        return self.index["parsed_sources_summary"]

    def list_projects(self) -> Dict[str, Dict[str, Any]]:
        return self.index["four_engineering_archetypes"]

    # --------------------------------------------------------------------------
    # 統一配電盤正規化載入
    # --------------------------------------------------------------------------
    def get_all_panels(self, include_dwg_history: bool = False) -> List[NormalizedPanel]:
        if self._panels_cache is None:
            self._panels_cache = self._build_normalized_panels()
        if include_dwg_history:
            return list(self._panels_cache)
        return [
            p for p in self._panels_cache
            if not (p.project_key == "dwg_j003_008" and p.stage not in ("active_layout", "v1_approved_pdf_p1", "v1_approved_pdf_p2", "v1_approved_pdf_p3", "v1_approved_pdf_p4", "v1_approved_pdf_p5", "v1_approved_pdf_p6"))
        ]

    def _build_normalized_panels(self) -> List[NormalizedPanel]:
        panels: List[NormalizedPanel] = []

        # 1) DWG J-003-008 & 第一版核定版 (16 cells)
        for cell in self.dwg["sld_cells"]:
            ckts: List[NormalizedCircuit] = []
            for c in cell["circuits"]:
                cno = c["circuit_no"]
                # Skip summary/meter columns when listing physical circuits if needed, or tag them
                br = c.get("breaker_rating") or {}
                cables = c.get("cables_and_conduits") or []
                cab_str = " ; ".join(cables)
                desc = c.get("description", "")
                is_sp = ("備用" in desc) or (desc.upper() == "SP")
                btype = "SPARE" if is_sp else (c.get("breaker_symbol") or "NFB")
                ckts.append(NormalizedCircuit(
                    circuit_no=cno,
                    description=desc,
                    breaker_type=btype,
                    poles=_safe_int(br.get("poles")),
                    at=_safe_int(br.get("AT")),
                    af=_safe_int(br.get("AF")),
                    icu_ka=c.get("breaker_icu") or "",
                    elcb_spec="300mA 0.1sec" if btype == "ELCB" else "",
                    voltage_str=c.get("voltage_v", ""),
                    phase_str=c.get("phase", ""),
                    capacity_str=f"{c['capacity_kva']} kVA" if c.get("capacity_kva") not in ("", "-") else "",
                    current_a=_safe_float(c.get("current_a")),
                    cable_conduit_raw=cab_str,
                    parsed_cable=parse_taiwan_cable_notation(cables[0]) if cables else None,
                    control_accessories=c.get("remark", ""),
                    is_spare=is_sp,
                    raw=c,
                ))
            mcb_list = cell.get("main_incoming_breakers") or []
            mcb_str = (
                f"{mcb_list[0]['poles']}P {mcb_list[0]['AT']}AT/{mcb_list[0]['AF']}AF"
                if mcb_list else ""
            )
            panels.append(NormalizedPanel(
                project_key="dwg_j003_008",
                archetype="wra_pipeline_remote_lcp",
                panel_id=cell["panel_name"],
                panel_title=f"{cell['panel_name']} 遠端監控站電力單線圖 ({cell['stage']})",
                drawing_no=cell.get("drawing_no") or "",
                location=",".join(cell.get("site_mileages") or []),
                stage=cell["stage"],
                system_voltage_phase="3φ3W 220V",
                upstream_source=f"台電電表箱 {cell.get('wh_meter_box_name', '')} / 30kW 備用發電機 (KS 3P 100A)",
                incoming_feeder_raw="; ".join(cell.get("incoming_feeder_cables") or []),
                main_breaker_summary=mcb_str,
                busbar_spec="3φ 3W+1(E) 220V CU BUS",
                grounding_spec="E14(E) (R<10Ω)",
                circuits=ckts,
                raw=cell,
            ))

        # 2) 南台中淨水廠建築單線圖 (15 panels)
        for p in self.nantai["panels"]:
            ckts = []
            for b in p.get("branches", []):
                cab_raw = b.get("wire_conduit_spec") or ""
                is_sp = bool(b.get("is_spare")) or (b.get("load_name") == "SP")
                ckts.append(NormalizedCircuit(
                    circuit_no=str(b.get("circuit_no", "")),
                    description=" ".join(x for x in [b.get("load_name", ""), b.get("load_content", "")] if x).strip(),
                    breaker_type=b.get("breaker_type") or "NFB",
                    poles=_safe_int(b.get("poles")),
                    at=_safe_int(b.get("AT")),
                    af=_safe_int(b.get("AF")),
                    elcb_spec=b.get("elcb_spec") or "",
                    voltage_str=b.get("load_voltage_phase") or "",
                    phase_str=b.get("phase_balance_tag") or "",
                    capacity_str=b.get("capacity_str") or "",
                    current_a=_safe_float(b.get("current_a")),
                    cable_conduit_raw=cab_raw,
                    parsed_cable=parse_taiwan_cable_notation(cab_raw) if cab_raw else None,
                    target_panel_id=b.get("downstream_panel_id") or "",
                    control_accessories=str(b.get("control_and_accessories") or ""),
                    is_spare=is_sp,
                    raw=b,
                ))
            mb = p.get("main_breaker") or {}
            mb_str = f"{mb.get('type','NFB')} {mb.get('poles','')}P {mb.get('AT','')}AT/{mb.get('AF','')}AF"
            panels.append(NormalizedPanel(
                project_key="nantai",
                archetype="taiwater_building_distribution",
                panel_id=p["panel_id"],
                panel_title=f"南臺中淨水場 {p['panel_id']} ({p.get('panel_location', '')})",
                drawing_no=p.get("sheet_no", ""),
                location=p.get("panel_location", ""),
                stage="as_built_115_03",
                system_voltage_phase=p.get("system_voltage_phase", ""),
                upstream_source=str(p.get("upstream_from", "")),
                incoming_feeder_raw=str(p.get("incoming_feeder_spec", "")),
                main_breaker_summary=mb_str.strip(),
                busbar_spec=str(p.get("busbar_spec", "")),
                grounding_spec=str(p.get("ground_bar_spec", "")),
                circuits=ckts,
                raw=p,
            ))

        # 3) 鳥嘴潭人工湖單線圖 (44 SLD panels, auto-joined with DEE-061~072 load schedules)
        nz_sched_lookup: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for sch in self.niaozuitan.get("load_schedules", []):
            nz_sched_lookup[sch["panel_id"].upper()] = {
                str(sb.get("circuit_no", "")): sb for sb in sch.get("branches", [])
            }

        for p in self.niaozuitan["sld_panels"]:
            ckts = []
            p_sch = nz_sched_lookup.get(p["panel_id"].upper(), {})
            for b in p.get("branches", []):
                cno_str = str(b.get("circuit_no", ""))
                sb = p_sch.get(cno_str, {})
                cab_raw = str(b.get("cable_and_conduit") or sb.get("cable_and_conduit") or "")
                desc = " ".join(
                    str(x) for x in [b.get("equipment_code") or "", b.get("load_description") or ""] if x
                ).strip()
                is_sp = "備用" in desc
                cap_str = str(b.get("capacity") or "")
                va_obj = sb.get("connected_load_va") if isinstance(sb.get("connected_load_va"), dict) else {}
                if not cap_str and va_obj.get("total"):
                    cap_str = f"{round(float(va_obj['total']) / 1000.0, 3)} kVA"
                merged_raw = dict(b)
                if sb:
                    merged_raw["_schedule"] = sb
                ckts.append(NormalizedCircuit(
                    circuit_no=cno_str,
                    description=desc,
                    breaker_type=str(b.get("breaker_type") or "NFB"),
                    poles=_safe_int(b.get("poles") or sb.get("poles")),
                    at=_safe_int(b.get("AT") or sb.get("AT")),
                    af=_safe_int(b.get("AF") or sb.get("AF")),
                    icu_ka=str(b.get("icu_ka") or sb.get("icu_ka") or ""),
                    elcb_spec=str(b.get("elcb_ma") or b.get("elcb_spec") or sb.get("elcb_spec") or ""),
                    capacity_str=cap_str,
                    current_a=_safe_float(b.get("current_a") or sb.get("current_a")),
                    cable_conduit_raw=cab_raw,
                    parsed_cable=parse_taiwan_cable_notation(cab_raw) if cab_raw else None,
                    target_panel_id=str(b.get("target_panel_id") or sb.get("target_panel_id") or ""),
                    control_accessories=str(b.get("control_components") or ""),
                    is_spare=is_sp,
                    raw=merged_raw,
                ))
            mb = p.get("main_breaker") or {}
            mb_str = (
                f"{mb.get('type','NFB')} {mb.get('poles','')}P {mb.get('AT','')}/{mb.get('AF','')} ({mb.get('icu_ka','')})"
                if isinstance(mb, dict) and mb else str(mb)
            )
            ps = p.get("power_supply") or {}
            up_src = (
                ps.get("upstream_panel")
                or ps.get("taipower_supply")
                or ps.get("source")
                or json.dumps(ps, ensure_ascii=False)[:80]
                if isinstance(ps, dict) else str(ps)
            )
            inc_cab = (
                ps.get("incoming_cable_and_conduit")
                or ps.get("feeder_cable")
                or ps.get("incoming_feeder")
                or ""
                if isinstance(ps, dict) else ""
            )
            panels.append(NormalizedPanel(
                project_key="niaozuitan",
                archetype="wra_artificial_lake_mp_lp_lcp",
                panel_id=p["panel_id"],
                panel_title=f"鳥嘴潭 {p['panel_id']} ({p.get('location_name', '')})",
                drawing_no=p.get("drawing_no", ""),
                location=p.get("location_name", ""),
                stage="pe_certified_108_02",
                system_voltage_phase=str(p.get("busbar_spec", "")),
                upstream_source=str(up_src),
                incoming_feeder_raw=str(inc_cab),
                main_breaker_summary=mb_str.strip(),
                busbar_spec=str(p.get("busbar_spec", "")),
                grounding_spec=str(p.get("grounding_spec", "")),
                circuits=ckts,
                raw=p,
            ))

        # 4) 台電小水力電廠 (01 石圳 + 02~07 集集南岸 LV/DC/UPS panels)
        for group_key, label in [
            ("station_01_shizhen", "01_石圳聯通管"),
            ("stations_02_to_07_jiji_south_bank", "02~07_集集南岸"),
        ]:
            grp = self.hydro["lv_dc_ups_panels_and_riser"][group_key]
            for p in grp.get("panels", []):
                ckts = []
                for b in p.get("branches", []):
                    cab_raw = str(b.get("cable_conduit") or b.get("cable_and_conduit") or b.get("cable") or "")
                    desc = str(b.get("load_name") or b.get("description") or b.get("target") or "")
                    is_sp = ("SPARE" in desc.upper()) or ("備用" in desc)
                    bk_str = str(b.get("breaker") or b.get("breaker_type") or "NFB")
                    m_p = re.search(r"(\d+)\s*P\b", bk_str.upper())
                    m_af = re.search(r"(\d+)\s*AF\b", bk_str.upper())
                    m_at = re.search(r"(\d+)\s*AT\b", bk_str.upper())
                    cap_s = str(b.get("capacity") or b.get("load_capacity") or "")
                    if not cap_s and b.get("load_kva") is not None:
                        cap_s = f"{b['load_kva']} kVA"
                    elif not cap_s and b.get("load_kw") is not None:
                        cap_s = f"{b['load_kw']} kW"
                    btype_norm = "ELCB" if "ELCB" in bk_str.upper() else ("ACB" if "ACB" in bk_str.upper() else "NFB")
                    ckts.append(NormalizedCircuit(
                        circuit_no=str(b.get("circuit_no") or b.get("no") or ""),
                        description=desc,
                        breaker_type="SPARE" if is_sp else btype_norm,
                        poles=_safe_int(b.get("poles")) or (int(m_p.group(1)) if m_p else None),
                        at=_safe_int(b.get("AT") or b.get("at")) or (int(m_at.group(1)) if m_at else None),
                        af=_safe_int(b.get("AF") or b.get("af")) or (int(m_af.group(1)) if m_af else None),
                        icu_ka=str(b.get("icu") or b.get("icu_ka") or ""),
                        voltage_str=str(b.get("voltage") or ""),
                        phase_str=str(b.get("phase") or b.get("voltage") or ""),
                        capacity_str=cap_s,
                        current_a=_safe_float(b.get("current_a")),
                        cable_conduit_raw=cab_raw,
                        parsed_cable=parse_taiwan_cable_notation(cab_raw) if cab_raw else None,
                        target_panel_id=str(b.get("target_panel") or ""),
                        control_accessories=str(b.get("accessories") or b.get("protection_and_control") or ""),
                        is_spare=is_sp,
                        raw=b,
                    ))
                panels.append(NormalizedPanel(
                    project_key="hydro",
                    archetype="taipower_small_hydro_hv_lv_dc",
                    panel_id=f"{label}:{p['panel_id']}",
                    panel_title=f"{label} {p.get('panel_name', p['panel_id'])}",
                    drawing_no=str(p.get("drawing_no", "")),
                    location=label,
                    stage="rev_a_1090707",
                    system_voltage_phase=str(p.get("busbar", "")),
                    upstream_source=str(p.get("incoming_source", "")),
                    incoming_feeder_raw=str(p.get("incoming_cable_conduit", "")),
                    main_breaker_summary=str(p.get("main_breaker", "")),
                    busbar_spec=str(p.get("busbar", "")),
                    grounding_spec=str(p.get("grounding", "")),
                    circuits=ckts,
                    raw=p,
                ))

        return panels

    def list_panels(self, project: Optional[str] = None, include_dwg_history: bool = False) -> List[NormalizedPanel]:
        panels = self.get_all_panels(include_dwg_history=include_dwg_history)
        if project:
            panels = [p for p in panels if p.project_key == project]
        return panels

    def get_panel(
        self,
        panel_id: str,
        project: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> NormalizedPanel:
        q = panel_id.strip().upper()
        candidates = self.get_all_panels(include_dwg_history=True)
        if project:
            candidates = [p for p in candidates if p.project_key == project]
        if stage:
            candidates = [p for p in candidates if p.stage == stage]

        # Exact panel_id or suffix match
        for p in candidates:
            pid_up = p.panel_id.upper()
            if pid_up == q or pid_up.endswith(f":{q}"):
                return p
        raise KeyError(f"Panel {panel_id!r} not found (project={project}, stage={stage})")

    def get_niaozuitan_load_schedule(self, panel_id: str) -> Dict[str, Any]:
        q = panel_id.strip().upper()
        for sch in self.niaozuitan["load_schedules"]:
            if sch["panel_id"].upper() == q:
                return sch
        raise KeyError(f"Niaozuitan load schedule {panel_id!r} not found")

    def get_hydro_station(self, station_query: str) -> Dict[str, Any]:
        q = station_query.strip().lower()
        for st in self.hydro["stations"]:
            if (
                q == str(st.get("station_id", "")).lower()
                or q in str(st.get("station_name", "")).lower()
                or q in str(st.get("pdf_file", "")).lower()
            ):
                return st
        raise KeyError(f"Hydro station {station_query!r} not found")

    # --------------------------------------------------------------------------
    # 跨專案分路搜尋與電源階層拓樸樹 (DAG)
    # --------------------------------------------------------------------------
    def search_circuits(
        self,
        keyword: Optional[str] = None,
        breaker_type: Optional[str] = None,
        min_at: Optional[int] = None,
        project: Optional[str] = None,
    ) -> List[Tuple[str, str, NormalizedCircuit]]:
        results: List[Tuple[str, str, NormalizedCircuit]] = []
        kw = keyword.lower() if keyword else None
        bt = breaker_type.upper() if breaker_type else None
        for p in self.list_panels(project=project, include_dwg_history=False):
            for c in p.circuits:
                if kw and kw not in c.description.lower() and kw not in c.cable_conduit_raw.lower() and kw not in c.control_accessories.lower():
                    continue
                if bt and bt not in c.breaker_type.upper():
                    continue
                if min_at is not None and (c.at is None or c.at < min_at):
                    continue
                results.append((p.project_key, p.panel_id, c))
        return results

    def get_power_tree(self, project: str) -> List[Dict[str, str]]:
        """推導指定專案之配電盤上下游供電有向圖 (Edges: upstream -> downstream)。"""
        panels = self.list_panels(project=project, include_dwg_history=False)
        known_ids = {p.panel_id.split(":")[-1].upper(): p.panel_id for p in panels}
        edges: List[Dict[str, str]] = []
        for p in panels:
            for c in p.circuits:
                tgt = c.target_panel_id.strip().strip('"').upper()
                if not tgt:
                    # Also detect quoted panel names in description like `"P1"` or `LCP101`
                    m = re.search(r"\b(LCP\d+|LP\d+|[1-4][PR]1?|KP|EP|FP)\b", c.description.upper())
                    if m and m.group(1) in known_ids and m.group(1) != p.panel_id.split(":")[-1].upper():
                        tgt = m.group(1)
                if tgt:
                    edges.append({
                        "upstream_panel": p.panel_id,
                        "circuit_no": c.circuit_no,
                        "breaker": f"{c.breaker_type} {c.poles or ''}P-{c.at or ''}AT",
                        "feeder_cable": c.cable_conduit_raw,
                        "downstream_panel": known_ids.get(tgt, tgt),
                    })
        return edges

    # --------------------------------------------------------------------------
    # 電氣符號、ANSI 電驛代號與真實 AutoCAD 圖塊庫
    # --------------------------------------------------------------------------
    def lookup_symbol(self, query: str) -> List[Dict[str, Any]]:
        q = query.strip().lower()
        hits: List[Dict[str, Any]] = []

        for bname, blk in self.dwg["cad_blocks"].items():
            if q in bname.lower() or q in blk["name_zh"].lower() or q in blk["name_en"].lower():
                hits.append({
                    "source": "J-003-008.dwg (CAD Block)",
                    "code": bname,
                    "name_zh": blk["name_zh"],
                    "name_en": blk["name_en"],
                    "category": blk["category"],
                    "primitive_count": blk["entity_count"],
                })

        for sym in self.hydro["symbol_standard_library"]["symbols"]:
            if (
                q == str(sym.get("ansi_no") or "").lower()
                or q in str(sym.get("code") or "").lower()
                or q in str(sym.get("chinese_name") or "").lower()
                or q in str(sym.get("english_name") or "").lower()
            ):
                hits.append({
                    "source": "台電小水力標準符號表 (P02~P04)",
                    "code": sym.get("code") or sym.get("ansi_no"),
                    "ansi_no": sym.get("ansi_no"),
                    "name_zh": sym.get("chinese_name"),
                    "name_en": sym.get("english_name"),
                    "category": sym.get("category"),
                })

        for ansi in self.hydro["symbol_standard_library"]["additional_sld_ansi_device_codes"]:
            if (
                q == str(ansi.get("ansi_no") or "").lower()
                or q in str(ansi.get("code") or "").lower()
                or q in str(ansi.get("chinese_name") or "").lower()
                or q in str(ansi.get("english_name") or "").lower()
            ):
                hits.append({
                    "source": "水力電廠 ANSI/IEC 保護電驛表",
                    "code": ansi.get("code"),
                    "ansi_no": ansi.get("ansi_no"),
                    "name_zh": ansi.get("chinese_name"),
                    "name_en": ansi.get("english_name"),
                })

        for leg in self.niaozuitan["legend_and_general_rules"]["legend_symbols"]:
            if q in str(leg.get("symbol", "")).lower() or q in str(leg.get("meaning", "")).lower():
                hits.append({
                    "source": "鳥嘴潭 DEE-001 圖例表",
                    "code": leg.get("symbol"),
                    "name_zh": leg.get("meaning"),
                    "category": leg.get("category"),
                })
        return hits

    def get_cad_block(self, block_name: str) -> Dict[str, Any]:
        return self.dwg["cad_blocks"][block_name]

    def register_authentic_dwg_blocks(
        self,
        doc: Any,
        block_names: Optional[List[str]] = None,
        target_layer: Optional[str] = None,
    ) -> List[str]:
        """
        將 J-003-008.dwg 解析出的真實 AutoCAD 圖塊幾何（LINE, CIRCLE, ARC, LWPOLYLINE, TEXT, ATTDEF）
        1:1 重建注入至任何 ezdxf Drawing 物件中。
        """
        names = block_names or [
            k for k, v in self.dwg["cad_blocks"].items()
            if v["entity_count"] > 0 and not any(p["type"] == "INSERT" for p in v["primitives"])
        ]
        registered: List[str] = []
        for bname in names:
            if bname not in self.dwg["cad_blocks"] or bname in doc.blocks:
                continue
            binfo = self.dwg["cad_blocks"][bname]
            blk = doc.blocks.new(name=bname)
            for prim in binfo["primitives"]:
                ptype = prim["type"]
                lay = target_layer or prim.get("layer", "0")
                if lay not in doc.layers:
                    doc.layers.add(lay)
                if ptype == "LINE":
                    blk.add_line(tuple(prim["start"]), tuple(prim["end"]), dxfattribs={"layer": lay})
                elif ptype == "CIRCLE":
                    blk.add_circle(tuple(prim["center"]), prim["radius"], dxfattribs={"layer": lay})
                elif ptype == "ARC":
                    blk.add_arc(
                        tuple(prim["center"]),
                        prim["radius"],
                        prim["start_angle"],
                        prim["end_angle"],
                        dxfattribs={"layer": lay},
                    )
                elif ptype == "LWPOLYLINE":
                    pts = [(pt[0], pt[1], 0.0, 0.0, pt[2]) for pt in prim["points"]]
                    blk.add_lwpolyline(
                        pts,
                        format="xyseb",
                        close=bool(prim.get("closed")),
                        dxfattribs={"layer": lay},
                    )
                elif ptype == "TEXT":
                    blk.add_text(
                        prim["text"],
                        dxfattribs={
                            "layer": lay,
                            "height": max(float(prim.get("height", 0.25)), 0.05),
                            "insert": tuple(prim["insert"]),
                        },
                    )
                elif ptype == "ATTDEF":
                    blk.add_attdef(
                        tag=prim["tag"],
                        text=prim.get("default_text", ""),
                        insert=tuple(prim["insert"]),
                        dxfattribs={
                            "layer": lay,
                            "height": max(float(prim.get("height", 0.25)), 0.05),
                        },
                    )
            registered.append(bname)
        return registered

    # --------------------------------------------------------------------------
    # 無縫對接 sld-cad-tool (calc_engine.ProjectInput -> DXF / AutoLISP / Excel)
    # --------------------------------------------------------------------------
    def to_calc_engine_project(
        self,
        panel_id: str,
        project: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> Any:
        """
        將知識庫內任一已解析配電盤轉換為 sld-cad-tool 之 `calc_engine.ProjectInput`，
        可直接呼叫 `calc_engine.calculate_project()` 與 `dxf_generator.generate_dxf()`。
        """
        if str(REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(REPO_ROOT))
        from calc_engine import CircuitInput, ProjectInput

        panel = self.get_panel(panel_id, project=project, stage=stage)
        is_building = panel.project_key in ("nantai",) or "380" in panel.system_voltage_phase or "190" in panel.system_voltage_phase
        sys_v = 380 if "380" in panel.system_voltage_phase else (190 if "190" in panel.system_voltage_phase else 220)
        sys_ph = "3φ-4W" if ("4W" in panel.system_voltage_phase or sys_v in (380, 190)) else "3φ-3W"

        ckt_inputs: List[CircuitInput] = []
        for c in panel.circuits:
            # Skip non-branch summary rows in DWG aligned load table
            if panel.project_key == "dwg_j003_008" and (
                "小計" in c.circuit_no
                or "、" in c.circuit_no
                or c.circuit_no.startswith("WH")
                or c.circuit_no.startswith("CB")
                or c.circuit_no.startswith("LCP")
            ):
                continue

            # Parse capacity value, unit & optional multiplier (e.g. 100Wx11, 5HPx2)
            pval, punit, cqty = 0.0, "kVA", 1
            cap_s = c.capacity_str.strip()
            m_mult = re.search(r"(\d+(?:\.\d+)?)\s*(kVA|KVA|kW|KW|HP|hp|W)\s*[*×xX]\s*(\d+)", cap_s)
            m_cap = re.search(r"(\d+(?:\.\d+)?)\s*(kVA|KVA|kW|KW|HP|hp|W)\b", cap_s)
            if m_mult:
                pval = float(m_mult.group(1))
                u_up = m_mult.group(2).upper()
                cqty = int(m_mult.group(3))
                if u_up == "W":
                    pval = round(pval / 1000.0, 4)
                    punit = "kW"
                elif u_up == "KW":
                    punit = "kW"
                elif u_up == "HP":
                    punit = "HP"
            elif m_cap:
                pval = float(m_cap.group(1))
                u_up = m_cap.group(2).upper()
                if u_up == "W":
                    pval = round(pval / 1000.0, 4)
                    punit = "kW"
                elif u_up == "KW":
                    punit = "kW"
                elif u_up == "HP":
                    punit = "HP"
                else:
                    punit = "kVA"
            elif _safe_float(cap_s) is not None:
                pval = float(_safe_float(cap_s) or 0.0)

            sched_info = c.raw.get("_schedule") if isinstance(c.raw, dict) else None
            dist_m = float(sched_info["length_m"]) if isinstance(sched_info, dict) and sched_info.get("length_m") else 20.0

            is_sub_110 = bool(re.match(r"^\d+-\d+$", c.circuit_no)) or ("110" in c.voltage_str)
            v_ckt = 110 if is_sub_110 else (380 if "380" in c.voltage_str else (220 if "220" in c.voltage_str else sys_v))
            ph_ckt = "3φ-3W" if (c.poles and c.poles >= 3) or "3φ" in c.phase_str or "3∮" in c.voltage_str else "1φ-2W"

            # Infer control mode string recognized by calc_engine.CTRL_OPTIONS
            desc_all = f"{c.description} {c.control_accessories}"
            ctrl = "無(一般動力/直接供電)"
            if c.target_panel_id:
                ctrl = "需用分電盤(照明分盤 LDP ◢)" if "LP" in c.target_panel_id or "R" in c.target_panel_id else "需用分電盤(動力分盤 PDP ⊠)"
            elif any(k in desc_all for k in ("蝶閥", "減壓閥", "控制閥", "閘門")):
                ctrl = "電動閥門(PLC+手動CS+分路CT/AS)"
            elif any(k in desc_all for k in ("抽水", "泵", "61F")):
                ctrl = "排水泵(液位61F+手動CS+PLC)"
            elif "時控" in desc_all or "光控" in desc_all or "路燈" in desc_all:
                ctrl = "高燈照明(時控T+光控LS+手動CS+SPD)"
            elif "烘手機" in desc_all or "[H]" in desc_all:
                ctrl = "電熱器/烘手機專用迴路([H])"
            elif "220V" in desc_all and "插" in desc_all:
                ctrl = "220V專用插座"
            elif "110V" in desc_all and "插" in desc_all:
                ctrl = "110V插座"

            ckt_inputs.append(CircuitInput(
                circuit_no=c.circuit_no,
                description=c.description or ("備用" if c.is_spare else f"迴路 {c.circuit_no}"),
                power_value=0.0 if c.is_spare else pval,
                power_unit=punit,
                qty=cqty,
                voltage=v_ckt,
                phase=ph_ckt,
                distance_m=dist_m,
                breaker_type="SPARE" if c.is_spare else ("ELCB" if "ELCB" in c.breaker_type.upper() else "NFB"),
                leakage=c.elcb_spec or ("300mA 0.1sec" if "ELCB" in c.breaker_type.upper() else ""),
                custom_cable_label=c.cable_conduit_raw.split(" ; ")[0] if c.cable_conduit_raw else "",
                remark=c.control_accessories,
                is_spare=c.is_spare,
                is_control_sub=is_sub_110 and panel.project_key in ("dwg_j003_008", "niaozuitan"),
                ctrl_modes=ctrl,
            ))

        site_rows: List[Dict[str, str]] = []
        if panel.project_key == "dwg_j003_008":
            for r in panel.raw.get("site_reference_table", []):
                eq_parts = [f"{k}:{v}" for k, v in r.items() if k not in ("mileage", "至配電盤距離(m)", "配電盤")]
                site_rows.append({
                    "mileage": r.get("mileage", ""),
                    "panel": r.get("配電盤", ""),
                    "equip": " / ".join(eq_parts),
                    "dist": r.get("至配電盤距離(m)", ""),
                })

        return ProjectInput(
            mode="building" if is_building else "lcp",
            title_block="nantai" if panel.project_key == "nantai" else "v1_approved",
            drawing_title=f"電力系統單線圖({panel.panel_id.split(':')[-1]})",
            drawing_no=panel.drawing_no or "SLD-001",
            panel_name=panel.panel_id.split(":")[-1],
            meter_box_name=panel.raw.get("wh_meter_box_name", f"WH-{panel.panel_id.split(':')[-1]}"),
            system_voltage=sys_v,
            system_phase=sys_ph,
            has_tr_110=any(ck.is_control_sub for ck in ckt_inputs),
            has_ups=panel.project_key == "dwg_j003_008",
            site_table_rows=site_rows,
            circuits=ckt_inputs,
        )


# ==============================================================================
# 4. CLI 互動查詢介面
# ==============================================================================

def _cli() -> None:
    parser = argparse.ArgumentParser(description="雲端單線圖與 AutoCAD 圖檔 AI 知識庫查詢與轉出工具")
    parser.add_argument("--summary", action="store_true", help="顯示全部 11 份雲端圖檔解析統計摘要")
    parser.add_argument("--list-panels", action="store_true", help="列出已解析配電盤清單")
    parser.add_argument("--project", choices=["dwg_j003_008", "nantai", "niaozuitan", "hydro"], help="篩選專案代號")
    parser.add_argument("--panel", type=str, help="查詢指定配電盤完整結構 (如 CB9, LCP301, 1P, MP11, LCP108)")
    parser.add_argument("--power-tree", type=str, choices=["nantai", "niaozuitan", "hydro"], help="顯示專案配電上下游拓樸樹")
    parser.add_argument("--hydro-station", type=str, help="查詢水力電廠高壓與水輪發電機規格 (如 01, 02, 九號, 南岸四)")
    parser.add_argument("--symbol", type=str, help="查詢電氣符號、DWG 圖塊或 ANSI 電驛 (如 E8016, 87G, ELCB)")
    parser.add_argument("--parse-cable", type=str, help="測試台灣四大顧問 CAD 電纜與管徑語法解析器")
    parser.add_argument("--export-dxf", nargs=2, metavar=("PANEL_ID", "OUT_DXF"), help="將知識庫內任一配電盤經 sld-cad-tool 重新計算並匯出為 A3 DXF")
    args = parser.parse_args()

    db = SLDKnowledgeDB()

    if args.parse_cable:
        print(json.dumps(asdict(parse_taiwan_cable_notation(args.parse_cable)), ensure_ascii=False, indent=2))
        return

    if args.symbol:
        hits = db.lookup_symbol(args.symbol)
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return

    if args.hydro_station:
        st = db.get_hydro_station(args.hydro_station)
        print(json.dumps({
            "station_id": st["station_id"],
            "station_name": st["station_name"],
            "hv_system": st["hv_system"],
            "hydro_generators": st["hydro_generators"],
        }, ensure_ascii=False, indent=2))
        return

    if args.power_tree:
        edges = db.get_power_tree(args.power_tree)
        print(json.dumps(edges, ensure_ascii=False, indent=2))
        return

    if args.panel:
        p = db.get_panel(args.panel, project=args.project)
        out = {
            "project_key": p.project_key,
            "panel_id": p.panel_id,
            "panel_title": p.panel_title,
            "drawing_no": p.drawing_no,
            "location": p.location,
            "system_voltage_phase": p.system_voltage_phase,
            "upstream_source": p.upstream_source,
            "incoming_feeder_raw": p.incoming_feeder_raw,
            "main_breaker_summary": p.main_breaker_summary,
            "busbar_spec": p.busbar_spec,
            "circuit_count": len(p.circuits),
            "circuits": [
                {
                    "no": c.circuit_no,
                    "desc": c.description,
                    "cb": f"{c.breaker_type} {c.poles or ''}P-{c.at or ''}AT/{c.af or ''}AF".strip(),
                    "cap": c.capacity_str,
                    "amp": c.current_a,
                    "cable": c.cable_conduit_raw,
                    "target": c.target_panel_id,
                }
                for c in p.circuits
            ],
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return

    if args.export_dxf:
        pid, out_path = args.export_dxf
        if str(REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(REPO_ROOT))
        from calc_engine import calculate_project
        from dxf_generator import generate_dxf

        proj_in = db.to_calc_engine_project(pid, project=args.project)
        calc_data = calculate_project(proj_in)
        dxf_file = generate_dxf(calc_data, Path(out_path))
        print(f"Exported {pid} -> {dxf_file} (total_demand_kva={calc_data['summary']['total_demand_kva']} kVA)")
        return

    if args.list_panels:
        for p in db.list_panels(project=args.project):
            print(f"[{p.project_key:12s}] {p.panel_id:28s} | dwg={p.drawing_no:8s} | main={p.main_breaker_summary:24s} | ckts={len(p.circuits):2d} | {p.panel_title}")
        return

    print(json.dumps(db.summary(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _cli()
