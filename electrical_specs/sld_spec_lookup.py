#!/usr/bin/env python3
"""
單線圖自動生成工具 — 電線電纜、CNS 1302 PVC 導管與台灣《用戶用電設備裝置規則》(115.11.04 版) 整合計算引擎

整合資料來源：
1. pvc_conduits_cns1302.json          — 南亞 CNS 1302 硬質 UPVC 電線導管規格表
2. wires_cables_lv_600v.json          — 太平洋 600V 低壓電線電纜 (IV, VVF, VV, CV, FR) 構造與阻抗表
3. wires_cables_mv_xlpe.json          — 太平洋 15kV / 25kV 高壓 XLPE 電力電纜構造與阻抗表
4. wires_cables_telecom.json          — 太平洋電信與數位弱電電纜規格表
5. taiwan_electrical_code_ampacity.json — 台灣《用戶用電設備裝置規則》(民國115年11月4日修正)
   第7條(壓降)、第19條(最小線徑)、第22條(並聯>=50mm²)、第23條第4款(最低溫度額定原則)、
   第25條(表二五～一至七 低壓安培容量與多導線/周溫修正)、第38/50條(連續負載1.25倍)、
   第79條(過電流保護協調)、第93條(表九三～二 設備接地線)、第328/343條(表三二八～八、表三四三～四 選管)、
   第362條(表三六二～一至四 電纜架安培容量)、第906/908條(表九○六、表九○八～一至九 高壓安培容量)。
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

SPEC_DIR = Path(__file__).resolve().parent

# 20°C 軟銅標準直流電阻估算後備值 (Ω/km)，當 IV 型錄未列電阻時供壓降計算使用
_FALLBACK_CU_R20_OHM_PER_KM: dict[float, float] = {
    0.9: 20.4, 1.25: 16.5, 2.0: 9.24, 3.5: 5.20, 5.5: 3.33, 8.0: 2.31,
    14.0: 1.30, 22.0: 0.824, 30.0: 0.623, 38.0: 0.487, 50.0: 0.378,
    60.0: 0.303, 80.0: 0.229, 100.0: 0.180, 125.0: 0.144, 150.0: 0.118,
    200.0: 0.0922, 250.0: 0.0722, 325.0: 0.0565, 400.0: 0.0454, 500.0: 0.0373,
}
_FALLBACK_SOLID_CU_R20_OHM_PER_KM: dict[float, float] = {
    1.0: 22.8, 1.2: 15.8, 1.6: 8.92, 2.0: 5.65, 2.6: 3.35, 3.2: 2.21,
}


class ElectricalSpecDB:
    def __init__(self, spec_dir: Path = SPEC_DIR) -> None:
        self.spec_dir = spec_dir
        self.pvc = json.loads((spec_dir / "pvc_conduits_cns1302.json").read_text(encoding="utf-8"))
        self.lv = json.loads((spec_dir / "wires_cables_lv_600v.json").read_text(encoding="utf-8"))
        self.mv = json.loads((spec_dir / "wires_cables_mv_xlpe.json").read_text(encoding="utf-8"))
        self.telecom = json.loads((spec_dir / "wires_cables_telecom.json").read_text(encoding="utf-8"))
        self.code = json.loads((spec_dir / "taiwan_electrical_code_ampacity.json").read_text(encoding="utf-8"))

    # --------------------------------------------------------------------------
    # 1. 原廠電線電纜物理規格查表
    # --------------------------------------------------------------------------
    def get_lv_wire(
        self,
        cable_type: str,
        *,
        cores: int = 1,
        nominal_area_mm2: float | None = None,
        solid_dia_mm: float | None = None,
        conductor_type: str | None = None,
        conservative_anomaly_fix: bool = True,
    ) -> dict[str, Any]:
        ctype = cable_type.upper()
        if ctype not in self.lv["cable_types"]:
            raise KeyError(f"Unknown LV cable_type: {cable_type}")

        entry = self.lv["cable_types"][ctype]
        if ctype == "IV":
            if solid_dia_mm is not None:
                for r in entry["solid_conductors"]:
                    if math.isclose(r["conductor_dia_mm"], solid_dia_mm):
                        return dict(r)
            if nominal_area_mm2 is not None:
                for r in entry["stranded_conductors"]:
                    if math.isclose(r["nominal_area_mm2"], nominal_area_mm2):
                        return dict(r)
            raise LookupError(f"IV spec not found: area={nominal_area_mm2}, dia={solid_dia_mm}")

        candidates = [r for r in entry["specifications"] if r["cores"] == cores]
        if solid_dia_mm is not None:
            candidates = [
                r for r in candidates
                if r.get("solid_conductor_dia_mm") is not None
                and math.isclose(r["solid_conductor_dia_mm"], solid_dia_mm)
            ]
        elif nominal_area_mm2 is not None:
            candidates = [
                r for r in candidates
                if r.get("nominal_area_mm2") is not None
                and math.isclose(r["nominal_area_mm2"], nominal_area_mm2)
            ]
        else:
            raise ValueError("Must specify nominal_area_mm2 or solid_dia_mm")

        if conductor_type is not None:
            candidates = [r for r in candidates if r.get("conductor_type") == conductor_type]

        if not candidates:
            raise LookupError(
                f"{ctype} {cores}C spec not found: area={nominal_area_mm2}, dia={solid_dia_mm}, conductor_type={conductor_type}"
            )

        rec = dict(candidates[0])
        if conservative_anomaly_fix and rec.get("catalog_anomaly_note") and rec["approx_outer_dia_mm"] == 33.5:
            rec["approx_outer_dia_mm"] = 38.5
            rec["approx_outer_area_mm2"] = round(math.pi * (38.5 / 2.0) ** 2, 2)
        return rec

    def get_mv_cable(
        self,
        voltage_kv: int,
        *,
        grounded: bool = True,
        cores: int = 1,
        nominal_area_mm2: float,
    ) -> dict[str, Any]:
        sys_key = f"{voltage_kv}kV_{'grounded' if grounded else 'ungrounded'}"
        if sys_key not in self.mv["systems"]:
            raise KeyError(f"Unknown MV system: {sys_key}")
        for r in self.mv["systems"][sys_key]["specifications"]:
            if r["cores"] == cores and math.isclose(r["nominal_area_mm2"], nominal_area_mm2):
                return dict(r)
        raise LookupError(f"{sys_key} {cores}C {nominal_area_mm2}mm² not found")

    # --------------------------------------------------------------------------
    # 2. 《用戶用電設備裝置規則》第 25 條 / 第 362 條 — 低壓安培容量計算
    # --------------------------------------------------------------------------
    @staticmethod
    def count_current_carrying_conductors(
        phase_system: str,
        *,
        circuits_in_conduit: int = 1,
        has_harmonics: bool = False,
    ) -> int:
        """
        依第 25 條第 6 款計算同一導線管或電纜內之載流導線數：
        - 被接地導線(中性線 N)、設備接地導線(E)、控制線、信號線原則不計入。
        - 但 1P3W 或 3P4W 電路中性線有諧波電流存在者，應視為載流導線計入。
        """
        ps = phase_system.upper()
        if ps == "1P2W":
            per_ckt = 2  # 1非接地 + 1被接地回流(單相二線之中性線承載全負載回流電流，實務計2條；即使計2或3皆落於「3以下」同欄)
        elif ps == "1P3W":
            per_ckt = 3 if has_harmonics else 2
        elif ps == "3P3W":
            per_ckt = 3
        elif ps == "3P4W":
            per_ckt = 4 if has_harmonics else 3
        else:
            raise ValueError(f"Unsupported phase_system: {phase_system} (use 1P2W, 1P3W, 3P3W, 3P4W)")
        return per_ckt * circuits_in_conduit

    def _get_lv_insulation_temp(self, cable_type: str) -> int:
        ctype = cable_type.upper()
        if ctype in ("IV", "VV", "VVF", "PVC"):
            return 60
        if ctype in ("HIV", "PE"):
            return 75
        if ctype in ("CV", "XLPE", "FR"):
            return 90
        raise ValueError(f"Unknown cable_type for temperature rating: {cable_type}")

    def _get_ambient_factor_t25_7(self, ambient_temp_c: float, effective_temp_c: int) -> float:
        key = f"factor_{effective_temp_c}c"
        for row in self.code["lv_tables"]["table_25_7_ambient_temp_correction"]:
            if row["temp_min_c"] <= ambient_temp_c <= row["temp_max_c"]:
                val = row[key]
                if val is None:
                    raise ValueError(
                        f"周溫 {ambient_temp_c}°C 超過 {effective_temp_c}°C 額定導線於表二五～七之容許運轉範圍！"
                    )
                return float(val)
        raise ValueError(f"Ambient temperature {ambient_temp_c}°C out of Table 25-7 range")

    def _get_multiconductor_factor_t25_6(self, n_conductors: int) -> float:
        for row in self.code["lv_tables"]["table_25_6_multi_conductor_derating"]:
            if row["min_conductors"] <= n_conductors <= row["max_conductors"]:
                return float(row["factor"])
        return 0.35

    def get_lv_ampacity(
        self,
        cable_type: str,
        *,
        nominal_area_mm2: float | None = None,
        solid_dia_mm: float | None = None,
        wiring_method: str = "metal_conduit_or_cable",
        current_carrying_conductors: int = 3,
        ambient_temp_c: float = 35.0,
        terminal_temp_limit_c: int | None = None,
        tray_has_solid_cover: bool = False,
    ) -> dict[str, Any]:
        """
        依《用戶用電設備裝置規則》第 23 條第 4 款、第 25 條、第 362 條計算低壓導線安培容量。

        wiring_method 支援：
        - "pvc_conduit_strict": PVC管配線（依第25條第3款 & 第23條第4款導線管60°C限制 → 表二五～五）
        - "hdpe_conduit_90c": 額定耐受溫度90°C以上之HDPE管/非金屬可撓管/槽裝設電纜（表二五～三註2 → 最高75°C）
        - "hdpe_conduit_75c": 額定耐受溫度75°C以上之HDPE管/非金屬可撓管/槽裝設電纜（表二五～二註2 → 最高60°C）
        - "metal_conduit_or_cable": 金屬導線管、金屬可撓管、金屬導線槽或電纜配線（表二五～二/三/四）
        - "cable_tray_multicore_touching": 多芯電纜單層無間隔於電纜架（表三六二～一）
        - "cable_tray_multicore_spaced_or_air": 多芯電纜間隔>=1D於電纜架或空氣中（表三六二～二）
        - "cable_tray_singlecore_spaced_1d": 單芯電纜單層間隔>=1D於電纜架（表三六二～三）
        - "cable_tray_singlecore_touching": 單芯電纜單層無間隔於電纜架（表三六二～三 × 0.65 或 0.75）
        - "cable_tray_singlecore_trefoil": 單芯電纜3或4條一束間隔>=2.15D於電纜架（表三六二～四）
        """
        ins_temp = self._get_lv_insulation_temp(cable_type)
        effective_temp = ins_temp
        if terminal_temp_limit_c is not None:
            effective_temp = min(effective_temp, terminal_temp_limit_c)

        wm = wiring_method.lower()
        tray_cover_factor = 1.0
        multi_factor = 1.0

        # A. 導線管 / 電纜一般配線 (表二五～二至表二五～五)
        if wm in ("pvc_conduit_strict", "hdpe_conduit_75c", "hdpe_conduit_90c", "metal_conduit_or_cable"):
            if wm == "pvc_conduit_strict":
                effective_temp = 60
                table_key = "table_25_5_pvc_conduit_60c"
                table_ref = "表二五～五 (PVC管配線 60°C)"
            elif wm == "hdpe_conduit_75c":
                effective_temp = 60
                table_key = "table_25_2_metal_conduit_60c"
                table_ref = "表二五～二註2 (耐溫>=75°C HDPE管/非金屬槽電纜配線 60°C)"
            elif wm == "hdpe_conduit_90c":
                effective_temp = min(effective_temp, 75)
                table_key = "table_25_3_metal_conduit_75c" if effective_temp == 75 else "table_25_2_metal_conduit_60c"
                table_ref = "表二五～三註2 (耐溫>=90°C HDPE管/非金屬槽電纜配線 75°C)" if effective_temp == 75 else "表二五～二 (60°C)"
            else:
                if effective_temp == 90:
                    table_key = "table_25_4_metal_conduit_90c"
                    table_ref = "表二五～四 (金屬管/電纜配線 90°C)"
                elif effective_temp == 75:
                    table_key = "table_25_3_metal_conduit_75c"
                    table_ref = "表二五～三 (金屬管/電纜配線 75°C)"
                else:
                    table_key = "table_25_2_metal_conduit_60c"
                    table_ref = "表二五～二 (金屬管/電纜配線 60°C)"

            rows = self.code["lv_tables"][table_key]["rows"]
            matched = None
            for r in rows:
                if solid_dia_mm is not None and r["solid_dia_mm"] is not None and math.isclose(r["solid_dia_mm"], solid_dia_mm):
                    matched = r
                    break
                if nominal_area_mm2 is not None and r["nominal_area_mm2"] is not None and math.isclose(r["nominal_area_mm2"], nominal_area_mm2):
                    matched = r
                    break
            if matched is None:
                raise LookupError(f"Size area={nominal_area_mm2}, dia={solid_dia_mm} not listed in {table_ref}")

            amps_map = matched["ampacity_by_current_carrying_conductors"]
            n_cc = current_carrying_conductors
            if n_cc <= 3:
                base_amp = amps_map["3_or_less"]
                col_used = "3以下"
            elif n_cc == 4 and amps_map["4"] is not None:
                base_amp = amps_map["4"]
                col_used = "4條 (內建折減)"
            elif 5 <= n_cc <= 6 and amps_map["5_to_6"] is not None:
                base_amp = amps_map["5_to_6"]
                col_used = "5-6條 (內建折減)"
            elif 7 <= n_cc <= 9 and amps_map["7_to_9"] is not None:
                base_amp = amps_map["7_to_9"]
                col_used = "7-9條 (內建折減)"
            else:
                # 第25條第5款 或 4~9條大線徑表內未列時，以「3以下」乘以表二五～六
                base_amp = amps_map["3_or_less"]
                multi_factor = self._get_multiconductor_factor_t25_6(n_cc)
                col_used = f"3以下 × 表二五～六 ({n_cc}條={multi_factor})"

        # B. 電纜架 / 空氣中配線 (第 362 條 表三六二～一至四)
        elif wm.startswith("cable_tray_"):
            if nominal_area_mm2 is None:
                raise ValueError("第 362 條電纜架安培容量表僅適用於 3.5mm² 以上絞線電纜")
            t362 = self.code["lv_tables"]["table_362_cable_tray_and_free_air"]
            temp_col = f"temp_{effective_temp}c_a"

            if wm == "cable_tray_multicore_touching":
                tobj = t362["table_362_1_multicore_tray_touching"]
                table_ref = "表三六二～一 (多芯電纜無間隔於電纜架)"
                if tray_has_solid_cover:
                    tray_cover_factor = 0.95
                if current_carrying_conductors > 3:
                    multi_factor = self._get_multiconductor_factor_t25_6(current_carrying_conductors)
            elif wm == "cable_tray_multicore_spaced_or_air":
                tobj = t362["table_362_2_multicore_air_or_spaced_1d"]
                table_ref = "表三六二～二 (多芯電纜於空氣中或電纜架間隔>=1D)"
                if current_carrying_conductors > 3:
                    multi_factor = self._get_multiconductor_factor_t25_6(current_carrying_conductors)
            elif wm == "cable_tray_singlecore_spaced_1d":
                tobj = t362["table_362_3_singlecore_tray_spaced_1d"]
                table_ref = "表三六二～三 (單芯電纜間隔>=1D於電纜架)"
                if tray_has_solid_cover:
                    tray_cover_factor = 0.92
            elif wm == "cable_tray_singlecore_touching":
                tobj = t362["table_362_3_singlecore_tray_spaced_1d"]
                table_ref = "第362條第2款 + 表三六二～三 (單芯電纜無間隔於電纜架)"
                if nominal_area_mm2 <= 250:
                    tray_cover_factor = 0.60 if tray_has_solid_cover else 0.65
                else:
                    tray_cover_factor = 0.70 if tray_has_solid_cover else 0.75
            elif wm == "cable_tray_singlecore_trefoil":
                tobj = t362["table_362_4_singlecore_trefoil_tray_spaced_2_15d"]
                table_ref = "表三六二～四 (單芯電纜3~4條成束間隔>=2.15D於電纜架)"
                if tray_has_solid_cover:
                    tray_cover_factor = 0.92
            else:
                raise ValueError(f"Unknown cable_tray wiring_method: {wiring_method}")

            matched = next((r for r in tobj["rows"] if math.isclose(r["nominal_area_mm2"], nominal_area_mm2)), None)
            if matched is None:
                raise LookupError(f"Size {nominal_area_mm2}mm² not listed in {table_ref}")
            base_amp = matched[temp_col]
            col_used = f"{effective_temp}°C"
        else:
            raise ValueError(f"Unsupported wiring_method: {wiring_method}")

        amb_factor = self._get_ambient_factor_t25_7(ambient_temp_c, effective_temp)
        final_amp = round(base_amp * multi_factor * tray_cover_factor * amb_factor, 2)

        return {
            "cable_type": cable_type.upper(),
            "insulation_max_temp_c": ins_temp,
            "effective_temp_rating_c": effective_temp,
            "wiring_method": wiring_method,
            "regulation_table": table_ref,
            "column_used": col_used,
            "base_ampacity_35c_a": base_amp,
            "multiconductor_factor": multi_factor,
            "tray_installation_factor": tray_cover_factor,
            "ambient_temp_c": ambient_temp_c,
            "ambient_temp_factor": amb_factor,
            "allowable_ampacity_a": final_amp,
        }

    # --------------------------------------------------------------------------
    # 3. 《用戶用電設備裝置規則》第 906 / 908 條 — 高壓 15kV / 25kV 安培容量計算
    # --------------------------------------------------------------------------
    def get_mv_ampacity(
        self,
        voltage_kv: int,
        *,
        nominal_area_mm2: float,
        installation: str = "underground_3x1c_in_duct",
        duct_count: int = 1,
        environment_temp_c: float | None = None,
    ) -> dict[str, Any]:
        """
        依第 906 條與第 908 條（表九○六、表九○八～一至九）計算 15kV / 25kV 高壓 XLPE 電纜安培容量。

        installation 支援：
        - "underground_1c_per_duct": 表九○八～一（單芯每孔1條，duct_count 支援 3 / 6 / 9）
        - "underground_3c_per_duct": 表九○八～二（三芯每孔1回線，duct_count 支援 1 / 3 / 6）
        - "underground_3x1c_in_duct": 表九○八～三（單芯三條一回線穿同一管，duct_count 支援 1 / 3 / 6）
        - "air_3c": 表九○八～四（三芯架設於空氣中）
        - "air_1c_isolated": 表九○八～五（單芯分離架設於空氣中）
        - "air_1c_trefoil": 表九○八～六（單芯三條一束架設於空氣中）
        - "conduit_in_air_3c": 表九○八～七（三芯裝設於空氣中單一導線管）
        - "conduit_in_air_3x1c": 表九○八～八（單芯三條裝設於空氣中單一導線管）
        """
        min_map = self.code["mv_tables"]["table_906_min_cable_size_mm2"]
        min_area = min_map.get(f"{voltage_kv}kV", 30)
        meets_min_size = nominal_area_mm2 >= min_area

        band = self.code["mv_tables"]["voltage_band_5001_to_35000v_90c"]
        is_underground = installation.startswith("underground_")
        default_temp = 20.0 if is_underground else 35.0
        env_temp = default_temp if environment_temp_c is None else environment_temp_c

        table_map = {
            "underground_1c_per_duct": ("table_908_1_1c_underground_1_per_duct", f"{duct_count}_ducts_a", "表九○八～一"),
            "underground_3c_per_duct": ("table_908_2_3c_underground_1_circuit_per_duct", f"{duct_count}_duct{'s' if duct_count > 1 else ''}_a", "表九○八～二"),
            "underground_3x1c_in_duct": ("table_908_3_1c_three_in_one_underground_duct", f"{duct_count}_duct{'s' if duct_count > 1 else ''}_a", "表九○八～三"),
            "air_3c": ("table_908_4_3c_in_air", "ampacity_a", "表九○八～四"),
            "air_1c_isolated": ("table_908_5_1c_in_air_isolated", "ampacity_a", "表九○八～五"),
            "air_1c_trefoil": ("table_908_6_1c_trefoil_in_air", "ampacity_a", "表九○八～六"),
            "conduit_in_air_3c": ("table_908_7_3c_single_conduit_in_air", "ampacity_a", "表九○八～七"),
            "conduit_in_air_3x1c": ("table_908_8_1c_three_in_single_conduit_in_air", "ampacity_a", "表九○八～八"),
        }
        if installation not in table_map:
            raise ValueError(f"Unsupported MV installation: {installation}")

        tkey, col_key, tref = table_map[installation]
        tobj = band[tkey]
        if col_key not in tobj:
            raise ValueError(f"Invalid duct_count={duct_count} for {tref}")

        if nominal_area_mm2 not in tobj["sizes_mm2"]:
            raise LookupError(f"Size {nominal_area_mm2}mm² not listed in {tref}")
        idx = tobj["sizes_mm2"].index(nominal_area_mm2)
        base_amp = tobj[col_key][idx]

        # 表九○八～九 溫度修正
        temp_factor = 1.0
        if (is_underground and env_temp > 20) or (not is_underground and env_temp != 35):
            matched_t = None
            for r in self.code["mv_tables"]["table_908_9_mv_temp_correction"]:
                if r["temp_min_c"] <= env_temp <= r["temp_max_c"]:
                    matched_t = r["underground_factor" if is_underground else "air_or_conduit_in_air_factor"]
                    break
            if matched_t is None:
                raise ValueError(f"Environment temperature {env_temp}°C out of Table 908-9 range")
            temp_factor = float(matched_t)

        return {
            "voltage_kv": voltage_kv,
            "nominal_area_mm2": nominal_area_mm2,
            "min_legal_area_mm2_table_906": min_area,
            "complies_with_table_906": meets_min_size,
            "regulation_table": tref,
            "installation": installation,
            "duct_count": duct_count if is_underground else None,
            "base_ampacity_a": base_amp,
            "environment_temp_c": env_temp,
            "temp_correction_factor": temp_factor,
            "allowable_ampacity_a": round(base_amp * temp_factor, 2),
        }

    # --------------------------------------------------------------------------
    # 4. 設備接地導線 (表九三～二)、電壓降 (第 7 條) 與 PVC 管選管 (第 328 / 343 條)
    # --------------------------------------------------------------------------
    def select_equipment_grounding_conductor(self, ocpd_rating_a: float) -> dict[str, Any]:
        """依第 93 條及表九三～二，根據過電流保護裝置額定電流 (AT) 選定最小銅質設備接地線 (E)。"""
        for row in self.code["lv_tables"]["table_93_2_equipment_grounding_conductor"]:
            if ocpd_rating_a <= row["max_ocpd_rating_a"]:
                return dict(row)
        return dict(self.code["lv_tables"]["table_93_2_equipment_grounding_conductor"][-1])

    def calculate_voltage_drop(
        self,
        *,
        current_a: float,
        length_m: float,
        voltage_v: float,
        phase_system: str = "3P4W",
        r20_ohm_per_km: float,
        operating_temp_c: float = 60.0,
        reactance_ohm_per_km: float = 0.09,
        power_factor: float = 0.85,
        parallel_sets: int = 1,
        limit_pct: float = 3.0,
    ) -> dict[str, Any]:
        """
        依第 7 條檢核電壓降（幹線 <=3%，分路 <=3%，合計 <=5%）。
        採用太平洋電纜型錄之 20°C 最大直流電阻換算至運轉溫度，並計入管路感抗 X。
        """
        ps = phase_system.upper()
        k_phase = math.sqrt(3.0) if ps in ("3P3W", "3P4W") else 2.0
        r_op = r20_ohm_per_km * (1.0 + 0.00393 * (operating_temp_c - 20.0))
        sin_theta = math.sqrt(max(0.0, 1.0 - power_factor ** 2))
        z_eff = (r_op * power_factor + reactance_ohm_per_km * sin_theta) / max(1, parallel_sets)
        v_drop = k_phase * current_a * (length_m / 1000.0) * z_eff
        v_drop_pct = (v_drop / voltage_v) * 100.0
        return {
            "voltage_drop_v": round(v_drop, 2),
            "voltage_drop_pct": round(v_drop_pct, 2),
            "limit_pct": limit_pct,
            "complies_with_art7": v_drop_pct <= limit_pct,
            "r_operating_ohm_per_km": round(r_op, 4),
        }

    def recommend_pvc_conduit(
        self,
        items: list[dict[str, Any]],
        *,
        series: tuple[str, ...] = ("CNS1302_standard", "CNS1302_E"),
        max_fill_override: float | None = None,
        min_nominal_mm: int = 16,
        enforce_table_343_4_official_area: bool = True,
    ) -> dict[str, Any]:
        """
        依《用戶用電設備裝置規則》第 343 條、表三四三～四及表三二八～八，推薦最小合規 CNS 1302 PVC 管徑。
        - 1 條導線/電纜：53%
        - 2 條導線/電纜：31%
        - 超過 2 條（含中性線 N 及設備接地線 E）：40%（並同步對照官方表三四三～四之 40% 容許截面積上限！）
        """
        total_count = sum(int(i["count"]) for i in items)
        if total_count <= 0:
            raise ValueError("Total cable/wire count must be >= 1")

        total_cable_area = sum(
            math.pi * (float(i["outer_dia_mm"]) / 2.0) ** 2 * int(i["count"])
            for i in items
        )
        max_single_od = max(float(i["outer_dia_mm"]) for i in items)

        if max_fill_override is not None:
            fill_limit = max_fill_override
        elif total_count == 1:
            fill_limit = 0.53
        elif total_count == 2:
            fill_limit = 0.31
        else:
            fill_limit = 0.40

        official_40_map = {
            r["nominal_conduit_mm"]: r["area_40pct_mm2"]
            for r in self.code["lv_tables"]["table_343_4_pvc_conduit_official_area"]
        }

        candidates = [
            c for c in self.pvc["conduits"]
            if c["series"] in series and c["nominal_size_mm"] >= min_nominal_mm
        ]
        candidates.sort(key=lambda c: c["approx_inner_area_mm2"])

        for c in candidates:
            if c["approx_inner_dia_mm"] <= max_single_od:
                continue
            allowable_area = c["approx_inner_area_mm2"] * fill_limit
            if (
                enforce_table_343_4_official_area
                and c["series"] == "CNS1302_standard"
                and math.isclose(fill_limit, 0.40)
                and c["nominal_size_mm"] in official_40_map
            ):
                allowable_area = min(allowable_area, float(official_40_map[c["nominal_size_mm"]]))

            if total_cable_area <= allowable_area:
                actual_fill = total_cable_area / c["approx_inner_area_mm2"]
                return {
                    "recommended_conduit": c,
                    "total_conductor_or_cable_count": total_count,
                    "total_cable_outer_area_mm2": round(total_cable_area, 2),
                    "allowable_area_mm2": round(allowable_area, 2),
                    "fill_limit_ratio": fill_limit,
                    "actual_fill_ratio": round(actual_fill, 4),
                    "actual_fill_percent": round(actual_fill * 100, 2),
                }

        raise LookupError(
            f"單一 PVC 管無法容納總外截面積 {total_cable_area:.2f} mm² (占積率上限 {fill_limit*100:.0f}%)，請改採多管並聯配置。"
        )

    # --------------------------------------------------------------------------
    # 5. 單線圖迴路一站式自動選線、選斷路器、選接地線、選 PVC 管與壓降檢核
    # --------------------------------------------------------------------------
    def design_lv_circuit(
        self,
        *,
        load_current_a: float,
        voltage_v: float = 380.0,
        phase_system: str = "3P4W",
        cable_type: str = "CV",
        use_multicore_cable: bool = False,
        wiring_method: str = "metal_conduit_or_cable",
        terminal_temp_limit_c: int | None = 75,
        is_continuous: bool = True,
        is_motor: bool = False,
        has_harmonics: bool = False,
        ambient_temp_c: float = 35.0,
        length_m: float = 30.0,
        power_factor: float = 0.85,
        max_vdrop_pct: float = 3.0,
        ground_wire_type: str = "IV",
    ) -> dict[str, Any]:
        """
        輸入單線圖迴路負載條件，依台灣《用戶用電設備裝置規則》全自動完成：
        1. 設計電流計算 (第19/38/50條 連續負載或電動機 × 1.25)
        2. 過電流保護斷路器 AT 選定 (第79條)
        3. 相線/中性線最小合規線徑選定（同時滿足第19條最小線徑、第25/362條修正後安培容量、第79條保護協調及第7條電壓降限制；大電流自動依第22條以 >=50mm² 並聯！）
        4. 設備接地線 E 選定 (第93條 表九三～二)
        5. CNS 1302 PVC 導管管徑選定 (第343條 表三四三～四 & 表三二八～八)
        6. 單線圖標準工程標註字串輸出
        """
        multiplier = 1.25 if (is_continuous or is_motor) else 1.0
        design_current_a = round(load_current_a * multiplier, 2)

        std_breakers = self.code["design_rules"]["overcurrent_protection_art79"]["standard_breaker_at_ratings"]
        breaker_at = next((b for b in std_breakers if b >= design_current_a), None)
        if breaker_at is None:
            raise ValueError(f"Design current {design_current_a}A exceeds standard LV breaker table (6300A)")

        ps = phase_system.upper()
        total_circuit_conductors = {"1P2W": 2, "1P3W": 3, "3P3W": 3, "3P4W": 4}[ps]
        n_cc = self.count_current_carrying_conductors(ps, circuits_in_conduit=1, has_harmonics=has_harmonics)
        poles = {"1P2W": 1, "1P3W": 2, "3P3W": 3, "3P4W": 3}[ps]  # 或 2P/4P

        # 依第19條分路最小絞線截面積 >= 3.5 mm²
        candidate_areas = [3.5, 5.5, 8, 14, 22, 30, 38, 50, 60, 80, 100, 125, 150, 200, 250, 325, 400, 500]
        small_caps = {3.5: 20, 5.5: 30}

        selected = None
        for parallel_sets in range(1, 9):
            for area in candidate_areas:
                # 第22條：50mm² 以上始得並聯
                if parallel_sets > 1 and area < 50:
                    continue
                # 第79條第2項：3.5mm² <=20A, 5.5mm² <=30A
                if parallel_sets == 1 and area in small_caps and breaker_at > small_caps[area]:
                    continue

                cores_lookup = total_circuit_conductors if use_multicore_cable else 1
                try:
                    wire_spec = self.get_lv_wire(cable_type, cores=cores_lookup, nominal_area_mm2=area)
                    amp_info = self.get_lv_ampacity(
                        cable_type,
                        nominal_area_mm2=area,
                        wiring_method=wiring_method,
                        current_carrying_conductors=n_cc,
                        ambient_temp_c=ambient_temp_c,
                        terminal_temp_limit_c=terminal_temp_limit_c,
                    )
                except LookupError:
                    continue

                total_ampacity = round(amp_info["allowable_ampacity_a"] * parallel_sets, 2)
                if total_ampacity < design_current_a:
                    continue

                # 第79條過電流保護協調：breaker_at <= total_ampacity，或 <=800A 時得高一級標準額定
                if breaker_at > total_ampacity:
                    if breaker_at > 800 or is_motor:
                        if not is_motor:
                            continue
                    else:
                        prev_std = max([b for b in std_breakers if b < breaker_at], default=0)
                        if total_ampacity <= prev_std:
                            continue

                r20 = (
                    wire_spec.get("max_dc_resistance_20c_ohm_per_km")
                    or wire_spec.get("conductor_resistance_20c_ohm_per_km")
                    or _FALLBACK_CU_R20_OHM_PER_KM[area]
                )
                vd = self.calculate_voltage_drop(
                    current_a=load_current_a,
                    length_m=length_m,
                    voltage_v=voltage_v,
                    phase_system=ps,
                    r20_ohm_per_km=r20,
                    operating_temp_c=amp_info["effective_temp_rating_c"],
                    power_factor=power_factor,
                    parallel_sets=parallel_sets,
                    limit_pct=max_vdrop_pct,
                )
                if not vd["complies_with_art7"]:
                    continue

                selected = (parallel_sets, area, wire_spec, amp_info, total_ampacity, vd)
                break
            if selected is not None:
                break

        if selected is None:
            raise LookupError(f"無法在 8 並聯 × 500mm² 內找到滿足 {load_current_a}A / 壓降<={max_vdrop_pct}% 之規格")

        parallel_sets, area, wire_spec, amp_info, total_ampacity, vd = selected

        # 第93條 表九三～二 設備接地導線 (每管均須完整配置一條，第22條第3款)
        egc_rule = self.select_equipment_grounding_conductor(breaker_at)
        egc_area = egc_rule["copper_stranded_mm2"]
        egc_spec = self.get_lv_wire(ground_wire_type, cores=1, nominal_area_mm2=egc_area)

        # 每管穿線組合與 CNS 1302 PVC 管徑計算
        if use_multicore_cable:
            conduit_items = [
                {"outer_dia_mm": wire_spec["approx_outer_dia_mm"], "count": 1, "label": f"{total_circuit_conductors}C-{area:g}mm² {cable_type.upper()}"},
                {"outer_dia_mm": egc_spec["approx_outer_dia_mm"], "count": 1, "label": f"E-{egc_area:g}mm² {ground_wire_type.upper()}"},
            ]
            wire_Part = f"1×{total_circuit_conductors}C-{area:g}mm² {cable_type.upper()}"
        else:
            conduit_items = [
                {"outer_dia_mm": wire_spec["approx_outer_dia_mm"], "count": total_circuit_conductors, "label": f"1C-{area:g}mm² {cable_type.upper()}"},
                {"outer_dia_mm": egc_spec["approx_outer_dia_mm"], "count": 1, "label": f"E-{egc_area:g}mm² {ground_wire_type.upper()}"},
            ]
            wire_Part = f"{total_circuit_conductors}×1C-{area:g}mm² {cable_type.upper()}"

        conduit_res = self.recommend_pvc_conduit(conduit_items)
        conduit_code = conduit_res["recommended_conduit"]["code"]
        conduit_inch = conduit_res["recommended_conduit"]["nominal_size_inch"]

        if parallel_sets == 1:
            sld_label = f"{poles}P-{breaker_at}AT, {wire_Part}, E-{egc_area:g}mm² {ground_wire_type.upper()} ({conduit_code}mmφ PVC)"
        else:
            sld_label = (
                f"{poles}P-{breaker_at}AT, {parallel_sets}×[{wire_Part}, E-{egc_area:g}mm² {ground_wire_type.upper()} ({conduit_code}mmφ PVC)]"
            )

        return {
            "sld_annotation": sld_label,
            "load_current_a": load_current_a,
            "design_required_current_a": design_current_a,
            "breaker_poles": poles,
            "breaker_rating_at": breaker_at,
            "parallel_conduit_sets": parallel_sets,
            "selected_conductor_area_mm2": area,
            "per_set_ampacity_a": amp_info["allowable_ampacity_a"],
            "total_allowable_ampacity_a": total_ampacity,
            "ampacity_calculation_detail": amp_info,
            "equipment_grounding_conductor_mm2": egc_area,
            "voltage_drop_detail": vd,
            "conduit_per_set_detail": {
                "nominal_code_mm": conduit_code,
                "nominal_inch": conduit_inch,
                "inner_dia_mm": conduit_res["recommended_conduit"]["approx_inner_dia_mm"],
                "total_cable_area_mm2": conduit_res["total_cable_outer_area_mm2"],
                "allowable_area_mm2": conduit_res["allowable_area_mm2"],
                "actual_fill_percent": conduit_res["actual_fill_percent"],
            },
        }


if __name__ == "__main__":
    db = ElectricalSpecDB()

    print("=== 測試 1：原廠型錄 vs《用戶用電設備裝置規則》第 25 條安培容量對比 (14mm²) ===")
    iv14_cat = db.get_lv_wire("IV", nominal_area_mm2=14)
    iv14_pvc = db.get_lv_ampacity("IV", nominal_area_mm2=14, wiring_method="pvc_conduit_strict")
    cv14_pvc_strict = db.get_lv_ampacity("CV", nominal_area_mm2=14, wiring_method="pvc_conduit_strict")
    cv14_term75 = db.get_lv_ampacity("CV", nominal_area_mm2=14, wiring_method="metal_conduit_or_cable", terminal_temp_limit_c=75)
    cv14_metal90 = db.get_lv_ampacity("CV", nominal_area_mm2=14, wiring_method="metal_conduit_or_cable", terminal_temp_limit_c=None)
    print(f"  太平洋 IV 型錄自由空氣值 : {iv14_cat['allowable_current_a']} A")
    print(f"  法規 IV 穿 PVC 管 (60°C) : {iv14_pvc['allowable_ampacity_a']} A [{iv14_pvc['regulation_table']}]")
    print(f"  法規 CV 穿 PVC 管 (嚴格60°C): {cv14_pvc_strict['allowable_ampacity_a']} A [{cv14_pvc_strict['regulation_table']}]")
    print(f"  法規 CV 金屬管/電纜(端子75°C): {cv14_term75['allowable_ampacity_a']} A [{cv14_term75['regulation_table']}]")
    print(f"  法規 CV 金屬管/電纜(全額90°C): {cv14_metal90['allowable_ampacity_a']} A [{cv14_metal90['regulation_table']}]")

    print("\n=== 測試 2：低壓三相四線 380V 空調主幹線自動設計 (連續負載 110A，長度 45m，周溫 40°C) ===")
    ckt1 = db.design_lv_circuit(
        load_current_a=110,
        voltage_v=380,
        phase_system="3P4W",
        cable_type="CV",
        wiring_method="metal_conduit_or_cable",
        terminal_temp_limit_c=75,
        is_continuous=True,
        ambient_temp_c=40,
        length_m=45,
        power_factor=0.85,
        max_vdrop_pct=3.0,
    )
    print(f"  單線圖標註: {ckt1['sld_annotation']}")
    print(f"  設計電流={ckt1['design_required_current_a']}A, 修正後容許安培={ckt1['total_allowable_ampacity_a']}A, 壓降={ckt1['voltage_drop_detail']['voltage_drop_pct']}% (<=3%), 管占積率={ckt1['conduit_per_set_detail']['actual_fill_percent']}%")

    print("\n=== 測試 3：消防排煙機耐燃迴路自動設計 (3P3W 220V 電動機 42A，FR 3C 多芯電纜，長度 85m) ===")
    ckt2 = db.design_lv_circuit(
        load_current_a=42,
        voltage_v=220,
        phase_system="3P3W",
        cable_type="FR",
        use_multicore_cable=True,
        wiring_method="metal_conduit_or_cable",
        terminal_temp_limit_c=75,
        is_continuous=False,
        is_motor=True,
        ambient_temp_c=35,
        length_m=85,
        power_factor=0.85,
        max_vdrop_pct=3.0,
    )
    print(f"  單線圖標註: {ckt2['sld_annotation']}")
    print(f"  設計電流={ckt2['design_required_current_a']}A, 容許安培={ckt2['total_allowable_ampacity_a']}A, 壓降={ckt2['voltage_drop_detail']['voltage_drop_pct']}%, 管占積率={ckt2['conduit_per_set_detail']['actual_fill_percent']}%")

    print("\n=== 測試 4：高壓 22.8kV (選用 25kV XLPE) 地下進屋線檢核 (38mm², 單芯三條同管 1回線, 土壤 28°C) ===")
    mv_amp = db.get_mv_ampacity(25, nominal_area_mm2=38, installation="underground_3x1c_in_duct", duct_count=1, environment_temp_c=28)
    mv_cable = db.get_mv_cable(25, grounded=True, cores=1, nominal_area_mm2=38)
    mv_pvc = db.recommend_pvc_conduit([{"outer_dia_mm": mv_cable["approx_outer_dia_mm"], "count": 3}])
    print(f"  表九○六最小線徑檢核: {mv_amp['complies_with_table_906']} (法定最小 {mv_amp['min_legal_area_mm2_table_906']}mm²)")
    print(f"  基準安培={mv_amp['base_ampacity_a']}A × 土壤28°C係數 {mv_amp['temp_correction_factor']} -> 容許電流={mv_amp['allowable_ampacity_a']}A [{mv_amp['regulation_table']}]")
    print(f"  推薦高壓 PVC 管徑: {mv_pvc['recommended_conduit']['code']}mm ({mv_pvc['recommended_conduit']['nominal_size_inch']}, 占積率 {mv_pvc['actual_fill_percent']}%)")
