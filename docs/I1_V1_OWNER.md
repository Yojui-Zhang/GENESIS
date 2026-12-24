# P1 · 主控收件與隔離候選

基準 712e458。來源 [Dot 857cfda](https://github.com/Yojui-Zhang/GENESIS/blob/857cfdad89a0faa0a67cbf05e31c64ad39ad94db/docs/I1_V1_ADMISSION_RETURN.md)。六份 patch、測件及編譯回條的 SHA-256 與交回文件相符。主控從 cca0cac 依次套兩片到暫存目錄，兩次獨立語法重編通過，1.78／1.74 秒，峰值 245440 KiB，暫存 184 KiB。原件仍在 Dot 分支，未連結、未執行。

## 主控變更前約定

只在本隔離分支採用單一 World 所有權與同連線讀取範圍。不接 Broker 或 AxialSource，不公開 Fresh 的 take、路徑、World 或連線。只留持有者，未放行讀權或提交入口。保留舊 API，禁止複製與移動 Tx，交易失敗清理不當成回條。不得變更 schema、純列、codec、solver、submit 邏輯。先在 Dot 暫存候選以型別檢查核對 Tx 是否可複製，再對主控候選檢查上述限制及原 CLI、supervisor 能否語法編譯。任一不符不升級。

每組單核 90 秒，暫存 8 MiB，最多三輪只修工程問題。僅 -fsyntax-only，無連結、執行、庫、IPC、世界作用或模型。未驗項維持 HOLD。
