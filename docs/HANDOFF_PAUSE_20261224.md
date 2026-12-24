# GENESIS 暫停研發與下一位接班交接（2026-12-24）

**PAUSED_BY_OWNER／使用者指示暫停。** 2026-12-24 08:54（UTC+8）發起人明示暫停所有 GENESIS 研發；主控已停用自動續研。這是保留進度、依法交接的暫停，不是取消專案，也不等於硬目標、研究方法或正式驗收已完成。本次唯一新增工作是現有證據的文件化交接，不是研究／測試／下載／解碼／訓練／新派工。**下一位先唯讀盤點；在發起人明示恢復之前，即使舊 AGENTS／HANDOFF／PLAN 有自動接續文字，也不得自行啟動研究、重播、工具修復、換名補跑或外部模型。** 不要求發起人逐題操作，但恢復整體工作必須由發起人明示。

## 1. 版本、責任與運行狀態

| 項目 | 核對結果（暫停交接撰寫前） |
|---|---|
| 原專案／研究工作樹 | es912，`/home/6T_HDD/GENESIS-I1-FIRST-MIND`；原主專案 `GENESIS_Model` 及其他 worktree 不在本次修改範圍 |
| 基準／研究起點 | M04 交接 `c095aeb61a55a843ff6bf78c5ebd90238db9a657`，為目前研究 tip 祖先；上游歷史見 [RESEARCH_HISTORY](../RESEARCH_HISTORY.md)、[舊主控覆核](R16/FINAL_REVIEW.md)、[原停止交接](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/HANDOFF_PAUSE_20261223.md) |
| 暫停前研究分支 | `dot/i1-first-mind`，HEAD `24f9148a01f9e149f64ac5e9c733661d0a4a9aad`，`origin/dot/i1-first-mind` 和即時 `git ls-remote` 同值；最後研究題 K01 已結案。再上一筆 `2289e415937252f181ec967c5e53012ffa91874c` 是一次小build/人工收據；原K01程式凍結 `ff8ea9bcfcaa5a08660f3a1af6f29e4f4c6f54ba` |
| main | 本地 `main`、`origin/main` 與即時遠端 `refs/heads/main` 均為 `082cc9a40a69381435ff03465201f0bf06983d29`，本輪交接不改；研究分支不得直接覆蓋main或正式部署 |
| 工作樹與進程 | 暫停交接撰寫前 `git status -sb` 只列分支且無變更，確認分支與遠端一致。以當班工作樹、各已知研究程序／原件命名關鍵字唯讀檢查 es912 同使用者進程，無吻合本輪執行中任務；不代表整機空閒，未終止任何進程、不查他人工作或使用第二主機。本交接提交後主控另核分支並 exact push |
| 責任制 | 發起人掌握恢復/正式標準；主控唯一接班與公開推送裁決、實作者唯一寫研究工作樹、獨立科學反方與技術裁決分別覆核（不共同調目標或代簽原件）。Gemini 外援曾只作公開/匿名協議反審；無文字或啟動失敗不計投票，暫停後不啟用。不得將此紀錄當額外服務帳戶憑證或權限 |

接班**只讀**可使用 `git status -sb`、`git rev-parse HEAD main origin/main`、`git log -5 --oneline`、`git ls-remote origin refs/heads/main refs/heads/dot/i1-first-mind`、`git merge-base --is-ancestor c095aeb HEAD` 等。若在另一工作樹，先對比本專案與分支、勿切換／清空使用者原來的工作；不要以 `reset --hard`、覆寫舊DB、重新生成物理史或 `git clean` 清除保留原件。當前文件提交僅暫停交接，承接上述最後研究 tip（原完整結案未修改）；不自行推送 main 或任何其他分支。

## 2. 這輪究竟完成了什麼？（從 I1-M05 至 K01）

以下收件不是新的正式產品升級。每項連結是事前門、程式入口、完整分母、強比較、負例、資源、原件checksum與回退點的首選索引；不可從本摘要推導未列的能力已過。主評唯一；只有原工程全門完整才同版唯一重播，失敗、未知、未執分列。

### 2.1 I1 記憶／喚醒／反思／在線學習與控制

| 工作包／最後研究節點 | 依法收件或保留的結果 | 仍缺／不得升級 |
|---|---|---|
| [M05](I1_M05.md) `10f4a67` | 64根，條件偏心96/96方向有據、中央同史0/96；四錨簡法的覆蓋更高 | 不普遍辨識感測反向／規律換向，不升策略 |
| [M06](I1_M06.md) `634bcd7` | 128根，1,920/1,920合法撤回重算，B12保留舊技能、異站0/6,144漂移 | 穩定/未變站損失超門，變動場B12 0對/1,016錯/8未知；不稱刪票修世界或預測增益 |
| [C01](I1_C01.md) `48ea7e4` | 64根、896回合，7B時鐘狀態及共同軌跡的喚醒／真讀成本 | 混合普通及洪流效益輸強事件＋alarm；缺測/慢漂可能漏，不實測整機能耗 |
| [R01](I1_R01.md) `551df21` | 128根，真一次查證，演練/簡最大不確定/精確VOI 256/256同點、毛資訊值追平 | 無新資料不當新證據，淨效益門敗，錯減不等於正確率升；無反思方法優勢 |
| [L01](I1_L01.md) `7667116` | 三獨立真輸入歷程、每候選14真權重更新；有限同物理族凍結遷移較cold差分好 | 強RLS與結構法更佳，鏡像負遷移、反轉後回原規律3/3遺忘；非自主控制 |
| [L02](I1_L02.md) `304b299` | 39配對世界、三個真訓源，保護舊參數可證 | 無標籤回取聯合門敗：回A縮差但新B/不回B各超門；同容量最近誤差路由更佳，不調參重跑 |
| [L03](I1_L03.md) `d913373` | 主評1080真政策分支、90反事實；正側近標NLMS/RLS/結構1/12、8/12、6/12，割線12/12 | **INCOMPLETE/HOLD** 唯一重播第14父timeout，13/18父858完整庫相同，後未完成；主評僅探索，三學法皆不達10/12，不升控制或補跑 |
| [L04](I1_L04.md) `ebe0b9c` | 已知量程下有界主動取得訓練讀數，三主組MAE1.3733mm vs等費固定37.2956/52.9666mm；120庫，源封34B，未見新作用先封雙預測，24條件負例／unknown全留 | 強同資訊向內／連續區間解析等價；只有限A0主動資料取得及同族凍結預測，不升新採樣法、控制或跨機制 |
| [L05](I1_L05.md) `161e745` | 96庫、672原步；外授目標且合法已知幅度/未知方向，A/F各12/12真終點與零末速，等首探遮尺／無首探／固定全序各6/12；已達不用首探 | 真有6/12初探短期遠離目標；強固定F9解析1.181Ns優於A1.204；已知側不同合法先驗，不把所有省費歸方向。非學得資訊動機 |
| [L06](I1_L06.md) `b7ddb27` | 真2源31子、830原件SHA不變，實撤root01用途後30舊子拒、P本人合法獨立後果可重建、Z未知、無私史權C拒、未撤X不受影響；一帳本/0世界步 | 僅受託研究新資格命令，不是一般資料刪除／模型遺忘或全域ACL；過去物理不抹除，歷史收據不是當前准入 |
| [L07](I1_L07_CLOSE.md) `6bd3227` | 15真訓run一次、320B凍父、8真holdout完整雙評；每輪239,656合法標籤、5,112目標缺標；14法全比較。強R18/E18同父在線各改善10.0113%/13.5387% | **HOLD_METHOD**，只有限真閉環觀測適應。NL .955677ADC輸E18 .894041，Passive退化超+.1門，對自己的固定父提升亦不足。無因果干預、跨機制、長期記憶或上線；聚合G/b及權重不能直接作合法個別downdate。不可換部署、跑L08救分 |

### 2.2 I2 既有／隔離世界、權威、合法行動與私有感知

| 工作包／最後研究節點 | 真工程收件或停止點 | 尚未成立 |
|---|---|---|
| [E01](I2_E01.md) `924c1fe` | 隔離原A0Journal，同transaction物理/2B私史，2父12真正新程序；相同撤回在不同私史影響下一非零作用，舊物理前綴不改，故障/重送核 | 非正式WorldRevision/GSC整合或真學習 |
| [E02](I2_E02.md) `b6fb763` | 62前綴、302晚教、544終局，個體真探測校準定量增益跨新數值目標，名義30/30與強minimax同；漂移、遮蔽、量化及不可達保留 | 有限同族真增益，不聲稱跨物理學習或長時控制 |
| [E03](I2_E03.md) `7567ca0` | 90終件，停機84真世界步而0政策；有擾動8/8末段保持位置與低速、盲0/8，強解析8/8同 | 全時窗非始終在帶，無整機省電或長程自主保持 |
| [O01](I2_O01.md) `57d9fc0` | 原History既有權威局部3B量尺，4世界272申請：32值、32超距未知、16略過、192拒；原世界0寫 | 可信投影，非一般安全、全態直接給actor或施力 |
| [O02](I2_O02.md) `c35544f` | 10閉庫，14真舊正常INSERT受fence，v2續4真coast且同原solver；保留舊前綴、回放、回滾，已交接不可原地降版 | 僅opt-in研究副本單寫者coast版本交接，非正式Studio或GSC |
| [O03](I2_O03.md) `327c9c3` | 15閉庫，9真有單位非零J、26coast、13合法延遲後果；明示作者研究質量、原v1/v2真寫拒、同tick作用+能量核 | 不冒充G2動銷真質量；外授意圖非自主作用選擇 |
| [O04](I2_O04.md) `1b9a5cf` | 13庫；本人先真J→合法尺→2B與W合併，12正常重啟兩查/兩略/八未知；一故障不回灌 | 同資訊閾值完全追平；不證新學習、資訊最適或省能 |
| [O05](I2_O05.md) `31a91ba` | **INCOMPLETE/HOLD** 凍真G2資產與歷史來源前置，唯一正式閉庫監護不能證明，0/8幾何量測、0程序、無replay | 不可聲稱短銷射線或真Studio幾何結果已驗，不重跑 |
| [O06](I2_O06.md) `9389fcc` | 原短銷幾何閉合積分、尺度與獨立正柱驗；V=.003830215855m³，長規及套筒物性不可代用，均勻密度才可定幾何慣量/ρ | 原實物的質量、密度場、真質心、慣量、作用權與安全仍未知；拒授SI力 |
| [O07](I2_O07.md) `dac743e` | 具名作者均勻衍生體，固定掛點真私尺→相反非零J；M/S4/6，兩不可達留，正確點＋offset等價 | 不證3D必要、真物性、學得控制或動力接觸 |
| [O08](I2_O08.md) `bc4607f` | F4/4，遮B/U各2/4，兩次完整執行；保留作用／持久目標後果數據 | **HOLD_PROTOCOL_SKIP_EVENT**：20筆S,j=0與非零S共用物理事件reducer，違原SKIP契約；不以自評PASS、零功或再修補挽回 |
| [O09](I2_O09.md) `8457074` | 同一SQLite、同已提交父真兄弟、交錯續寫相反非零J、兩枝獨立head/全球gen、真重開、局部讀與錯枝拒／原子故障 | 兩枝是反事實，不是互動兩自主個體；可信CLI非秘密認證；不開O10 |
| [V01](I2_V01.md) `ee10691` | 真四生命線，各同單一W/B權威、真本人校準/一次教學/離屏/冷PID；57W=20J+37C、28B-only；保留兩達、撤兩UNKNOWN而不造J0，原子W/B／授權世代與故障核 | 合法已知固定姿態同物理族，手工規則，2/4終達；非活Studio、完整I2、新欲望或學得控制 |
| [V02](I2_V02_CLOSE.md) `3d72131` | 六生命線兩具型別外授承諾、期限/真衝量quota，6/12履件、10/18值，88W=32J+56C、74 B/130複合；真正兩腿冷啟、合法停尺才credit，撤負例 | 強同資訊完整有限planner等價，未履全報；非I3、自生目標/長時泛化。全proposal跨request cache靜態NO-GO（成功P推Brev，舊版本失效、歷史同key不喚actor），不開V03 |
| [K01](I2_K01_FINGERONE_CLOSE.md) `24f9148` | 具名ODRI名義3R，原Rigid核、8F×6frame，6拒及6觀測，雙正式報13744B完全相同；P*完整精確兩支，同觀測不可選唯一，另肘分支；越界證無解、可達rest域外UNKNOWN | **ACCEPT_NOMINAL_KINEMATIC_EXACT_DOMAIN_ONLY**；不是實機sensor、mesh/接觸/物理/控制/通用IK、新模型或正式I2/I4。停止K系列及新增正式試驗 |

另見 [I2 原型矩陣](I2_PROTOTYPE_MATRIX.md)（各能力之歷史來源與仍缺；不能把獨立版本全部混成一個已驗個體），以及[V02之後的完整最新結案](I2_K01_FINGERONE_CLOSE.md)。AL的世界已提交事實、觀測、信念和研究假設仍分開；任何actor只得合法私有資料，稽核全態不得接成actor輸入。

### 2.3 真外部資料與工程停損（不得把未執科學當成功或失敗）

| 來源、封條及收據 | 狀態／精確界線 |
|---|---|
| [Two-Tank v2.0](I1_TWOTANK_SOURCE_REVIEW.md) / [固定切分](I1_TWOTANK_SOURCE_SPLIT.json) / [真父](I1_L07_TRAIN_RECEIPT.md) / [L07結案](I1_L07_CLOSE.md)；[官方 DOI](https://zenodo.org/records/23529910)，CC BY4.0 | 15train/2dev/8真持出已完成。先前閉環真觀測兩拍因果封預測，不給未來控制或目標；u 是紀錄命令而非實測流量，缺尺不是0水位。父320B SHA `f04aff2103b773f778e87bc7fd01e7a1050fd409742e4f7e37c4fa01e2bb612a`，雙公報SHA `9ac62d5f302d8ebc35a987fd30272f401aebca5d2383543252f4a59ebee63b93`；來源、train、雙8真run原件回原收據。候選方法HOLD，不再訓/開資料，不自稱真干預或跨工況機制 |
| [DGLTPS v2](I1_DGLTPS_SOURCE_REVIEW.md) / [固定切分](I1_DGLTPS_SOURCE_SPLIT.json) / [S01](I1_S01_CLOSE.md)，[官方 DOI](https://data.mendeley.com/datasets/r92bsc5ksw/2)，CC BY4.0 | 先來源資格兩個允許的低流量sine/saw表；真1201有值列不裁，README差異保留；低中sine/saw四train，高全三及低中Multi_step五holdout事前凍。**S01 SOURCE_PREFLIGHT_INCOMPLETE/HOLD** 原合法0B目錄項與全entry=file-only凍gate衝突，唯一真train prep exit1 .12s，0新增XLSX/labels/updates/父/holdout。不是共享梯度或方法科學敗；不改凍版、補跑或換名 |
| [SRC-G01一般metadata工具](SOURCE_METADATA_GUARD_CLOSE.md) | **INCOMPLETE_ENGINEERING/HOLD** 首次family索引錯0案例；唯一批准索引修正後50/54實呼叫、49符合，N25b錯層（父CRC metadata先拒，未到child CRC讀），4未執。兩失敗與監護保留，不改guard或用此未收件工具讀真source；S01原停損不變 |
| [GP官方資料](I1_GP_SOURCE_PREREG.md) / [六根原hash manifest](I1_GP_SOURCE_MANIFEST.json) / [P1/P2](I1_GP_SOURCE_P1P2_RECEIPT.md)；DOI 10.17617/3.ZT6K7P、CC0 | P1/P2真source transport/中央metadata獨立ACCEPT_METADATA_ONLY，221,598,675B原wrapper+6 opaque NPZ；6/6外CRC與官MD5/SHA、30中央葉270欄exact、0 NPY header/values。不是實NPY CRC/數值/時序資格，官方命名/作者程式不證DAQ因果 |
| [GP P3](I1_GP_SOURCE_P3_CLOSE.md) `09d7e63` | **INCOMPLETE_ARTIFICIAL_CONTRACT/HOLD** 唯一21人工固定矩陣前置全造，7實行6符合，N04非法AST Call已安全拒但原因 `header_dtype` 非預登 `header_literal`，14未執。所有真GP training/validation/test **0 NPY header/values/row**，無模型。不得改reason、fixture、reader補跑、另造同題工具或開GP真資料；P1/P2已封metadata仍有據 |
| [ODRI FingerOne](I2_K01_FINGERONE_PREREG.md) / [K01](I2_K01_FINGERONE_CLOSE.md)；[作者原commit](https://github.com/open-dynamic-robot-initiative/robot_properties_fingers/tree/a1dfd635750ab9466e6dd5a421848819b1c62d7a) BSD-3，©2020 Max Planck Gesellschaft | 僅4原text+LICENSE13,683B、固定手工名義鏈來源。無GP解碼、xacro執行、mesh或實機。保原License/credit/disclaimer；名義限位不是真硬體安全與物性 |

## 3. 原件何在／如何驗，不複製私有資料或重新運行

此工作樹既有 `runs/private-world-receipts/` 的 m05、m06、c01、r01、e01–e03、l01–l06、o01–o09、o02-source、v01、v02 等真前綴／主評／唯一重播／中止監護副本，以及l07-train/test/engineering、s01-formal/engineering、src-g01兩停止、gp-artificial/p1/p2/p3等原件的命名子目錄。`runs/public-research-sources/` 下既有two-tank-v2、dgltps-v2、fingerone-k01-a1dfd635。官源GP wrapper／六NPZ原件在原受託專屬本機source custody（es912 `/home/es912/.genesis-gp-source-ghQPFI/`；只記先前合法搬運與保管位置，本次不進該目錄、不開任何GP檔），[原精確逐檔SHA/MD5及中央清冊](I1_GP_SOURCE_P1P2_RECEIPT.md)。恢復時若需存取，必另得主控授權；不公開雜項檔路。`runs/k01-engineering/` 三個原件目錄見K01結案。這次只確認有上述目錄名稱，不讀任何raw內容、不重算源檔或重新解碼。所有實際原件的原SHA/CRC、數量及原tmp／私存清冊以各原收據為權威；若接班機器缺本機私副本，先回報並經原保管人取得**同byte**原件，禁止從新世界或重新下載推定相同。Git中公開aggregate不能替代私有原件，重建物理世界不等於保留舊已提交事實。

- 從各包結案連結取得精確commit、raw清冊hash、源pin、公報hash、原件受託位置和分段時間。`docs/*_RESULTS.json`、`docs/*_CUSTODY.json`、來源split/manifest皆是公開已封索引；有真私B/IPC者只按公開 aggregate/校驗值回查私存。L07雙公報與raw按[結案 D](I1_L07_CLOSE.md)（200件65,578,108B，兩真評分原件；另訓40件），V02按[結案 4](I2_V02_CLOSE.md)，S01/G01/GP P3按各停止原件清冊，勿把未執fixture當實結果。
- K01最後真報13,744B、SHA `71789f6aaa82cd7d56a046b2ded275759e06c05c1e18643a8613250468ff77c8`。原source清冊 `37a612103e44dafc6b72d931572a47b28014ff00d79867e5cac88e0ebe034bec`；build＋人工 `f9931fbc9ee0fee714da0bf25542ca0c7cc52b2eb5932265f526f209e8a76eb5`；正式main `db7cdb610fbc2c5d26a71805ed54173f696776b6af74a8e27ec139d7dcfefe06`、replay `113671350074f63b0d850e5e6e5ef8006786dfdd333d717c1651946465477d1d`（雙164件82,846B不含兩清冊）。兩輪17真child各不交，非再次測試的要求。
- 原證據和失敗原件保留本機gitignored及原tmp，從未授權清理、更改歷史或上傳私密raw；下一位不得 `git add -f runs/`、分享私有B、私史、全態資料、個人權利資料、金鑰或登入資訊。任何跨機須重新核授權、來源與雜湊，採原權限和最小可讀資料；憑證不寫交接、Git或外部模型。

## 4. 已有可操作試件與可重現入口（只作文件索引，暫停中一律不執行）

下列命令族是歷史凍版／研究CLI而非重新執行許可。先讀連結中的原資源／失敗／authority版本及ACL。能操作新具名合成研究庫不等於可以直接接現有Studio、一般使用者權威或硬體。所有原正式主/重播名額已耗用；任何示例只能在未來明示恢復且獨立批准新需求後選全新受託實例，不能重跑原根。原GSC/G4與production路徑並未授權。

| 歷史入口（不執行） | 已封用法與注意 |
|---|---|
| 原隔離A0橋：`scripts/build_first_mind_bridge.sh`、`scripts/build_quantitative_bridge.sh`、`scripts/build_offscreen_bridge.sh` | [E01](I2_E01.md)、[E02](I2_E02.md)、[E03](I2_E03.md)各完整原命令及原件；不是現行Gravity60正式整合 |
| O04：`scripts/build_world_experience.sh`、`python3 -B -m scripts.study_world_experience start …` / `resume …` | [同行真正start→resume](I2_O04.md#用同一個研究世界操作-start--resume)，原父需真受託來源及全新目的庫。新PID本人只合法2B、可查/略/UNKNOWN；稽核不可回灌 |
| O09：`scripts/build_branching_mount_world.sh`、`python -B -S -m scripts.world_fork_cli --bin … --assets … --db …` | [同行操作命令](I2_O09.md#同行操作入口)：`init`、`ticket`、`checkpoint`、`fork`、`act`、`coast`、`observe`、研究側 `inspect`；每成功提交全球gen變，必重新簽發K，錯枝／舊票不能讀或追加。禁止既有主庫建根／分支改寫；ticket不給actor |
| V01/V02：`scripts/build_continuous_world.sh`、`python -B -S -m scripts.world_individual_cli --bin … --assets … --db … --batch …` | [V01歷史異根warm/cold batch](I2_V01.md#同行操作入口可信研究操作者非本人接口)；[V02型別與異根命令](I2_V02.md)；同一具名W/B authority、本人從合法B恢復，不重教。V02 opt-in兩承諾與quota，服務先新合法停尺，不能命令錯phase偷偷提交後報錯；不可跨舊codec或shadow world |
| K01：`tests/k01_fingerone_kinematics.cpp`、`scripts/k01_fingerone_study.py` | [小build及唯一正式原命令](I2_K01_FINGERONE_BUILD_RECEIPT.md)、[雙正式結案](I2_K01_FINGERONE_CLOSE.md)。精確名義證書與3R frame僅有限域；binary凍定，已完成，不重新build/run |
| L01–L07與可重現對照 | 各包完整事前文件、freeze、強基準/原始報告；[L07父](I1_L07_TRAIN_RECEIPT.md)與[真持出結案](I1_L07_CLOSE.md)逐時封預測。暫停中不讀真資料、不訓練、不補試，強參考不是可直接換部署的候選 |

## 5. 科學總結與正式門（不可混成已完成）

- 這輪找到有限可驗工程：合法私有觀測、來源級撤回/重建、單一寫者與同庫反事實、本人短史跨PID與教外授承諾、限時真物理作用/停止後果、主動取得資訊的成本價值，以及同類真數值校準；但多數方法被同資訊解析追平，若更強基準勝出或實用聯合門敗則不升方法。真閉環L07提供有限觀測適應而非因果律；L03控制試驗與S01共同參數未取得完整正式科學證據。**沒有一個已學個體同時跨所有研究能力和物理機制驗收**。名義機構K01的逆解歧義證書說明資訊邊界，而不是感官或自主學習的證明。不同外觀/功能/物性、三維呈現可以解耦但不可假定轉移；未證跨具身、跨獨立物理機制、不可見信息識別或主觀意識。
- [AL-1.4唯一架構](ARCHITECTURE_LOCK.md)、[MAB-1.1原始需求](REQUIREMENTS.md)及原G1–G5、World Core/World Learning、GSC的角色與正式升級查核不變。M1影像擬真/可控/時間一致等正式盲驗未達，M2持久世界與非腳本個體／物理材質／多體未達；First Mind、First Genesis、整體I2、I3自主情緒/欲望、I4跨身體多體、正式G4/GSC均未達或未驗收。既有視覺／語言結果如舊R14 R18等不因重排而刪或被弱化；原正式R18-D P01未建、A3、A4、P1F、B42、G5升級等HOLD原樣。[歷史](../RESEARCH_HISTORY.md)只供追溯；不因交接將延後變完成。
- 工程教訓：凍前查真source外包metadata、實際schema/doc衝突、合法時序與strong baseline、真正fault layer及原件保存；人工成功不等於來源安全或科學；區分安全拒與預登硬門不符、前置中止與模型失效、完整未通過與未執。任何新題都必留全分母、反例、缺測/不可辨，原生R/clock/作用／資源的真記錄，嚴禁改分數／換名重測／事後容差。原GC/硬體安全及權限不能被合成試件替代。

## 6. 何時才恢復、恢復後第一步

**現在沒有下一個執行題，也無自動續研、排定測試或外援。** 暫停時只可閱讀本頁、原證據收據、Git及本機可用性；遇原件缺失不能自行讀新資料或重新生成。

1. 等發起人明示恢復 GENESIS 研發，重新確認目標、資源、當班責任、研究branch/回退點與原件權限。這不是逐個小步要發起人批准，但整體解除暫停須有其明示。
2. K01結案後的研究停止線仍有效。僅當**真物理多步已知意圖與實測後果的合格新來源**（先獨立證來源權利、時序、真劑量/命令/觀測相異性，切分及合法因果輸入、強對照，能真正檢驗多步預測），或**既有同一W內真正新具身機制＋合法、可獨立分離的觀測**（物性與授權有據、原單權威/舊codec/pins不改、不是另置toy/fixed table）存在實質新需求時，才有新增正式研究候補。僅有更多同構FK、A0換數字、V02多例、未合格archive或原失敗工具不構成復工依據。P3/S01/G01/GP、K02同構等不重開；原A3/P1F/R18-D恢復另受原規限，不因用戶一般恢復就自動授權原停止實驗。
3. 主控＋科學反方＋技術裁決先唯讀論證新增缺口與不可辨反例，必要時合格獨立公開反方但不交私史。若不可證或需要大改原AL就NO-GO，不寫碼。准紙面新題後才依單一研究分支，事前確定真來源/完整分母、強同資訊/等費對照、因果時序、資源、硬門及停損；凍前雙審、僅獲授異根人工、不開保留的正式盲資料，再雙末審與主控明確授唯一主評；全工程門過才准唯一同版重播；獨立覆核完整raw與主控採納。任何失敗保全、不補/調/重複。
4. 下一位的第一件可交付物是**接班確認及候選依賴的唯讀可行性**，不是工作程序或跑測試；若暫無合格新依賴，維持PAUSED。保持M1/M2硬標準與原架構；必要時向發起人回報確切阻塞及可選路線，不製造進度。

本交接由原研究實作者彙整，主控核後保存到原研究分支。所有過往正負結果、權利、模型父與停止原件仍按各原收據；這個摘要不是其替代，也不授改原結果、main、任何正式規格。
