# 單線圖與 AutoCAD 圖檔 AI 結構化知識庫與解析程式引擎 (`sld_knowledge_base`)

本模組將雲端硬碟「**單線圖自動生成工具參考資料**」內全部 **11 份單線圖與 CAD 圖檔**（1 份 AutoCAD 2018 `.dwg` 原生檔 + 10 份工程單線圖 `.pdf`，合計 **180 頁圖面/配置視埠**）完整解析為 AI 與 Python 可直接讀取、查詢、拓樸推導、CAD 圖塊重建與自動轉出 `.dxf`/`.lsp`/`.xlsx` 的結構化程式庫。

---

## 1. 解析範圍與統計總覽

| 結構化檔案 | 對應雲端原始圖檔 | 工程顧問 / 單線圖範式 | 解析規模 |
| :--- | :--- | :--- | :--- |
| `sld_corpus_index.json` | 全部 11 份檔案總索引 | 四大台灣公共工程單線圖範式 | **1,380** 筆主分路紀錄、**318** 項電氣符號/ANSI電驛 |
| `cad_dwg_J003_008.json` | `J-003-008_電力系統單線圖.dwg`<br>`第一版核定版.pdf` | **巨廷工程顧問**（北水局石門至新竹聯通管外站獨立配電盤 `LCP301~304` 與順水流改編 `CB8~CB14`） | **28** 個圖層、**39** 種真實 CAD 圖塊向量幾何、**7** 組出圖視埠、**16** 組模型空間單線圖分區（**290** 筆欄位紀錄 + 里程對照表） |
| `sld_nantai_water_plant.json` | `南台中淨水廠建築單線圖.pdf` | **黎明工程顧問**（台水南臺中淨水場建築多階層動力/照明/ATS配電系統 `AE1-04~06`） | **15** 面配電盤（`FMP/E1P/1P/1R/KP/EP/FP/1P1/1R1/2P~4R`）、**156** 條主/子分路、完整電源階層樹 |
| `sld_niaozuitan_lake.json` | `鳥嘴潭單線圖.pdf` (全 36 頁) | **中興工程顧問**（中水局鳥嘴潭人工湖操作機房 `MP` + 環湖路燈 `LP` + 34 座閘門/蝶閥 `LCP`） | **53** 項圖例與 **31** 條規範、**44** 面單線圖盤（**355** 分路）+ **41** 面 `DEE-061~072` 分相 VA 與遠距壓降計算表（**337** 分路，164 組分相加總 100% 校驗通過） |
| `sld_hydro_plants_01_07.json` | `01.石圳聯通管...pdf` (17頁)<br>`02~07.集集南岸...pdf` (6冊×18頁) | **南寧工程**（台電小水力發電第一期 7 座廠站 11.4kV 併網 / 6.6kV 水輪發電機 / 所內交直流與 UPS 系統） | **195** 項標準電氣符號 + **31** 項 ANSI 保護電驛、**7** 座水力電廠高低壓併網架構、**20** 套所內盤與昇位圖（**242** 條分路） |
| `sld_engine.py` | Python 核心查詢與轉換引擎 | `SLDKnowledgeDB` + `parse_taiwan_cable_notation` | 跨專案統一物件模型、管線語法解析、真實 DWG 圖塊注入 `ezdxf`、對接 `calc_engine` 與 `dxf_generator` |
| `cad_sld_parser.py` | Python 自動化圖檔解析器 | `AutoCADSLDParser` | 可對未來新增之 `.dwg`、`.dxf` 或向量 `.pdf` 自動提取圖層、圖塊、視埠與直齊式負載表 |

---

## 2. DWG 模型空間深層結構解碼（`J-003-008_電力系統單線圖.dwg`）

透過 `LibreDWG` + `ezdxf` 幾何座標聚類解析，完整還原了單看 PDF 無法得知的設計演進脈絡（模型空間內共排列 **16 組** `78.66 × 49.87` 單線圖區塊）：
1. **初始合併母版（1 組）**：`Cell #01 ("LCP301"~"LCP304")`。
2. **《第一版核定版.pdf》對應原版（6 組）**：`LCP301` (`Cell #05`)、`LCP301-1` (`Cell #10`)、`LCP302` (`Cell #06`)、`LCP302-1` (`Cell #11`)、`LCP303` (`Cell #07`)、`LCP304` (`Cell #12`)。
3. **超音波流量計移設拆分過渡版（2 組）**：`LCP304-1` (`Cell #14`) 與拆分後 `LCP304(修)` (`Cell #15`)。
4. **最新圖紙空間正式出圖視埠（7 組，依順水流方向重新編號 `CB8`～`CB14`）**：
   - `J003(CB8)` ← 原 `LCP301-1` (`2K+700.00` ~ `2K+711.08`)
   - `J004(CB9)` ← 原 `LCP301` (`3K+188.55` ~ `3K+235.47`，並依修訂雲線於減壓閥後端新增壓力計、以 3kVA TR 滿載修正總容量)
   - `J005(CB10)` ← 原 `LCP302-1` (`4K+897.27`)
   - `J006(CB11)` ← 原 `LCP302` (`5K+196.77` ~ `5K+243.18`)
   - `J007(CB12)` ← 原 `LCP303` (`6K+913.00` ~ `6K+932.00`)
   - `J008(CB13)` ← 原 `LCP304-1` (`7K+468.41` ~ `7K+474.10`，超音波水量計獨立監控站)
   - `J008-1(CB14)` ← 原 `LCP304` 拆分後 (`8K+035.00` ~ `8K+108.93`)

---

## 3. 快速呼叫範例（Python API 與 CLI）

### (A) Python 程式內直接操作單線圖知識庫

```python
import ezdxf
from sld_knowledge_base import SLDKnowledgeDB, parse_taiwan_cable_notation
from calc_engine import calculate_project
from dxf_generator import generate_dxf

db = SLDKnowledgeDB()

# 1. 查詢任一專案配電盤（跨 DWG / 南台中 / 鳥嘴潭 / 水力電廠統一介面）
cb9 = db.get_panel("CB9", project="dwg_j003_008")
mp11 = db.get_panel("MP11", project="niaozuitan")
p1 = db.get_panel("1P", project="nantai")

# 2. 解析台灣四大工程顧問不同寫法的電纜與導管標示字串
print(parse_taiwan_cable_notation("(3-1C XLPE 30mm²,E14mm²)∮52"))      # 巨廷
print(parse_taiwan_cable_notation("FR CABLE 5.5X4 (E39) E5.5"))        # 黎明 (EMT管 E39 + 接地 E5.5)
print(parse_taiwan_cable_notation("4/C 30SQ XLPE, 1-8SQ(E), 80φ"))     # 中興
print(parse_taiwan_cable_notation("15kV XLPE 325mm² 1/C"))             # 南寧高壓

# 3. 查詢配電系統上下游拓樸樹 (Power Hierarchy DAG)
tree_edges = db.get_power_tree("nantai")

# 4. 查詢電氣符號、真實 CAD 圖塊或 ANSI 保護電驛 (共 318 項)
print(db.lookup_symbol("87G"))    # 發電機差動保護電驛
print(db.lookup_symbol("E8016"))  # J-003-008.dwg 漏電斷路器圖塊

# 5. 將 J-003-008.dwg 的 39 種真實 CAD 圖塊幾何 1:1 注入新的 ezdxf 圖面
doc = ezdxf.new("R2018")
registered = db.register_authentic_dwg_blocks(doc)

# 6. 將解析出的配電盤直接轉為 sld-cad-tool 計算模型並重新產出 AutoCAD LT 2025 A3 DXF
proj_input = db.to_calc_engine_project("CB9", project="dwg_j003_008")
calc_result = calculate_project(proj_input)
generate_dxf(calc_result, "/tmp/CB9_regenerated.dxf")
```

### (B) 命令列直接查詢與轉檔

```bash
# 檢視全部 11 份雲端檔案解析統計
python3 -m sld_knowledge_base.sld_engine --summary

# 列出所有已解析配電盤
python3 -m sld_knowledge_base.sld_engine --list-panels

# 查詢特定配電盤所有分路細節
python3 -m sld_knowledge_base.sld_engine --panel CB9 --project dwg_j003_008
python3 -m sld_knowledge_base.sld_engine --panel 1P --project nantai
python3 -m sld_knowledge_base.sld_engine --panel MP31 --project niaozuitan

# 查詢水力發電廠 11.4kV/6.6kV 高壓與水輪發電機組規格
python3 -m sld_knowledge_base.sld_engine --hydro-station 石圳
python3 -m sld_knowledge_base.sld_engine --hydro-station 沉沙池

# 解析新的 .dwg / .dxf / .pdf 單線圖檔
python3 -m sld_knowledge_base.cad_sld_parser /path/to/new_drawing.dwg -o parsed.json
```
