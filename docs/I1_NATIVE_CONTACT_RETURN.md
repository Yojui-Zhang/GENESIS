# 子研發處交回｜I1 前置雙剛體原生接觸工程

**RESTRICTED_ENGINEERING_RETURN／PRIVATE_AUTHORITY_HOLD。** 發起人新增尋找可行方案、必要時自研的指示，子研發處內部裁決准許 [唯一預登 7792ac3](I1_NATIVE_CONTACT_PREREG.md) 的 E0/E1 前置能力。新原生接觸、成對物理後果、受信研究端的延遲歷史快照投影及持久重播已有有限工程收據；未證實模型學習、實際感測取得／派送時間或完整 actor 私有權威／跨世界隔離。**子研發處不是統整中控**：本收件只交上級裁決，並非正式採納、升級、合併或開封權限。I1 First Mind、完整 I2、First Genesis 與 M1/M2 不變；[原 EV/R6 否決](I1_EVIDENCE_ADMISSION.md) 和 87a959d 的封存仍有效。沒有補跑 M05、O05、R6、K01、V02，不將新試件稱作真 G2 資產或實機物理。

## 1. 尋找、反駁、決策及治理軌跡

- 最先核對 `c5db2b8`、`PROJECT_PLAN.md`、AL-1.4 及 MAB-1.1：R07 與 §9.1 要真正 A/B 碰撞後果，R08 要持久、分支與重播；現有 `History` 只進時或改重力，封存 V01 的原生作用只在單體自由空間且要求 gap>1.3。舊 WF2 的 MuJoCo 只作參照，[WORLD_REVIEW](WORLD_REVIEW.md)已有等質量有限結果，並未接現行唯一世界。現有 `genesis_lite/world/registry.py` sphere 參考可以給明示的作者數值形態方案，不等於實物、G2 生成或正式產品部署。
- 獨立科學反方另查強來源 [OpenMCT v2](https://doi.org/10.17632/5xvg43r9r8.2)、[作者 data paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC13634765/) 及[控制器來源說明](https://github.com/AlejoBSmith/DC_Motor#digital-controller-deployment-and-pwm-comparison)。其實際電機 14 logs、>60k 列、REF、encoder、DT、電流與 PWM 等是有價來源；DMM 異步且 age 不證完整積分／通訊時界、毫秒時間解析、程序與增益不同；沒有已核逐根事前封存計畫／開始／重置／全部嘗試分母，PWM 也非獨立端部作用量測，故無直接 I1 准入。可作未來有新證據時的實機來源參考（[作者硬體論文](https://doi.org/10.1016/j.ohx.2026.e00794)約 US$100 基本裝置，不含測量儀器、不是本地估價），本輪沒有下載其資料、聯繫作者或訂購設備。這次非原 EV/R6 核定中的第二次替代試驗；依發起人新指示做唯讀新方案評估。
- 科學覆核支持利用具名原生兩體、獨立 COM-frame 有理數核算、相切／終點／分段、意圖與實際作用分離。指出 AL §9.3 純讀不得寫 W/K/B，原紙案更正後雙審核對精確 staged hash `5e3ab58a4e1190216df1cc9c0326b3a271fff3e3e8a29c246c69fce02afde379`；新稿明示一個 codec 一個 W 權威、未取得正式 G2→Studio 門。
- 技術反方指出 e 與初始 B 速和真間隙同時未知會混淆慣性，量化後當下同封包不表示精確全態同；不能假造物理 reset、直接交出接觸真值或預設有再次接觸。`agy gemini-4-neon-high` 有文字的獨立反審亦要求凍結 e、初始狀態、J、讀 tick、量化格，等許可當前封包但不同舊史且有真後果才可量記憶增量；不可硬猜。此為方法反方意見，非物理量測。子研發處內部裁決按這些反駁收 E0/E1 前置工程，不開 I1 主評。實作後雙反方均再指出受信 CLI 的 caller principal 未達真正 actor 隔離，故列明 HOLD，不能用物理正結果抵銷。
- 重新閱讀原始治理：`AGENTS.md:9–13,19–21` 指令更新、預算停損、失敗保留、最小測試、分段備份；`PROJECT_PLAN.md:38–43` 唯一主線、雙審先於凍結、不得用同構試件及重開持出／推進 I2–I5；AL §§2、9.2–3、10.1–3 單 W、資訊邊界、原子拒絕與結果時界；§5.5–6 預先定成本、全分母、舊硬門及「同假設三組實質不同的受控實驗無收益，停止同方向加時」，§7 只以 MuJoCo 等作比較。按更新的發起人授權與已推送紙案只執行一次開發工程矩陣；不重跑已封試件、持出或擴張實驗。

## 2. 新提供的實際入口與世界契約

只新增 [`axial_contact.hpp`](../native/world/axial_contact.hpp)、[`axial_contact_cli.cpp`](../native/world/axial_contact_cli.cpp)、[building script](../scripts/build_axial_contact.sh)、[獨立有理數工程矩陣](../tests/axial_contact_engineering.py) 及[MuJoCo 新參照](../tests/axial_contact_mujoco.cpp)；實作於執行前凍結的 staged diff SHA-256 `79fbb228fcaec9fc57e1b9da454fe5028241b63abe7e035e0c0bdeafb3f4cf53`。使用 Qt/SQLite/C++17 既有環境。每個新實例只有一條 native opt-in `genesis.axial-contact.si60.v1` 事件權威，自帶空 legacy `history` insert fence；沒有另存一份可寫物理表。具名的 A/body、B/body、半徑、作者質量、e、單位、軸向適用域均寫不可變 registry。意圖 `Impulse(A,±1)` 實改本人速度；`Advance` 在步內求首次碰撞、成對脈衝、耗散，原子提交物理狀態及事件。`revoke` 是受信 operator 顯式 R/許可事件；無物理 J/B 更新，非讀取副作用。`observe` readonly 只返回合法 `OK` 7B 或 `UNKNOWN`/`DENY` 1B；讀取不改 W/K/B。受信 CLI `audit` 另取整史／物理真值作重算，不送 actor。無通用動力、旋轉、摩擦、變形、新分支能力，也沒有正式 GSC 部署或自主 actor 程序。

相同 request 與 payload 回同 digest；過期、錯 scope、J0、同 ID 異文、故障、legacy writer 及接反 codec 拒；退出後新 CLI 讀取從 root 重算、核實舊內容與現存事件鏈，不重新執行原世界程式。舊 `native/world/history.hpp`／原檔完全不改。命令實例參數由受信開發根固定，這不是正式共用世界變更。

## 3. 原始結果、成本與保留原件

[精確匿名工程清冊](I1_NATIVE_CONTACT_CUSTODY.json)。唯一一次建置＋運行 exit 0，實際 4.73 s wall、最大 RSS 280,640 KiB（約 274.1 MiB），總暫存目錄 520,945 B（包含目錄），單程序 `ulimit -v 524288`、CPU affinity 只一核、`timeout 120`。原件19檔、512,753B，從新實際 `/tmp` 執行目錄逐位元核對後保留於 gitignored `runs/i1-native-contact-7792ac3-qx26qW`；原 `commands.json`、11 SQLite 檔（10新 contact、一新 legacy codec 負控）、兩個執行檔、空 build logs、結果、時間及全部退出碼保留，摘要見清冊。無舊試件、訓練、holdout、第二主機、GPU、依賴安裝、實際硬體致動或正式主評（0/0）。不再跑矩陣以取得漂亮結果。

| 實際執行分母 | 結果 |
|---|---|
| 107 次真 native CLI 程序：10 init、14 impulse、24 advance、18 observe、36 audit、3 revoke、1 legacy-probe、1 fresh-legacy init | 98 exit0、9 exit1 全為預期負控；無非預期測試中止。命令返回與學習樣本不同。 |
| 10 個 contact 世界（含分離／遠離、同外觀雙生、耗散、端點／初始相切、分段與 authority）；另一個新建 legacy 負控 | contact 世界共43列已提交 revision（含10 root 及行政 R，不把列當獨立物理或學習樣本）；7 個實際物理接觸事件。 |
| 私尺18次 | 9 `OK`、3 `UNKNOWN`（未到可讀時間）、6 `DENY`（錯 scope／撤權／過期頭）；不是 18 個成功感測。 |
| 9個預期非零退出 | 注入COMMIT前故障、錯作用scope、同ID異文、過期advance、錯行政scope、J0、legacy writer、錯codec audit與advance。全部保留；故障及拒絕後原 DB bytes 未變。 |
| 獨立有理 COM-frame oracle | 實際兩球末姿態/速度、接觸唯一數目、首碰時間、外功、相反脈衝、能耗、零接觸與分段末態均依預登容差核算通過；同版 cold read/replay 舊事件bytes一致。不是現實實測或外部盲評。 |

**實際反例**。同形、同 J=1、e=1、mA=1kg；mB=1kg/3kg 兩根實際接觸都在 t=.105s 附近，A 在 tick6 查詢 root 與 tick5 已提交姿態得到的允許 pre packets 完全相同（0mm@0→1、83mm@5→6）；本次 tick11 的 nominal sample 先被 release gate 拒，實際 tick12 查詢歷史投影才返回：A 分別 105mm、66mm（在 tick12 查詢 tick10 歷史姿態亦為105/74mm）。同時 tick12 本人 position 約 .105/.0575m，B 約1.200/1.1525m；實際 vA=0/−.5m/s、vB=1/.5m/s。早讀／錯scope／撤權時成對合法封包相同，不能自此判別慣性，並未運行策略猜答案。mB=3kg e=.5 的耗散=.28125J（末 vA=−.125、vB=.375）。末點 t=.1 恰好碰撞只計一次；相切向內 t=0 只一次，向外、無 J、遠離皆零碰撞。這些均為已提交世界的有限虛擬後果；不測規律改變、材料真值、記憶或學習。

**獨立 MuJoCo**：沿用已存在 3.17.0 C API，不改其安裝；新8例、2個頻率240/480Hz×2質量×無/有J，0假接觸，有作用四例 B 真位移正；最大動量殘差 1.54365e−7 kg·m/s。無J皆0動能；作用後軟碰撞末動能約0.1308–0.2542J，與理想硬彈性0.5J並不等價，位移也不同。因此只收物理方向／非接觸／量綱及守恆參照，不聲稱數值後端一致、真物料或模型方法通過。8例全結果及成本原件留清冊。無第二可寫 World，未將參照求解器狀態輸入 native actor。

## 4. 未過的個體邊界與停損

**HOLD：真正 actor 隔離／跨世界來源票據。** 現在 CLI 以受信操作者的 `principal` 字串檢查作用和私尺 scope，`observe` 以呼叫時所選 DB 及數值 current/source revision 查其單一鏈；caller 若取得 raw DB/CLI，可自行填 `private-A` 或 `operator`、選另一個 DB、直接執行 `audit`。兩個新根可能有相同的 actor 名稱和數值 revision。此外 `observe` 在呼叫當時才從已提交舊 revision 投影；tick10/11 的真姿態已存在，但本次在 tick12 才查舊列，沒有在 tick10/11 實際捕獲、提交固定量測封包或入隊以及其後派送的事件。封包內 sample 與 available 只表示按規約允許的歷史資料時界，不能冒充真正取得／送達時界或允許本人回頭補忘掉的歷史。故本輪實際感測取得、佇列與首次可見時刻的證據缺失。沒有獨立 actor 執行程序、不可偽造的 world/body/source capability、跨世界錯票對照、一般防篡改或 OS 隔離；未測任意已授權舊史查詢與有界記憶限制。摘要與重算只驗一致性，非安全簽章。故已驗**受信研究端 typed logical filter 和純歷史投影／release gate 封包**不等於真正強制 G5 私有權限；不能自簽預登個體權限全門、不能正式收 I1/I2。純觀測不改 W/K/B 與 admin R 分立仍已驗。未見機制、真正自然再次接觸和具有相同當下合法封包但不同私史的自然對照仍未知，未執記憶／模型測試。

子研發處依硬門停在此處，不修凍版再跑、不用重新命名掩蓋。可行**下一個依賴（另案預登）**：單一控制者在合法成功 commit 的指定 tick 真正捕獲固定 7B encoder 封包並依授權排入有限佇列，記取得、最早可用與實際派送三個時刻，發放只給指定 world/session/body／來源與當期權限；演員面只收 typed feed／自身意圖，不能任選舊 revision 或接 DB、audit、receipt，不得漏讀後回填。覆核封存 V01/O09 的真 IPC 可逐件重用處（不重跑），測 foreign/stale/revoked/early/duplicate、buffer 溢出、回滾與冷重開失效，固定實際早期包與後期真分離，但不再重跑碰撞矩陣或計認知分數。不得用 caller 字串冒充真隔離。若現有執行環境不能提供可信邊界，明示 HOLD，不另做通用安全層或影子世界。正式科學題與模型收益仍須另交上級統整中控放行，原停損全部保留。

## 5. 操作入口與回退

下列重現入口**僅作封存索引，不是重新執行許可**。原唯一執行以 `OUT` 新臨時資料夾和 `run/` 空目錄開始；以本機可用單 CPU `taskset -c`、`timeout 120`、`ulimit -v 524288; ulimit -f 16384` 包下列命令。`MUJOCO_LOCAL` 只指已核版本3.17.0的既有授權本機資料夾。完整實際 shell 時間與子程序參數見保留 `time.txt`，不公開私人主機路徑：

```bash
bash scripts/build_axial_contact.sh "$OUT/native"
g++ -std=c++17 -O2 -Wall -Wextra -I"$MUJOCO_LOCAL/include" tests/axial_contact_mujoco.cpp "$MUJOCO_LOCAL/libmujoco.so.3.17.0" -Wl,-rpath,"$MUJOCO_LOCAL" -o "$OUT/reference"
python3 -B tests/axial_contact_engineering.py "$OUT/native" "$OUT/run"
"$OUT/reference"
```

控制端 `init DB WORLD MASS_B E2 GAP_MM`、`impulse DB private-A HEAD ID J`、`advance DB operator HEAD ID TICK`、`observe DB private-A CURRENT SOURCE`、`audit DB` 為實際工程 CLI。原文／參數、指令、合格與拒絕、每個世界的連續收據與摘要是本次證據。回退為不採用本 opt-in 新檔／另提交撤回，不修改 legacy 世界或 Git 歷史。Git 只提交可公開的新程式、文件與匿名工程清冊，原件不推；最終 SHA 另由內部交回訊息列，請上級裁決採納範圍。
