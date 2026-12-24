# 子研發處交回｜真 commit-triggered 私尺取得及送達

**ACCEPT_RESTRICTED_TYPED_DELIVERY_ENGINEERING_ONLY。** [紙案](I1_PRIVATE_OBSERVATION_PREREG.md) a0e5534，硬表追加凍定 a365dec；在四個新根與五個真正 native input probe 程序上，已證實真新 commit 後立即捕獲合法本人位置封包、有限待發槽、真送達及 ACK，定長範圍權限／錯票／重送／重啟負控均符合。這只縮小 [前置 PRIVATE_AUTHORITY_HOLD](I1_NATIVE_CONTACT_RETURN.md) 中的**受信 typed data-flow** 子缺口，非實機、通用私隱／惡意 OS隔離、個體 B 私有記憶、模型方法或 I1/I2／First Mind／First Genesis 驗收。**Dot 為子研發處**：本結果是內部工程研究回條，上級統整中控決定最終採納、升級、合併與正式試驗。原 c5db2b8 EV/R6 停損、M05–K01 舊證據、原生物理範圍、AL/MAB、main 均保持。

## 1. 決策及反方如何改變實作

- 發起人核准持續研發及必要自研；本案沿 `AGENTS.md:9–13,19–21` 的自主接班、最小驗證、預登資源、原件與失敗保留。`PROJECT_PLAN.md:38–43` 要先取得合法證據及雙審、固定資料角色/資訊截止、先排洩漏再問記憶與未見條件，不開封正式持出或推進 I2–I5。AL §§0,2,9.2–3,10.1–3 明定 W 唯一權威、純觀測不改 W/K/B、已取得與最早可用時刻分明、個體不得讀世界歷史補回遺忘資料；§5.5–6 含成本、全分母、停止同假設三組無收益及回退。此階段不是科學主評，不因工程測試通過加分，更不可憑有限資料判意識。只依前階段缺口走一條必要依賴。
- 唯讀定位 `fa285ed:native/world/axial_contact.hpp:150–164` 的實際 W 提交與**歷史投影**（尚非真捕獲）。查看 `87a959d:tests/i2_continuous_world.cpp:25–36` 的已驗 QProcess 真 actor PID 模式、`87a959d:tests/i2_continuous_individual_actor.cpp` 的定長 IPC；未開舊試件、取舊資料或重跑。只重用介面分工觀念，不合舊分支或引進原主體策略。原 EV、OpenMCT、R6 來源否決見[前置回條](I1_NATIVE_CONTACT_RETURN.md)；本案沒有新增外部來源下載或再求外部模型意見，先前 Gemini 對可見封包/真後果、e/初速混淆的反駁仍有效。
- 獨立科學及技術反方核對紙上 staged hash `ec184dfcd42e20ea88df0c3cd592e0aeb9f71887e8c781c9ed1782ef24030379`，要求先凍精確操作表，兩方再檢核 `4166c3d1c7d0ef44dbd6f972e83f82dff1db143a626070968c98ca1344e5b844`。因此先推紙案 a0e5534，再推 a365dec 整個硬表，均早於實作。技術反方靜態認定 trusted IPC/唯一提交/定長 queue 及退出符合，不接受 OS 安全推論。科學反方發現首個 staged code `b9e70bb3be7daabea5ab64435128fead3b3a00027aa1a13f843f9ae363c35eff` 的獨立 Python 稽核只對固定 bytes／producer logs，未獨立讀真來源位姿。**首次建置前**補八個 actual source rows 的 read-only decoder/量化 oracle；無 C++/物理改動。雙方核對更正後 exact `df1ad785eb37459e071efeb608154ef25a40893f5073f7daee706e94898e6b14`，子研發處才准唯一凍版工程執行，沒有事後修正或重試、無原物理矩陣重跑。

## 2. 實作與真正資訊流

新增 [`private_observation_broker.hpp`](../native/world/private_observation_broker.hpp)、[有型 native supervisor](../tests/private_observation_supervisor.cpp)、[native input probe](../tests/private_observation_probe.cpp)、[建置入口](../scripts/build_private_observation.sh) 及[獨立硬表稽核](../tests/private_observation_engineering.py)，前案 `native/world/axial_contact.hpp` 和原 `tests/axial_contact_engineering.py` 逐位相同。Supervisor 知道授權 world/root/session/body/source，取得 World::submit 返回的新已提交 Row 且確認 head，**真捕獲發生於同一次成功操作內**；立即凍結7B（1 status+signed mm+acquired/earliest-ready），稽核操作序、monotonic time 與 source digest。不使用 `observe()` 舊歷史 projection、不在派送補讀 pose；以先前固定的 payload+actual dispatch tick 組10B 真 D frame，可信 probe echo 全10B 做 actual input/ACK 證據。發送前/後核對 W DB SHA不變，無 B 更新。Scope 逐項綁 root/session/body/actor/branch/grant/source revision/digest；真 actor 輸入只小型 I/D wire。`QProcess` 真 PID、最小環境 LC_ALL、cwd `/`、無額外 argv/DB 路徑或 audit 工具；actor 固定回 J=1 意圖和封包 echo，不是習得策略，亦非安全執行任意惡意程式。

## 3. 實際執行、全分母及原件

唯一一次凍版命令 exit0，4.82 s wall、最大 RSS 287,308 KiB（約 280.6 MiB）、CPU affinity 一核、硬上限 `timeout 120`/`ulimit -v 524288`/`ulimit -f 16384`，目錄總量 314,776B。依[原件清冊](I1_PRIVATE_OBSERVATION_CUSTODY.json)，15份原始檔案306,584 B 全 SHA/大小核對並逐位複本至 gitignored `runs/i1-private-delivery-a365dec-o7RcrQ`，原執行目錄保留。四次真 supervisor 階段 AB/C/D1/D2 都 exit0、5 個 actor 真 PID 與正常退出；106 筆受信稽核事件完整保留。D1 與 D2 真不同 supervisor PID，同 D 世界重開未帶回 pending，D1 舊票仍拒。不推原 DB、binary、raw audit；公開清冊中的數值／wire是這個新作者合成工程根的匿名驗證摘要，非實機或個人資料。無訓練、持出、第二主機、GPU、新依賴、原正式試驗（0主評/0舊重播）。

| 凍結分母 | 真結果 |
|---|---|
| 四具名 native W／24列（含4 root），20新真提交 | 20 SUCCESS、1 HISTORICAL 無新列、1 ROLLBACK_NO_CAPTURE；無非預期退出；rollback 前後 DB 不變、不捕獲。 |
| 8 個合法 tick 捕獲機會（另1 MISS_TICK、1歷史、1回滾各不在8內） | 7 capture/enqueue、1 DROP_FULL(C6)。7入=5實際送達+1撤權失效(C10)+1實際重啟丟失(D5)。C7 跳過而不補；不將丟包、缺測或拒絕當0。 |
| 31 poll | 5 DELIVER、2 EARLY、6 EMPTY、2 SKIP_NO_WAKE、12 DENY_SCOPE（真跨根2、穩定欄位和撤權/重啟錯票）、3 DENY_SOURCE、1 DENY_REVOKED。26次未交付全部0 actor stdin bytes；無未授權送達、重派或後補。 |
| 5真 actor PID；2 true fixed intent、5 actual dispatch/echo | stdin52B、stdout61B（5 ready+6 intent+50 echo），後者是實際 wire 不是估算；各 actor 正常退出，真回傳完整等同收到 frame。 |
| 獨立 Python actual source read | 8/8 fresh closed SQLite root/source revision/digest一致，77B `>iiiB8d` State獨立解碼 actual tick/grant/A pose、另取最近 mm非半格；7 CAPTURE packet及1 DROP_FULL SHA核對，5/5 actual dispatch frame重構相同，所有 DB bytes讀前後一致，4 DB cols/legacy empty checks通過。 |

真最早同輸入：transport-A/B 各固定 I，真 J@rev2，tick5 commit（rev3）**當下**捕獲83mm、ready6，tick6真兩 ACK `44010053000500060006`；tick5早請求均不送。tick10 commit（rev5）實際捕獲已量化 A117/B92mm，earliest-ready11，tick11 wake=false不送；tick12（rev7）才真正輸入 `44010075000a000b000c` vs `4401005c000a000b000c` 並收到逐字 echo。事後稽核讀取這些固定來源不等於 actor 歷史 refetch（0）。兩實際 input probe 在後一 D 之前 stdin11B逐位相同，首次合法差在後一 D，無 world/session/root或其他全態提示。C6 full-drop保住已有的C5包，tick6送C5；C10真入隊又在正式R失效，D5捕獲後重啟失效，這些未送資料**不可回補**。8筆來源與5次真正到達時間均從已保留紀錄驗，不再生成。這是首個受信此管道的取得及實際派送證據，不說已知所有真實 sensor 物理、無外洩或完整 G5。

重現入口僅留索引；凍版工程名額已用，**不是再次執行許可**。原唯一命令先建立全新空 `OUT/run` 並限制 CPU/RSS/文件，再執行：

```bash
bash scripts/build_private_observation.sh "$OUT"
python3 -B tests/private_observation_engineering.py "$OUT" "$OUT/run"
```

四階段 `supervisor AB`／`C`／`D1`／`D2` 由獨立稽核逐一執行、檢查第一個不符即停，啟動 probe 路徑為同一既有建置結果，非 actor 任選 DB。如果任何必要項未知或失敗，完整分母與原件仍保留，不依 PASS 增加測試時數。

## 4. 留存邊界與下一決策（未執行）

受信 supervisor scope ticket是工程邏輯綁定，並非獨立憑證體系或 OS ACL；同 uid 惡意程序、外部惡意檔案操作者、真身份分支、多體/通訊、泛化 grant、多 writer、長期持續與 B 記憶不在本輪驗收。僅一個待發/一個同步在途，會話重啟丟失；沒有 durable memory、任何模型、反思、目標形成或方法增益。I1 的 **同當下合法封包、不同先前合法經驗、後續真可辨行動後果** 尚未在合法重複互動中形成。本案只填當前物理作用→真正取得→實際派送資料依賴，原 `PRIVATE_AUTHORITY_HOLD` 在更廣權限/learning部分不解除，更不能升正式 I1。

**紙上反證與可辨識性（未跑新世界）**。同形同 gap、e 固定、同 J 的碰撞前合法數據完全相同，碰撞後不同 vA 使兩路自然分離，不能假定再相逢。若改用現行已許可的不同 author gap，碰撞後自由延續的兩個紙上反例可在相同 tick自然相交（不強迫 reset，不以此改門）。A 為 mB=1,gap0，B 為 mB=3,gap100mm，兩者 mA=1、同 J=1，初態靜止。以下由理想公式推導，**不是新資料、非本次真 wire**：

|固定 e|已碰撞後紙上 xA(t)（A vs B）|tick10 候選舊尺|tick18 候選共同當下尺|tick25 候選未來尺|
|---|---|---:|---:|---:|
|.5|.25t vs .1125−.125t|42 / 92mm|75 / 75mm|104 / 60mm|
|1|0 vs .15−.5t|0 / 67mm|0 / 0mm|0 / −58mm|

獨立科學反方另以**同質量、不同 e/gap** 的紙上配對反駁慣性歸因（mA=mB=1、J=1）。A e=.5/gap0，第一次接觸t0、此後 x=.25t；B e=1/gap100mm，第一次接觸 t=.1，之後 x=.1。tick12 舊合法尺候選50/100mm（ready13）；tick24 共同100/100mm（ready25、最早 tick25 才可能實際送達），tick36 未來150/100mm（ready37）。同資訊最後兩點估計亦可精確外推，未給模型優勢；不能在 tick24 用尚未可用的量尺指揮作用。三組均為有理推導，沒有運行這些根。

即使可合法捕獲這些座標、在同時刻發預測（仍需新增預登），相同資訊的兩點有限差分/機構解析已可推速度與下一個自由位置；固定 e 下 gap/潛在運動同時差異，不能單獨歸因於 B 慣性。最重要：現行 solver 只容初次 J、一次接觸，之後 `Advance` 是受託外部時序的**被動延續**，沒有新 actor 作用/再接觸，不符合先前「新真作用及獨立後果」准入；這不能當新 I1 評分或因果控制方法優勢，不去重寫世界來製造相同姿態。雙反方紙上檢查亦要求此 STOP，無追加 benchmark 或實驗。

**可交上級的 genuine 紙上候選（不准執行）**。MAB-1.1 `docs/REQUIREMENTS.md` §9.1 明定第一次碰撞後兩者感知、改策略、「下一輪策略產生新的行動或交流，中控再次求解」，R07/R08 需真後果持久、可追因果；AL §§2、4、9.2–3 禁直接寫姿態或策略控制 W。若上級判定下一次 **合法本人 J → 真第二作用/再接觸** 是補足該真需求，可另案比較一個 opt-in 版本的有限再次作用（不是放寬舊 codec／重播或挪用其一次 J 門，原 solver/file不動）。紙上可達例：e=.5、gap100mm、J=1於t0，第一碰撞t=.1，之後分離相對速=.5m/s；t=.2時已真分離.05m，若當期合法本人再施+1Ns，閉合變=.5m/s、理想再接觸於t=.3；無第二 J 組繼續分離。上述只是理論時域，不宣稱已實作、可由現有門接受或保證所有情境兩次碰撞。須新授權、預先凍事件順序/作用與接觸容許域，合法 scope、獨立本人觀測及強同資訊解析對照；若無自然可達第二作用或同當前合法封包的真不同歷史，保持原停止，不為 I1 分數加重手寫 toy 或 forced reset。保守子研發處本班裁決：**交回上級統整中控，沒有任何後續執行獲准**。可另提這個原硬必要性明確的有限工程紙案，先獨立審依賴/預算/反例，由子研發處在授權範圍內另裁工程，或取真正有時界/分母的外部機構資料；上級統整中控決定正式採納，未獲工程批准不實作或試驗，所有舊 HOLD 與正式階段保持。

回退方式為不採納新 opt-in broker、另用提交撤回；原 native contact solver、原接觸原件及資料庫保持原 bytes。僅推專屬研究分支及匿名研究收據，最終 SHA 由交回訊息給上級，不直接合併 main。
