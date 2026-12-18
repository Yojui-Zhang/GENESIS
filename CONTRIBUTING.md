# GENESIS 開發與版本管理

研發總綱見 [AGENTS.md](AGENTS.md)。自 2026-12-18 起，經專案持有人指定，這個工作目錄對應 [Yojui-Zhang/GENESIS](https://github.com/Yojui-Zhang/GENESIS)。在本專案已授權的開發工作中，每完成一個能單獨檢查的變更，就保留一筆 Git 提交並推送至對應遠端。沿用 main 的歷史，避免改寫已發布的提交。

1. 開始前核對根目錄、分支、工作樹、遠端與最新提交。保留持有人未提交或正在編輯的內容。若遠端已有新提交，先確認差異並整合。不以強制推送消除衝突。
2. 依可獨立驗證的功能、修正、實驗或文件分段。提交說明要讓讀者辨認做了什麼，實驗記錄要有命令、設定、樣本、結果及限制。失敗的實驗也保留摘要。執行相應測試，檢視待提交內容及大小。只加入該段的明確路徑。
3. 模型、資料、個人檔案、密鑰、虛擬環境、建置目錄及大量訓練輸出留在本機。Git 追蹤程式、版本鎖、可重現設定、可公開的小型測試與結果摘要。不要把私人輸入、含權杖的下載連結或第三方限制散布的檔案寫進日誌。新增相依套件時同步更新重建方式。
4. 推送後比對本機提交與遠端分支，報告提交與未通過項目。若權限、連線或分支保護阻擋，保存本機提交並記錄尚未同步的範圍。服務設定、存取權、公開範圍、授權條款與發版標籤另依專案持有人指示處理。

## 移除與還原

刪除前核對檔案已在遠端提交、工作樹無未提交修改、引用與測試均已檢查。舊版實作從歷史讀取，保留仍有用途的對照、失敗摘要及重現方式。可用 `git log --all -- 路徑` 找歷史，`git show 提交:路徑` 唯讀查看，完整舊環境可用 `git worktree add --detach ../genesis-history 提交` 分開檢出。

[4ac6cbd](https://github.com/Yojui-Zhang/GENESIS/tree/4ac6cbd4b8b8f0a39dea0b79dea35afa9fad69d9) 保存 v0.4–0.9 歷史手冊與完整舊 README。G2 實驗 `scripts/train_repair.py` 和 `genesis_lite/gre/layers/repair.py` 也歸檔於此。seed 17 的 64³ 修正器跑 80 epochs，按重建誤差加原形漂移選第 14 輪。驗證集四步後近面誤差 0.49025 → 0.48007 格，同時原形漂移 0 → 0.06030 格，未勝過不修改的對照。若要再試，須獨立驗證修正收益與鎖定保護。

## 本機驗證

```bash
git status --short --branch
git diff --cached --stat
git diff --cached --check
bash scripts/build_runtime.sh
bash scripts/test_cuda.sh
git rev-parse HEAD
git ls-remote origin refs/heads/main
```

最初匯入的原生程式及 CUDA 基線見 [5f8ef7f](https://github.com/Yojui-Zhang/GENESIS/commit/5f8ef7fa2587bb49e8bc3aa6b3c719adf2e26d33)。本機 GTX 1080 Ti、PyTorch 2.7.1+cu126，初次全套測試通過 96 項，另有 FastAPI 測試客戶端的相依套件棄用警告。此項只證明已測的行為。
