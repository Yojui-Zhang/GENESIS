# I1 F1 · E123 同版本離線保存點

執行前界線：只驗資料。單 CPU 每次 60 秒，暫存 16 MiB。使用 2911d73 的原生研究資料型別與驗證函式，僅人工資料，不讀歷史運行產物，不建立 Session、不選動作、不呼叫步進、不改 raw_bytes。驗證只限兩名存活者、提交後下一決策前、未達原上限。不得用來開啟舊實驗或正式派送。

驗收：待釋放與已釋放兩類資料須逐位元往返、還原型別、互不共享可變資料。以獨立可信摘要綁定整份資料；另以重算外摘要的破壞測試檢查時序、角色交換、重複支付、待釋放來源、世界或回條不一致、計數與資源越界。任何拒絕不改原件。工程錯誤允許修復。F2 物理一致性與 F3 行動分歧不在本次範圍。

## 2026-12-29 · F1 資料層通過

在含 `2911d7397f338639f18eeb0fe9bf3d5ce64cc4dc` Git 物件的倉庫根目錄執行。若缺物件，先取回 `git fetch origin dot/rd01-deadline-local-recheck`。使用本案 Python 3.12 環境，Linux 暫存目錄須支援硬連結。

```sh
timeout 60 taskset -c 0 .venv/bin/python -I -B research/i1_cut/check.py
```

檢查器核對固定來源清單及各 Python 檔摘要，封鎖 Session 建立、決策與步進。兩份人工樣本都能從磁碟還原型別並重新編成相同位元組。更改還原副本不影響原件。單 CPU 1.12 秒，峰值 RSS 50,304 KiB。

| 人工 tick | 物資 | bytes | SHA-256 |
|---|---|---:|---|
| 9 | 待釋放 | 10024 | b7b3f7fcb2d01edf183b7d40cb4ff39e6c9bd3201622894f31d37a11c62c7a4d |
| 10 | 已釋放 | 9960 | b52e006517342cb84d20135303677f2548c7f0a2ec0eda859a8bec933eb4884b |

每份拒絕 4 個摘要、前綴、編碼與大小反例及 12 個重算摘要的內容反例，共 32/32。初版人工樣本曾混用動作 H 與決策原因，已依 E123 的 Choice.reason 修正並列為反例。另逐份拒絕覆寫與符號連結讀取，核對原檔未變。期限回歸 tests/test_i1_deadlines.py 通過 2 項。

只支援受控私有目錄及 32 KiB 以內的同版資料。外部可信端須獨立保存檔案與前綴摘要、確認提交時點及累積用量。資料自洽無法證明歷史真實或物理可達。未測活會話 capture、斷電復原或物理續行。F2 前須先界定新會話來源、隔離輸出與同動作逐步比對方式。

## F2 前置審查 · 只放行資料預檢

原 run.py 指定 CPython 3.12.16、NumPy 2.3.5、Pydantic 2.13.4。本機專案環境為 3.12.2、2.1.3、2.14.4。原 /opt 路徑缺席，本機 bwrap 不接受 --clearenv。改用獨立環境、env -i 及唯讀來源。只掛入固定清單中的 Python 原始碼、已核摘要的 boundary 與本次資料檢查器。暫存檔在沙箱 tmpfs。未呼叫原批次或其 run.py，亦未驗證原執行映像完全一致。

在 Linux 使用可信的獨立 CPython 安裝根目錄及新建環境，兩者均用絕對路徑。以下沿用本機快取。

```bash
rt="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python"
v="$(mktemp -d)/env"
uv venv --python "$rt/bin/python3.12" "$v"
uv pip install --python "$v/bin/python" --only-binary :all: numpy==2.3.5 pydantic==2.13.4 pillow==13.0.0 pydantic-core==2.46.4 annotated-types==0.9.0 typing-extensions==4.16.0 typing-inspection==0.4.5
bash research/i1_cut/preflight.sh "$rt" "$v"
```

實測原 boundary 通過，單 CPU、位址空間 512 MiB、單檔 512 KiB、禁止新程序與 socket。兩份 F1 摘要及 32 次拒絕與上表一致。缺 Pillow 時 render.py 無法匯入。另以 3.12.16、2.3.5、2.14.3 驗證版本不合即退出。

### F2 候選驗收（待另准，未執行）

- [Session.step](https://github.com/Yojui-Zhang/GENESIS/blob/2911d73/research/rd01/deadline_local_recheck/experiment.py#L636-L709) 先改內部狀態，後輸出 return 與兩份 owner_receipt。只在整步正常返回、外部監督端收齊 A/B 並驗明同 tick、世界、帳本、本人摘要後封存。不能只看 read_guard。raw_bytes 是模組全域量，須與含換行的完整前綴長度一致。前綴及保存點摘要由監督端獨立保管，不能由還原端自簽。
- 擬用一個全新 W 母會話，第一次雙人存活且 pending 的提交點，最多 16 拍。連續端直接續行，另一隔離程序僅接收可信切點與計費資訊，重建 ReferencePhysics，不能再呼叫會輸出 mount 的初始化器。策略端只取 Own。這是 Python 參考求解器的離線檢查，原始欄名 native_calls 不代表 C++。
- 兩端各自用同一策略選擇，逐拍比對完整 precommit、return、兩份回條、世界與帳本摘要、期限、計數與累積用量。只比較至首次釋放及其後一拍，兩端各最多兩拍且不越原上限。任一差異即失敗。缺切點、提前終止、缺行或超限均不得判通過。兩程序分帳，母線加還原端最多 18 次步進。不得把連續端未來動作或回條餵給還原端。
- 尚缺跨程序交付及還原入口。先以人工資料驗拒缺尾回條、錯位前綴和錯誤用量，再決定是否開新會話。禁止重跑原批、接入正式寫入或變更動作。即使同動作一致，也不證明學習。

## F2 前綴資料檢查 · 事前範圍

沿用 F1 兩份人工資料，各加從 law 至最後 B 回條的人工列。只驗前綴交接，禁止 Session、決策、步進、舊日誌。單 CPU 每次 60 秒，沿用 preflight.sh 隔離上限。要求兩份原樣通過，獨立摘要錯位、缺尾、漏中間列、重複、交換、換拍、破壞世界或帳本連結、回條內容錯置、計費差一、未完成換行必須拒絕。除獨立摘要測試外同步重算摘要，拒絕不得污染原件。任一失敗即不放行，工程修復後重驗。不評分物理或策略。
