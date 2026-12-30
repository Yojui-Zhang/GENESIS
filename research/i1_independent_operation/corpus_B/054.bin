# Gemini Worker · 隔離委派

選用的研發工具，無正式模型依賴。此主機已安裝與 scripts/genesis-worker 逐位元相同的 ~/.local/bin/genesis-worker。需要 Linux x86-64、bubblewrap、系統 Python 3、NumPy、pytest 與已登入的 ~/.local/bin/agy。從專案根目錄執行以下離線檢查，需允許建立隔離命名空間。

```bash
scripts/genesis-worker --probe
/usr/bin/python3 -B scripts/check_worker_loop.py
```

委派用法為 `genesis-worker example.py test_example.py < approved-brief.txt`。只提供允許外送的規格與最小片段，不提供密鑰、私人資料、權重及完整倉儲。正式規格與門檻由主審先提交，Worker 不得決定升級或推送。

- CLI 使用會員登入、禁額外點數，工具請求限制為 strict 並拒絕命令、檔案、網址及 MCP。CLI 本身仍需存取本機登入與 Google 網路，未將 CLI 放入無網路沙箱。模型輸出僅作資料。入口限 1–5 個指定的平面 Python 檔名，至少一個測試，任務及單檔各限 24 KB。
- 主機控制器在私有 /tmp 目錄產生版本，測試子程序使用空環境與獨立網路、PID 和掛載空間，系統程式庫及任務唯讀，無主倉儲、使用者家目錄或 SSH 代理。隔離檢查失敗即停。pytest 最長 35 秒，失敗傳回最多 2000 字元日誌及已產生的程式給同一服務，最多兩輪。CLI 每輪上限 210 秒。
- 先檢查實際產物與測試，獨立重測，再選擇性移入專案。禁止自動合併。現版不提供任意 shell、套件安裝、直接讀寫主工作區、C++ 編譯或工作站操作。跨目錄整合、編譯與 Git 仍由主審執行。
- 本次小測 3 項通過，CLI 報 13497 token。R4t 兩檔委派首次測試 13 項通過，31 秒、20167 token。整合時移除額外 1e−12 成本容差，統一既有門檻，加入負例。另以模擬 CLI 和真實隔離 pytest 驗證首次失敗、第二次修復。尚無相同任務純主審對照，不宣稱節省 token。小改直接處理，批量委派要有足夠可獨立驗證的工作。
