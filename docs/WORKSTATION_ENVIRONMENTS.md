# 第二工作站環境索引

**2026-12-23 已找到三個既有的私人 Python 環境：R4z、R5c、R5e。本次沒有重建或重裝。** 已在授權帳戶定點核對三個環境根目錄均屬該擁有者、模式 0700，並存在 `venv/bin/python` 和 `venv/pyvenv.cfg`。這證明三個相依套件環境可定位，不證明存在符合 R18-D 時間、記憶體及磁碟硬上限的作業環境。

## 各環境原來做什麼

| 私有定位別名 | 歷史建置與本次核對 | 可公開的固定證據 |
|---|---|---|
| **WS2/R4z** | 歷史上用獨立 CPython 3.12.16 發行包與私有 venv，NumPy 2.1.3，GNU g++ 9.4.0／C++17，CPU 執行，未改系統／CUDA。本次 `environment.json` SHA-256 與封存完全相同：`7a14cc188c100b4eb2add0d6d190e2d2b2a02b9a34edb58c50b9199bd01e95c1`。 | [原始第二機複驗說明](https://github.com/Yojui-Zhang/GENESIS/blob/cd3f9442d8f97fd4747ed40df37ffe4c14362ad2/docs/R4Z_RESULTS.md#L32-L42)；[Python 發行包、NumPy、uv 與來源指紋](https://github.com/Yojui-Zhang/GENESIS/blob/cd3f9442d8f97fd4747ed40df37ffe4c14362ad2/docs/results_reuse/r4z_workstation_environment.json#L3-L33)。 |
| **WS2/R5c** | 原為無 pip 的標準函式庫環境。現場能定位 venv，指向第二站的系統 Python 3.8；歷史快照記 3.8.10。此次沒有在該定點找到環境清單，不補造 `environment.json` 或指紋。既有來源目錄也不是 Git checkout。 | [兩機版本、匿名快照與探針界線](https://github.com/Yojui-Zhang/GENESIS/blob/88ba9e04e9c382ce486fa9c66870d272187ce85b/docs/R5C_RESULTS.md#L3-L15)。快照證明舊探針執行，不是環境安裝清單。 |
| **WS2/R5e** | 另建 R5e 專屬 venv，用已核 wheel 離線安裝 Torch 2.7.1+cpu、NumPy 2.1.3 等；與 R4z **共用同一份私有 CPython 3.12**，不是兩套獨立的解譯器安裝。本次環境清單 SHA-256 與歷史一致：`ef1b3350ad55892bd824fb3896cb4ae85c4015947b91cea5dc440aca4dfc3032`。 | [既有建置及成本規格](https://github.com/Yojui-Zhang/GENESIS/blob/167f91b42983b7ab5eea8dc3c285bc5342c2734e/docs/R5E_PROTOCOL.md#L18-L22)；[原結果與 22 個 wheel](https://github.com/Yojui-Zhang/GENESIS/blob/167f91b42983b7ab5eea8dc3c285bc5342c2734e/docs/R5E_RESULTS.md#L22-L24)；[版本、清單與一次性成本](https://github.com/Yojui-Zhang/GENESIS/blob/167f91b42983b7ab5eea8dc3c285bc5342c2734e/docs/results_reuse/r5e_workstation_environment.json#L207-L231)。 |

這次比的是檔案、連結和既有收據；沒有重新執行舊研究、重新量測數值品質，或聲稱每個已安裝檔都重新逐位元驗證。R5e 當時的兩 CPU／240 秒／RSS 4 GiB／產物 128 MiB 是該舊研究的限制，不是可挪用的預算或 R18 的部署證書。

## 下次怎麼找到，而不公開登入資料

1. 在**原專案本機 checkout** 的 gitignored `workspace/private_environment_locators/` 讀 `second-station-20261223.json`，按 R4z、R5c、R5e 取該筆 `workspace_root`。這是定位 JSON，不是可執行的 shell 設定。R4z/R5e 的舊私有定位檔保留原狀，索引只引用它們。
2. 經已授權的第二站連線，在該站解析該筆 HOME 相對位置；本頁用 **`$GENESIS_WS_ROOT` 表示所選那一個環境根目錄**，不是三者共同根或一個保證已設定的系統變數。核對 `$GENESIS_WS_ROOT/venv/pyvenv.cfg`、`$GENESIS_WS_ROOT/venv/bin/python` 的屬主及實際指向；R4z/R5e 再比 `$GENESIS_WS_ROOT/environment.json` 對上表 SHA。不同機器、指向改變或摘要不符，就標記待複核，不重新安裝來讓它「通過」。
3. 私有索引目錄 0700、檔案 0600，未受 Git 追蹤。新 clone 不會帶走它；需要復原時請有權擁有者重新提供定位資訊，再做定點唯讀核對。不要把實際登入、網路位址、絕對路徑、憑證或整份私有定位檔貼入公開分支。

## 第二站能否接手 R18-D？

**目前不能。** 以下是本次一般使用者 SSH 會話的定點唯讀查核，不是全機掃描或負載測試；會話已關。未傳檔、建置、安裝、啟動服務、修改系統，亦未啟動 R18 守門器、硬限預檢或任一幾何臂。

| 已查的項目 | 可以據此判定什麼 |
|---|---|
| 專用作業與工具 | 名為 `genesis-r18-d.service` 的 system／user 查詢均為 not-found、inactive，無 unit 來源檔。授權會話 PATH 未找到 Docker／Podman CLI 或 Slurm、PBS、Apptainer、Singularity、LXC 指令；所查兩項容器服務均未活動。不推論其他帳戶、其他名稱或 daemonless 方案也不存在。bwrap 0.4.0、unshare、systemd-run 可見，但該 bwrap 沒有 `--size`，亦未實測 userns。第一站使用過的 bubblewrap 行為不能移植作第二站證據。 |
| CPU／記憶與 scratch | 所見 v1 memory／memsw 是近無限額的哨兵值，本人 user scope 不可寫；可見 v2 controllers 空。個人 ext4 定點未見工作專用 quota，該會話也沒有 quota 命令；不能推斷整台工作站無配額、可用整機資源或管理員無法另行提供。與[較早 R5d 對可見層級及負例的界定](https://github.com/Yojui-Zhang/GENESIS/blob/363506d883d446da50c65078929f8af8e5aeb36e/docs/R5D_RESULTS.md#L3-L25)相容；舊兩站均未實證有限硬 cap。 |
| 執行庫與固定資產 | 第二站 libc 與動態 loader 的檔案指紋分別匹配研究版[ELF 清單](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/scripts/r18d/elf_pins.json)，僅是**兩項**吻合。兩項關鍵 VTK 7.1 soname 未在所查標準路徑／快取出現；預期的輸入／輸出掛載點、R12 固定工件與兩支指定檢查／抽面工具也未在授權定點找到。未普查其他家目錄、舊 R4 bin／CUDA 主根或整台主機，因此不宣稱永遠不可部署。 |

**決策與恢復。** 保留並依原用途使用三個既有 venv，不重複建置。R18-D 數值仍為 **0/2、UNKNOWN**，不以 SSH、venv、某個容器名字、兩個函式庫相符或此次環境查證開跑。[主控不入場回條](https://github.com/Yojui-Zhang/GENESIS/blob/40c97e22045e5832422bcc2bc834ffdd40829a44/docs/R18/DIAGNOSTIC_REVIEW.md)及[受限預登記](https://github.com/Yojui-Zhang/GENESIS/blob/0687522cb70a802c4f657c017603d1ef0ba00a14/docs/R18/DIAGNOSTIC_ENTRY.md)不變。

待有權部署方提供可核的單次、不可重發 job 或等價證據時，先核第二站適用性：不可變映像、解譯器、兩支完整工具 SHA、**實際解析的一整套庫**、R12 原件與只讀來源；能保證一核／一緒／全樹 512 MiB（含歸屬）、全部 scratch／metadata／日誌／收據 8 MiB、從預檢前至收據可取回且全樹回收 ≤30 秒。用授權的非幾何控件或等價獨立證明，連同修訂獨立覆核交主控再裁。可行時另案紀錄不影響共享系統的使用者範圍建置；本次沒有建立這種服務、放寬門檻、變更 CUDA 或借用舊額度。

**後續管理者核證與 F01：** [非幾何隔離的固定 profile、外層見證及實際回條](R18/deployment/F01.md)。其後管理者確實建立並啟動一次專用短命服務；外層看到預定 /out 以外的 rw 掛載，於 GO 前停止。標記未寫，無重試，該單元已回收。這是後續部署事件，不回改前次普通帳戶清查，也未解除 R18-D 封門（0/2）。

**F02 的結果（另一次、非幾何）：** [實測部署、配置差異、收據與復原](R18/deployment/F02.md)。專用短命服務通過正控：只有 64 KiB／16 inodes 的 `/out` 可寫，外層獨立驗到 12 bytes，退出後四個資源葉與服務均已回收。可重用[匿名配置](R18/deployment/F02.profile.json)與驗證順序，不重用一次性預約，也沒有常駐服務。正式 R18-D 的原工具與完整相依、從啟動就有效的全樹記憶體／交換與整批 8 MiB／30 秒等尚未證實，**兩臂仍 0/2**。舊 F01 保留為拒絕案例。第 0 列下一步只做兩站既有檔案的唯讀指紋差集、另審 v1 合計記憶體方案；不傳檔，不改全機 swap，也不跑診斷。

**兩站原件差集已核：** [43 個原封角色、兩機不同的管理工具及下一步門檻](R18/deployment/SOURCE_DIFF.md)。目標定點 10 檔相符，其餘 33 個角色合併為 27 種內容（16,274,997 B），未搬移。先封目標最小管理依賴，不用舊 Python 替換系統版；第 0 列仍無數值入場。

**目標部署靜態草案：** [Python／ELF 比對、v1 負證、入場邊界與下一步](R18/deployment/TARGET_ADMISSION.md)。目標原生 manager 磁碟檔已辨識，活動 PID 1 與完整執行環境未證。只先查可否不帶程序、無共享副作用建立本專案空父群；未建立、未搬資料、A/C 0/2。

**P01 空父群前審：** [唯讀退件與下次可受理的證據](R18/deployment/P01.md)。無法在不接觸其他工作狀態的範圍內證明管理器不會同步調整共享資源群；因此不建立、不寫限額。P01 不取代 F01／F02，沒有新服務或第三次正控。等待具名部署證據或明確授權的新管理方案，R18-D 仍 0/2。
