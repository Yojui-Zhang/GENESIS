# WP-D／R5c · 程序可見的 CPU／RAM，不是可分配承諾

**裁決：唯讀探針在已測合成情境能算可見分層限制，在兩台實機都正確保留未知。** 兩台都是本探針不能完整解析 CPU／memory 控制器的混合階層，**真實純 v2 巢狀正例為 0/2**。結果不是兩台都有完整可用配額、不是可跨平台互換的數字，也不構成排程器、壓力測試或 R5 升級。

[預登記](R5C_PROTOCOL.md) commit `c1a347d`；SHA-256 `8a56e531faec614ef65534553d89872bcafe4650d4eb3566828b090743c41845`。兩機僅同版[探針](../genesis_lite/resource_probe.py)、空套件標記及協議；第二機沒有收到第一機的結果。程式 SHA-256 `c603acc361adcc4bb92b86cbfb41cc1a6d3ca9426f6fe50216efc68a405a1826`，執行前後一致。

|欄位|第一機（Python 3.12.2）|第二機（Python 3.8.10）|
|---|---:|---:|
|CPU／RAM 狀態|`partial / hybrid_unverified`|`partial / hybrid_unverified`|
|affinity 邏輯 CPU 數；可見部分的 CPU 上界|12；12/1|8；8/1|
|當時 proc `MemAvailable`（bytes）|24,032,768,000|31,318,188,032|
|可見 cgroup RAM 餘量／建議 RAM|`null`／`null`|`null`／`null`|
|外層牆鐘／峰值 RSS／stdout|0.04 s／12,488 KiB／328 B|0.01 s／10,952 KiB／326 B|

每機只執行一次標準庫的公開入口，exit 0，低於各 10 s／128 MiB／16 KiB；不列全機資源、目錄、主機或其他程序身分。第二機使用本人隔離、無 pip 的標準庫環境。第一機[匿名快照](results_reuse/r5c_local.json)及[外層收據](results_reuse/r5c_local_metrics.json)，第二機[匿名快照](results_reuse/r5c_workstation.json)及[外層收據](results_reuse/r5c_workstation_metrics.json)。從封存件複核各自 stdout 計數／摘要、程序與協議指紋及計時原文摘要；未重採任一真機。

## 合成正例／實機負例

- [42 項定向控制](../tests/test_resource_probe.py)驗證：affinity 8、子 CPU 1.5、父 .75 時取 **3/4**；子 RAM 餘 384 MiB、父餘 64 MiB 時取 **64 MiB**。另驗更緊 affinity／proc、可見都 `max`、用量超限應為真 0、缺值／拒讀／歧義／安全降級、不同控制器維度不互相冒充及匿名欄位。固定真值是合成夾具，不是兩台真機的配額。
- 兩台均能取得各自的 affinity 數與 `MemAvailable`，但無法證明控制器的有效配額。**各自只報可見部分的 CPU 上界，均不給 RAM 建議。** `null` 不等於 0、無限、可回退使用整機可用 RAM，或保證有該數量的核心／位元組可派發。多檔依序讀取，並非資源保留或原子拍照。

## 反方審查與下一步

Gemini AGY 收到匿名雙機結果後指出，兩機都沒有實際觸及純 v2 的分層正算案例。三名 Dot 核對測試、原件與探針：同意局部收束、不同意將兩次 `partial` 解讀為已能全機配置，也不把保守拒答誤判為全部功能失敗。下一項真正有資訊量的驗證，需要**已存在且獲授權、可獨立核對的純 v2 有限父子配置**；不為測試更改共用機器，不把這些可見上界當下游分配決策。跨程序保留與競爭須另立可控研究，與此唯讀入口分開。正式 MemoryManager、OS、GPU 及世界均不變。

```bash
.venv/bin/python -B -m genesis_lite.resource_probe
bash scripts/test.sh tests/test_resource_probe.py
```
