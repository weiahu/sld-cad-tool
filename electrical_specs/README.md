# 電線電纜、PVC 導管與台灣《用戶用電設備裝置規則》結構化計算知識庫

本目錄整合雲端硬碟「**單線圖自動生成工具參考資料**」之太平洋電線電纜（10 份 PDF）、南亞 CNS 1302 硬質 PVC 電線導管（1 份 PDF）以及全國法規資料庫最新修正版（民國 115 年 11 月 4 日）**《用戶用電設備裝置規則》**官方安培容量與設計附表。

## 檔案架構

| 檔案名稱 | 內容說明 | 規模 |
| :--- | :--- | :---: |
| `catalog_index.json` | 總目錄索引、檔案清單與工程防呆註記 (v1.1.0) | — |
| `pvc_conduits_cns1302.json` | 南亞 CNS 1302 硬質 UPVC 電線導管（標準管 `13`~`150`、`E200`、`ES-1` 薄管 `80`~`150`） | 17 筆 |
| `wires_cables_lv_600v.json` | 太平洋 600V 低壓系列：`IV`、`VVF`、`VV`、`CV` (1C~4C)、`FR` 耐燃電纜 (1C~4C) | 305 筆 |
| `wires_cables_mv_xlpe.json` | 太平洋 `15kV` 與 `25kV` 交連聚乙烯電力電纜（接地 / 非接地系統，1C / 3C） | 100 筆 |
| `wires_cables_telecom.json` | 太平洋電信與數位弱電系列：屋內電纜、數位電纜、引進線、無遮蔽電纜 | 73 筆 |
| `taiwan_electrical_code_ampacity.json` | 《用戶用電設備裝置規則》(115.11.04) 低壓安培容量（表二五～一至七）、電纜架（表三六二～一至四）、接地線（表九三～二）、導線管占積率（表三二八～八、表三四三～四）、高壓電纜安培容量（表九○六、表九○八～一至九）及設計條文規則 | 20 組附表與規則 |
| `sld_spec_lookup.py` | Python 單線圖自動選線、安培容量折減、壓降檢核、接地線與 PVC 選管引擎 (`ElectricalSpecDB`) | — |

## 快速呼叫範例（單線圖迴路一站式自動設計）

```python
from sld_spec_lookup import ElectricalSpecDB

db = ElectricalSpecDB()

# 自動完成：1.25倍連續負載 -> NFB額定(第79條) -> 周溫修正安培容量(第25條)
#          -> 電壓降<=3%檢核(第7條) -> 設備接地線(表九三～二) -> PVC管徑(表三四三～四)
ckt = db.design_lv_circuit(
    load_current_a=110,
    voltage_v=380,
    phase_system="3P4W",
    cable_type="CV",
    wiring_method="metal_conduit_or_cable",
    terminal_temp_limit_c=75,  # 第23條第4款：考慮一般斷路器端子 75°C 溫升限制
    is_continuous=True,
    ambient_temp_c=40,
    length_m=45,
    power_factor=0.85,
    max_vdrop_pct=3.0,
)
print(ckt["sld_annotation"])
# 輸出: 3P-150AT, 4×1C-60mm² CV, E-14mm² IV (52mmφ PVC)
```
