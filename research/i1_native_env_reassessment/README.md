# ENV-AC02 · 原生隔離修正評估（紙案；不授權執行）

2026-12-25 UTC+08:00。發起人明示自己的 es912 共用環境可必要調整；原生查核 hostname 及 GPU 為 GTX 1080 Ti 11264 MiB，Pro 6000 必須建立隔離環境、不得更動其共用系統；本題無 GPU，留在 es912。不作全套升級、CUDA 變動或永久設定更改。單次限定 A–C 凍版、原決策與 90s/8MiB/一 CPU 不變。對 es912 特定短暫全機崩潰處理設定的明確同意及真正本機管理員認證尚待；本紀錄不是管理員執行書。

## 現況與選擇
- [ENV-AC01 31a722d](https://github.com/Yojui-Zhang/GENESIS/blob/31a722df12e8cd1f1ffa3de5b9486e28b03be4b8/research/i1_v1_supervisor_ac/README.md) 界定已准許固定工作及資源，但因宿主 piped Apport 可造成預算外故障輸出而停在紙案；尚未配置映像、掛載、qualification 或連結/實庫。SUP01 f470d18 不改。VM02 [12335a4](https://github.com/Yojui-Zhang/GENESIS/blob/12335a4910aa1aff0b009c81cc4798c8db3e2a0a/research/i1_v1_supervisor_vm_alpine/README.md) 的原 P0 rc127 STOP 不重跑。
- 實際唯讀 es912 Ubuntu 20.04.6/kernel 5.15.0-139，util-linux2.34/libcap-ng0.7.9、cap_last_cap=40；沒有已核 VMM 路徑，KVM device 存在。core_pattern 為 Apport 管線，core_uses_pid=0、core_pipe_limit=10、fs.suid_dumpable=2；Apport、journald、rsyslog active，auditd inactive，kernel exception-trace=1、print-fatal-signals=0；persistent/runtime journal 目錄存在。sudo -n authorization inventory 回 password required，未取得本輪管理權。沒有讀日誌內容、設備存取、修改設定或測故障。
- 先前只允隔離不改共用；考慮維護環境，獨立 boot 或已驗外層 VMM 的專用 VM 仍是替代，但目前兩主機無驗證場域。單純改 setpriv 不能解宿主 Apport；不升級整套。官方 Firecracker 維護 kernel 清單不列 5.15，Cloud Hypervisor 目前最低 6.8，不能直接宣稱相容。新方向：原生短暫故障處理修正+原 ENV 硬限額，不繼續 Alpine/VM02 P0。來源：[core(5)](https://man7.org/linux/man-pages/man5/core.5.html)、[kernel core_pattern](https://docs.kernel.org/admin-guide/sysctl/kernel.html#core-pattern)、[util-linux issue #1179](https://github.com/util-linux/util-linux/issues/1179)、[Firecracker kernel policy](https://github.com/firecracker-microvm/firecracker/blob/main/docs/kernel-policy.md)、[Cloud Hypervisor](https://github.com/cloud-hypervisor/cloud-hypervisor)、[systemd v245 capability code](https://github.com/systemd/systemd/blob/v245/src/basic/capability-util.c#L137-L216)；原版 systemd245 候選以實際 distro source/行為核證為準，不盲換 capsh 或 setpriv 參數。

## 窄決策與不可簡化門檻
1. 先以唯讀及獨立審查確定全部研究可歸屬輸出路由：journal、rsyslog、kernel fault/outer control/observer，且預算可獨立強制；不得停日誌、遮蔽事故、假造外部回條、用事後 du 當高水或把研究造成的外部輸出列為免費準備。現僅宿主工具狀態已查，未建立外部日誌的硬界，故還不准改設定、格式化映像或執行 qualifier。區分研究產生及必要設定/還原的準備輸出，不能擴大原「實驗」範圍。
2. 若具合法完整路徑，先行預登實際維護時段、非研究作業影響、受信管理員/非root worker、原設定 byte-exact custody、獨立可存活 rollback guard、deadline 及恢复驗證，再取得本輪特定全機 crash-policy 同意與真正管理員認證。只考慮 volatile 的普通非管線絕對 core_pattern（新受信私有路徑，避免未知路徑）；所有受控研究程序與後代 hard/soft RLIMIT_CORE=0。只移除已知 piped core 逸出，不能冒稱完整隔離。這段全機臨時行為可能使其他程式失去正常 Apport 崩潰報告；不可持久設定、不關閉 logging、無 deliberate fault、無全局套件換版。中止時先停止全部研究寫入，再由獨立 guard 立即原值恢復並核對實際讀回、其他 sysctl/mount 狀態；若有外部 concurrent change 不盲目覆蓋、封閉報告。原 STOP 保留。
3. 原 ENV-AC01 的 4+3 MiB 固定持久 backing、1KiB blocks、N20/N48 最終真 geometry、無 ext4 journal、原 SQLite journal/solver 不改，物理 7MiB backing＋至多可核 1MiB 額外輸出/metadata；K_b≤8/L_b=512KiB、K_r≤48/L_r=64KiB、兩 R≤128KiB 等原定約束，合計 apparent 7,929,856 B，僅 458,752 B apparent 餘裕，不能把 1MiB physical 再算成 apparent 或 observer 免計。全部 program/helper/dependent output 包含 retained/open-unlinked、sparse、二次輸出、journal 及故障；無新 copy/export 或重用成功空間冒稱壓縮。真非root、完整 capability/group/NNP/FD、唯一私有 mount+/tmp sticky、整組一核/deadline；std service 路由僅候選，管理器日誌仍需獨立界。只在前關通過才可按原預登真 geometry/sterile intended errno 劃界不觸舊世界，未通即 STOP 保留，無重試/擴容量。這不是當前命令。
4. 按原凍版與主控正式門檻，A 的 compile+run 全程 90s；B/C 同一凍版 binary 及所有先前根保留，A 收據過才進 B、B 過才進 C。任何未知、越界或身分/收據不完整，封閉，無 J/IPC、舊資料、D–F、部署、正式 I1–I5 或 main 修改。

## 三 native Dot 反審及結論
- 實作：優先受控暫時 nonpipe core pattern + zero core limit，不碰永久設定。systemd245 可另查原生數字 capability API，真 UIDs/Groups/Caps/NNP 不能源碼自證；capsh 舊 libcap 超出 cap 名稱警告，舊 setpriv 不改旗標重試。受控 dedicated boot/VM 是替代，不可把外部 crash/output 逸出當免計。
- 科學：nonpipe 修正只解 known Apport pipe；所有 outer outputs 要同時滿足兩個數值邊界，剩餘 apparent 458752 B 非 physical 1MiB；不靠刪除或遺漏；目前尚未能說已通過。
- 技術反方：全機 crash policy 會影響其他崩潰報告，即使宿主是自己的，須受控維護與獨立 restore guard；不關閉 security/logging，仍未知完整宿主日志成本即 HOLD。無確實已證明的外部 sink，停止在紙案。
- Gemini Neon High 一次去敏摘要、隔離空目錄、限定紙本，60s print/90s outer timeout。實際 exit 3，stdout 0 B，stderr 351 B，SHA256 b09afeed7bb3909bd036724213a108d35ec26b456766dcf2007afb6fdb824f3f；DEADLINE_EXCEEDED、retryable:false，無實質意見，NO-REVIEW，不再次呼叫。原「停止無新證據」的前輪實際 Gemini 意見保持 [8c2fff5](https://github.com/Yojui-Zhang/GENESIS/blob/8c2fff59179794e10eef91d0c8a6d57f5f9c7162/research/i1_resume_audit/README.md)。

**裁決：CONDITIONAL_NATIVE_PREP_PLAN / HOLD_EXTERNAL_OUTPUT_AND_ADMIN_SCOPE。** 有可行的必要修正，不代表完整隔離已解決。此輪沒有設定變更、套件取得、映像配置、測試、VM/DB 或 GPU，僅唯讀+一次 model attempted review。若特定同意、管理員認證、全輸出界及安全恢復俱足，另精確預登真工作；若不具可證實的外部日誌界，保持 STOP，選新獨立受控環境而非降低原門檻。Pro 6000 不動共用環境。回退 31a722d，研究分支專屬 paper only。

## 11:45 +08 發起人明示同意短暫維護，唯讀追加裁決

發起人同意 es912 短暫維護調整，限前述可回復非永久 crash-policy 變更與完整資源准入前提；原 Pro6000 隔離、無 CUDA/全系統升級、原 P0 STOP、A-C 原預算維持。這次實際重新核實 es912 GTX1080Ti、原 Apport pipe 未變，sudo -n -l 仍回 password required，此輪未取得管理權。不保存、不猜測或重用憑證。

新增針對剩餘外部日誌的唯讀證據：systemd 245.4-4ubuntu3.24，journald/rsyslog 真服務 PrivateMounts=no、ProtectSystem=no；/var/log/journal 和 /var/log 都實際落在宿主 ext4 rw 根掛載；rsyslog 現有規則將 kernel messages 寫入 /var/log/kern.log 及一般 syslog，auth/authpriv 寫 auth.log。已安裝 journald.conf(5) 的 ReadKMsg 說明確認 default journal namespace 讀 kernel messages，其他 namespace 預設不讀。LogNamespace 即使對服務輸出有效，也不是 kernel fault 或 root-manager 外部紀錄的硬容量證明。未讀日誌內容，僅配置與掛載；未修改任何服務、執行 fault、建立 volume 或更改 sysctl。不能透過關閉安全/診斷紀錄來達成 8 MiB，也不可把未驗證的 host log 事後排除。

裁決：已取得具體短暫 crash-policy 同意，但 **HOLD_EXTERNAL_OUTPUT_AND_ADMIN_AUTH** 仍成立。此時直接改 core_pattern 只能消除 Apport 大量輸出路徑，無法證明仍在原全部輸出上限；在未覆核確切外部故障 log 硬界與可存活復原之前，不先取得實際 root 變更、製作磁碟或啟動實驗。保留原方案，優先尋找一個可獨立核證的宿主/客體完整日誌邊界；若確認既有共用宿主不能做到，選經特定授權的獨立開機或預配置研究環境，不降低原門檻。新的明示同意非實驗成功或管理員認證，不冒稱已修復。所有既有指標及 main 不改。
