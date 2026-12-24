# 子研發處紙案｜同一個體的第二次合法作用與真再接觸

**可行性提案，未授權實作或執行。** 基線 `6a5c93b`。[原生接觸工程](I1_NATIVE_CONTACT_RETURN.md)、[真感測派送工程](I1_PRIVATE_OBSERVATION_RETURN.md) 限定前置能力，原 I1 主評、廣義私有權限與方法優勢仍 HOLD。子研發處只能就新 E0/E1 依賴提出單一小範圍紙案或交回；上級統整中控決定正式採納、升級與合併，不開 I1 持出、不推進 I2–I5。原 AL、MAB、前案 solver、codec、broker、raw evidence 不改。不以三個被動位置交點例製造 I1 試題、不強制對齊、重置、改寫初態或選隱藏標籤。

## 1｜為什麼值得自研（不是延長 benchmark）

MAB-1.1 `docs/REQUIREMENTS.md:187–191` 的發起人指定雙動物接觸情境：物理事件提交後兩者取得合法可感知事實，再調整狀態與目標，「下一輪策略產生新的行動或交流，中控再次求解」。R07 要作用與實際後果持久，R08 要重播/分支；AL-1.4 §§0、2、4、9.2–3 要單一 W、原子作用及真資訊回饋。此一何時允許同個體再施一次力與可能再接觸，就是該真功能缺口，而非模型或渲染品質目標。當前 `native/world/axial_contact.hpp:63–83` 明定 J 只在 tick0 且一次、碰撞限一次；`private_observation_broker.hpp` 已驗真捕獲派送，但沒有第二個真物理行為可承接。僅做額外感測、重播或被動 coast 不解決這個約束。後續作用在物理上應有所不同，不規定一定再碰、不把硬編情緒或固定策略當自主。

**最小版本路徑（待技術獨立可行性判斷）**。另選具名 opt-in `repeat-axial` codec（不改前版 gate、不將新 writer 加到已有資料庫），在同一實例的一個持久 W 裡，從 root 起同一個體、同一組兩剛體一路保存第一次、實際觀測、合法第二次作用所致物理續史；禁止跨試件搬記憶。盡可能重用前案原生 SQLite `Db/Tx/Query`、immutable request/receipt 語意、geometry/理想碰撞核及已核 `Probe/Recorder/Ticket` IPC 資料路徑。現有 `Broker` 持具體 `axial_contact::World`，不能無條件綁新 solver；**先判能否只在新版本針對共同 committed-row 欄位作薄 adapter**，首次樣本與第二合法意圖皆經真已提交變更與實際 wire，無第二可寫權威、無讀舊 revision 取得值或偽造真感覺。若需要複製完整既有 broker/authority／整個引擎、修改舊 solver 或舊 codec、放寬舊停損方能工作，紙案 HOLD，交上級裁決，不為一個題造通用大架構。MuJoCo依 AL§7只是參照（非必要本輪新依賴，不安裝）；獨立封存閉式理想球核算已能核最小作用域。無外部資料、裝置或未載授權物性，原作者定義合成球範圍保留。

## 2｜唯一功能假設與可達性（純紙上推導，不是新結果）

凍結狹窄作者物理域：mA=mB=1 kg、兩球 r=.5m、e=.5、gap=100mm、初始 xA=0/xB=1.1m、兩球靜止、X 單向導軌、無外重力/摩擦/轉動。tick60Hz。合法的第一 J=+1Ns 由實際定型 intent probe 在 t0 發出、提交，A 真接觸 B 於 t=.1s，事後 vA=.25、vB=.75。沿現有實際送達語意，在 tick11 成功 Advance 後捕獲本人約121mm、ready12，在 tick12 真派送且 ACK 才允許第二次同本人合法 intent（+1Ns）；若未送、權限/來源錯、逾期、未重新確認當前 W、不符資源/情境或已消耗第二額度則拒，不用舊 J 兜底。**這只是型別與因果入口驗證，probe 固定意圖不學習、不宣稱讀數選出了更佳政策。** Control 在同相同合法觀測、同初始操作與時序下不發第二意圖，真 W 照常延續；不是重設物理或 J0 假裝動作。

紙上 t=.2（tick12）時 xA=.125m、xB=1.175m，實際間隙=.05m，先前接觸後正在分離。若第二合法 J=+1Ns 於當前 t=.2 真提交，vA=1.25、vB=.75，閉合速度=.5，按同接觸律在 t=.3（tick18）可真再接觸；此後 vA=.875、vB=1.125，成對脈衝與耗散符合守恆。無第二作用的相同物理根則分離、不產生第二碰撞。於 tick25 真捕獲本人 post projection/outcome（ready26），紙上 A x≈.352083m（352mm）vs 無 J2 對照 .179167m（179mm），真後果應來自已提交 W，而非讀 proposal 值；不得根據不符預期挑掉失敗根。總外部動量/外功 J2 根 2kg·m/s、1.25J，兩碰撞耗散=.234375J，末 KE=1.015625J；無 J2 根 1kg·m/s、.5J，耗散=.1875J，末 KE=.3125J。獨立 COM-frame 有理 oracle 凍規則即可檢核，真測量仍未執。這個需求驗證**新作用的存在、可拒與持久後果**，不以這組紙上數值當隱藏知識、學習方法、預測成績或預設自主碰撞。

## 3｜建議關卡與停止線（未凍定數值試驗表）

最小兩個新根（明示同型 author 參數、不同合法作用操作，不是獨立學習樣本），不開後驗選題或原 I1 持出。原舊 codec 的 writer fail-closed，scope/去重/權限/來源/故障等不從當前世界另建 shadow。只可能新增一個**有資源上限的第二個真非零 typed J**；零行動不假提交；J2 行動前真已派送當期 lawful sample 與 actor intent，按現在 K 重新核來源/grant；首次已提交收據和實際物理史不能回寫，拒／回滾 W/K/B 與已入隊資料不被污染、同文重送不重複施力。沿已驗定型 broker 供後續真結果、保留 captured/ready/actual tick，probe 只收到合法本人 bytes，無 audit/DB/path 或任意 refetch。回重開/replay 兩體、兩次作用的帳、兩次接觸子事件順序、無再接觸控制的一次事件；原先樣貌、持久 identity 與真控制 path 不變。需要另鎖確切新控制矩陣（錯owner、過期/未送/第二額度超限、注入故障重播、duplicate、純觀測零寫入、wrong codec）與資源；**不先凍整體 PASS 門或開跑**。獨立審查需先確認前案兼容 adapter 足以、沒有隱藏 ground truth 作 action，且兩個實際新 world 的 oracle/控制可反證；不做 generic multi-contact/碰撞全域引擎，不擴成死亡、長期代理或正式多體 M2。

暫建議與兩前案同量級：1本機CPU、總 build+engineering≤120s、每程序≤512MiB、新原件≤16MiB；延期、超支、不能明確限定第二 J、物理不守恆、非法作用/錯 scope、重複提交或感測假派送任一即停，保存原件與未知。無 GPU/新依賴/第二主機/舊矩陣重跑/持出。這個紙案預期只取得最小 E0/E1「一個持續世界中觀測後的另一次合法作用確實改變物理並能回放」功能收據；即使全過，未提供記憶增量、模型優勢、完整個體/First Mind/I2或 First Genesis，已知動力可由強同資訊解析預測。

**成本/效益與交回**。若薄 adapter 可直接重用既有封閉契約，這比再對被動交點做微試題更接近原 §9.1 未交付的後續作用；且只有有限物理/交易工程，不需 GPU 或額外真資料。若要重造整個權威/感測界面，則邊際收益不足、暫停並交上級統整中控選擇合適 scope，避免過度工程。對 I1 的記憶方法增量另須真可達的同當前合法資料但不同先前合法史、新作用或下一機制的獨立後果、公平成本與同資訊強解析，不能用這個紙上設計自簽。**本案只提出紙案**；先兩個獨立科學/技術評估、回報可行／不行，子研發處評估有無值得承接的最小工程，上級正式採納權不變。此文件本身不授權實作或啟動測試，不修改 PROJECT_PLAN 的正式進度，不另啟外部來源或研究題。

## 4｜雙獨立紙面覆核與真正阻斷（未實作）

兩位覆核者獨立核同一初稿 staged SHA-256 `7ecb9b69313ffcd45d6edc595c0b3da2860568930d4c79292f1297c29ba53095`。科學反方確認節點、單位、第二真作用與無作用對照的全部紙上位置、動量及能量；此是真 MAB 後續行動需求而非 I1 同像題，但須有不複製舊系統的 opt-in adapter。技術反方獨立確認數學後裁 `ACCEPT_REAL_REQUIREMENT_AND_ANALYTIC_FEASIBILITY_ONLY / HOLD_IMPLEMENTATION_ADAPTER`：`private_delivery::Broker` 以值型別持有具體 `axial_contact::World`/`Row`（`private_observation_broker.hpp`），非 virtual `submit/verify/config`，內部 `pending/inFlight` 與當前 committed row 捕獲均私有。原 `axial_contact::World` 自身的 config/digest/append/verify/State/codec 也固定一次 J 與一次接觸，沒有通用可注入 policy 或 interface 可讓新 repeat solver 無改造替換。不能只在外面包一層把第二 J 對上舊 W，更不能以 macro/type 偽裝、派生類覆蓋非 virtual 方法、複製完整權威/佇列或另外建立可寫物理 store 規避。雖有 `Db/Tx/Query/hash` 及 `Probe/Recorder/Ticket` 可重用的低層零件，現階段未證明薄橋可實際重用已驗整個 broker/authority。

**子研發處當班結論：`HOLD_ADAPTER_COMPATIBILITY`。**（技術反方 `HOLD_IMPLEMENTATION_ADAPTER` 的上級交回名稱。） 不因紙上可達就擴寫原 solver 或啟動第三個工程矩陣。需要上級統整中控裁定真正的版本中立交易/codec policy 及 committed-row capture/queue 語意是不是值得有限抽取（舊 wrapper 保持原契約、另外證新舊相容，不能重跑封存試題）；若不值得，此功能延後，先交回已有效的兩階段資料與真約束。此為非同步交接的具體阻斷，不是發起人否定需求，也沒有原 gate 的計算結果。0 寫入/改動程式、0 建置、0 新物理試驗或評分、0 模型、0 GPU、0 正式主評/重播；只留紙上可行性文件。上級未裁前持續保留 `6a5c93b` 已有效工程收據與全部舊 HOLD。
