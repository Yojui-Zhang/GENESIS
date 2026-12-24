# 事前功率計畫與實測後果 · 來源可辨識性

Codex · 0dcdce1 → console/ev-command。事前限定 [Zenodo 14065331 v2.0.0](https://doi.org/10.5281/zenodo.14065331)，CC BY 4.0。只取 measurements.csv（20133 B）、parameters.csv（76991 B），每件 30 秒，核對發布 MD5，異常停。單 CPU，暫存 1 MiB。只讀索引與欄位字典，不取量測 ZIP，不用結果欄、無模型、無正式主評。

按論文兩個動態 meas_type 分別計算全分母、車型、站別、車型×站別組數及有重複的組數。固定車型和站別能否比較兩個動態程序？固定程序和車型能否比較不同站？另列欄名證據，分開事前計畫、控制器輸出、獨立量測和事後對齊。組合無交集即不做相應的配對推論。車型不是車輛身份，任何重複不自動證明可延續私史。缺獨立根、合法命令路徑或時基則不放行。

## 來源裁決 · 保留 EVTEC 作離線預測候選，暫不進主評

事前問題 76289c0。Esser、Spina、Rehtanz，*Bidirectional and unidirectional charging profiles of electric vehicles*，上列 v2.0.0。兩份索引檔長度與 Zenodo MD5 均相符（依序 332378d8e25b2edf808f3f05a610fdc1、55a479a1a34114a81da6bbc233cda419）。下列分析只取中繼資料，未讀時序量測、未散布原件。

[論文方法、圖 1 及 Data Postprocessing](https://doi.org/10.1038/s41597-025-05524-5) 記載預定序列經 Node-RED 送到充電器。這支持「計畫先於反應」。仍缺逐次計畫原件、啟動原點與可用時間誤差界。不可把日誌中未來實際設定倒填成預測前已知計畫。G 和 C 共用 epoch；H、E 另有時間，作者以功率等觀測量進行事後配準。誤差小不代表資料當時可見。只考慮原始 G/C，禁用合併表反推在線時間。

- 字典中 C 的 EVTEC 指令 AC_Power_set_ID2/3/4 是 kW，Output_Current_ID2/3/4 是充電器回報 A，G 的 P_kocos_200 是獨立電能品質分析儀的 kW。可區分命令、執行情況與外部反應，仍須核對每檔通道可用性與延遲。
- Wirelane 的 I_Setpoint_WL_H 是 A，另有 ChargingEnabled_WL_H 和 G 的 P_kocos_210。字典未列相同的 C 輸出電流。不能把兩站設定直接合併或用未來電壓換算。未讀逐筆資料，無法確認命令遵從、缺測及失敗比例。

## 分母與反例

142 個不同 meas_name。靜態充電 28、放電 11，動態共 103。每個方向只辨認到一種命名程序。

|動態程序|次數|車型|站別|車型×站別|至少兩次的組|
|---|---:|---:|---:|---:|---:|
|單向|69|8|2|11|11|
|雙向|34|3|1|3|3|

對每個固定條件格取兩側較少的筆數再相加，得到不重用紀錄的配對上限。括號內為兩側都有資料的格數。後兩欄是查閱索引後追加的混雜診斷，非預登驗收。初始 SoC 按索引值完全相同計，不放寬容差。

|比較|固定車型與另一軸|再固定插頭、AC/DC|再固定起始 SoC|
|---|---:|---:|---:|
|同站不同程序|13（3）|6（3）|4（4）|
|同程序不同站|8（3）|7（3）|2（2）|

四個跨程序格僅 EVTEC 的 Honda_e CCS 80% 與 Mitsubishi_EC CHAdeMO 20%、51%、80%。兩個跨站格只剩 Nissan_Leaf 單向 Type 2 AC 60%、80%。更細分層可增加格數但減少配對。雙向都在 EVTEC，無法估計跨站的雙向差異。以上不保證同一實車、相同初始內部狀態、跨批次獨立或隨機分配。

**對 First Mind 的意義**　同車型歷次資料不能自動接成一個體。若技術證據補齊，先限定單次運行內的保序適應，運行間清空私史。以同資訊的設定值直通、末值保持、固定延遲響應及在線殘差作對照，遮去未來計畫檢查是否只靠固定相位背誦。兩個程序同時改變功率方向，不能據此宣稱任意新程序泛化。未取得可追溯計畫、時基與分組前不取大檔；即使補齊，固定日誌也無法比較未執行的自主決策。主評仍需另案審查。

**後續准入裁決：** [逐根計畫、最晚可用時間與失敗分母仍未核實](I1_EVIDENCE_ADMISSION.md)。停止 EV 主線，不取量測 ZIP。

## 離線重現

將上列版本的兩份 CSV 置於同一隔離目錄，執行下段 Python 3。只讀索引，不以末態選樣。

```python
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import csv

def read(name, digest):
    p = Path(name + '.csv')
    if sha256(p.read_bytes()).hexdigest() != digest:
        raise ValueError(name)
    with p.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))

rows = read('measurements', '3f5030134f0ef40abf9716fb0301f16ab64af71d9ca688e2282de66164ae029f')
fields = read('parameters', '16c60ab66160c0c04d869e6fdff31c8597ca18d791e6eeb0ff2dbc86b37e173c')
print(len(rows), len({r['meas_name'] for r in rows}), Counter(r['meas_type'] for r in rows))
print(Counter(r['Data type'] for r in fields))
dyn = [r for r in rows if r['meas_type'].startswith('ts_')]
for mode in sorted({r['meas_type'] for r in dyn}):
    counts = Counter((r['car_name'],r['charging_station']) for r in dyn if r['meas_type']==mode)
    print(mode, sum(counts.values()), len({c for c,s in counts}), len({s for c,s in counts}),
          len(counts), sum(n>1 for n in counts.values()))

def support(axis, controls):
    groups = defaultdict(Counter)
    for r in dyn:
        groups[tuple(r[k] for k in controls)][r[axis]] += 1
    shared = {k:v for k,v in groups.items() if len(v)==2}
    print(axis, len(controls), len(shared), sum(min(v.values()) for v in shared.values()), sorted(shared))

for axis, fixed in [('meas_type','charging_station'), ('charging_station','meas_type')]:
    for extra in [[], ['plug_type','charger'], ['plug_type','charger','start_soc_percent']]:
        support(axis, ['car_name',fixed]+extra)
```
