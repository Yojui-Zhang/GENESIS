# I1 公開真物理來源前置｜Two-Tank Water System v2.0

2026-12-24；**SOURCE_QUALIFIED_OBSERVATIONAL_ONLY / NO_GO_HISTORY_NECESSITY_ON_DEV。** 這不是模型預登記、學習實驗或新增世界。僅確認同一實驗室真液位閉環紀錄的來源、使用權、封存split和兩個開發run的時間／欄位／量化與資料差異。未啟動trainer、未讀任何train/test成員資料、未更動A3/P1/正式G4/GSC及所有原HOLD。

## 來源、授權及版

資料：Pedro-Pablo Gómez-González、Álvaro Michelena、Agustín García Fischer、Noel Freire-Mahía、Esteban Jove、José Luis Calvo-Rolle（Universidade da Coruña, CTC/CITIC），*Two-Tank Water System Dataset for RLS-Based Identification and Adaptive PID Control Under Diverse Operating Conditions*, Version 2.0，Zenodo，2026-10-21，DOI [10.5281/zenodo.23529910](https://doi.org/10.5281/zenodo.23529910)。[公開官方資料頁](https://zenodo.org/records/23529910)標示 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)；本階段只下載原版不改內容，使用及引用標註作者、版與DOI。作者文章 *Multi-scenario datasets for system identification and adaptive control of a nonlinear two tank system*, Scientific Data 13, 1465 (2026)，DOI [10.1038/s41597-026-07686-2](https://doi.org/10.1038/s41597-026-07686-2)。PMC頁面實際經瀏覽回CAPTCHA，未繞登入或挑戰、未聲稱獨立閱讀其全文；以下時序以正式資料說明、[作者公開MIT程式庫README](https://github.com/pedropgg/TwoTank-Dataset-Code)及下載的原README/CHANGELOG為據。沒有複製或執行作者驗證程式、沒有載入其預訓模型／RLS權重或檢視測試樣本。

官方v2 archive `Dataset_v2.zip` 真下載35,517,324B；MD5 `3a70e0b3b9d14b4c0520110963c3d33e` 與官方一致；SHA-256 `e31b41da2376d885774891606d346b26926d93db8483d9d7ac6bfcc23e24128e` 前後相同。ZIP中央目錄27個檔（25 CSV、README.txt、CHANGELOG.md），原宣告全部展開110,956,789B，但沒有全解；中央目錄安全核對無絕對路徑、..、重複名、反斜線／冒號、加密、symlink或不許壓縮方法，各成員≤16MiB。中央目錄CRC欄是作者archive的meta，不曾對held-out擷取CRC或測試全zip，保留該資料行的隔離。

## 先定run split，再解兩開發成員

只用ZIP中央目錄路徑／長度與CRC欄、原版唯一摘要、官方公開牌類資訊，在**任一成員資料列之前**單獨提交 `a004130b88ac7bff52bf179b028a1e675a08096e` 的[完整split](I1_TWOTANK_SOURCE_SPLIT.json) SHA-256 `10c7e892d780073b57de167de975ae7d38139481ee4b127875e0b00e0816aab7`。完整run是分割單位，各run內相鄰窗口不跨split。15 train／2 dev／8 test：

- Baseline與PassiveOutflow兩類各單獨把50pct整run給dev，20/80/100pct各三個整run保留test；其餘基準六個與被動七個為train。相同filename suffix表示電動閥開度，不等於兩類耗流／擾動一樣。
- 兩種真擾動方向各一run train（HighOutflow_100pct、LowOutflow_50pct）、各一run test（HighOutflow_10pct、LowOutflow_40pct）。原作者已公開後者作OC-SVM論文展示，**永遠整檔保留test，不以public blind/unseen paper case稱呼**。這四個擾動run及其餘所有train/test CSV均未解壓、未打開或掃描，不從作者展示數值做個別目標答案。
- 只解出兩個先登dev CSV及README/CHANGELOG。其完整摘要：Baseline_50pct.csv 4,492,142B SHA `66c385cb8dc18bec538420aee8606e31afe987b3e2bbaa8fd20a786bd8b423f9`、PassiveOutflow_50pct.csv 4,353,867B SHA `0d404d689c93e327f9e1fd5346176e68ce29ee1445ae646afad585f4d8f74e15`；README 6,596B SHA `f59b0ca5de09d2bba852058a40befaff3403170775853bde710bc4f475bca452`、CHANGELOG 3,392B SHA `b0b19309b5b5e1280bf5697fdb79e0cefba49e797b6486f03116730bec40e7c7`。逐欄讀取只投影合法Level、Control、Time_s與當前dropout mask。其他欄只核header名稱，不讀解它們的參數數值作任何訓練、診斷、特徵或選擇。
- 原公開zip及兩個dev、元資料、診斷均封存於專屬研究checkout的Git忽略本機源區；完整原zip含未讀train/test的壓縮位元，對全原件hash不開成員。期末核實只存在上述兩CSV展開檔，兩test組連同train都沒有展開或讀取。後續開test只能在獨立凍結正式協議／保管界定准入；目前split不動。

## 兩個開發run真資料資格

作者註明每次周期讀上水槽實量，先作估計／PID，之後實送本周期泵命令；紀錄包含已實送命令的百分比，而非實測泵流量或RS/PID的物理輸出真值。y由0–25cm全尺度百分比記錄，8bit，1 quantum約0.980392mm；u由0–100%命令代表0–10V（0–50Hz VFD），不是已計量液流或作用力。兩run各30,600列，附加Time_s真連續0..30,599且每列差1秒，所有合法數量有限、y/u在0..100%。Baseline wall-clock原本只有分鐘解析度，Time_s是作者v2添加的樣本序號，1Hz時鐘依作者說明與序號驗，不以原timestamp秒數當另一獨立時間證據／模型特徵。

| 開發資格指標（全run） | Baseline_50pct | PassiveOutflow_50pct |
|---|---:|---:|
| 列數／dropout標記數 | 30,600／0 | 30,600／1,662 |
| 因果重算dropout標記一致數 | 30,600/30,600 | 30,600/30,600 |
| Level最大（%） | 90.98039216 | 50.58823529 |
| u=100% 命令列數 | 2 | 17,542 |
| u=0% 命令列數 | 0 | 99 |
| ADC格對應max數值偏差 (%刻度) | 4.90e−9 | 4.90e−9 |
| k=2..n−3（固定三拍初史及兩拍標籤窗口） | 30,596 | 30,596 |
| 上述槽的合法現y(k) | 30,596 | 28,934 |
| 上述槽合法三拍y(k−2..k) | 30,596 | 25,963 |
| 上述槽合法未來目標y(k+2) | 30,596 | 28,934 |
| 三拍皆合法且目標合法 | 30,596 | 24,638 |

實際Passive具明顯不同閉環工況與17,542飽和（57.3%）、1,662缺測（5.43%）；作者將零讀值在首次達5%後視作超音波擾動缺測。該mask可用當次與自己過去閾值直接重建，全兩run一致；不是獨立測得的真水位量、不是已知下一次擾動flag。零讀值在確定首次達5%之前不屬該作者缺測規則。正式若將mask當目前可用允讀訊息，需鎖此因果生成、禁止使用未來mask，未知label分帳，不能以量值0誤評或拿真未觀測水位當已知。不做完整資料填補、不從控制器參數或時間表推導隱藏答案。

### 事前固定短歷程匹配的負面發現，無新記憶必要性證據

單次開發診斷規則：合法現在與過去兩拍三個真y映至0..255量化格，三筆實際u取每列原精度**完全相同**（不事後挑容差），三合法mask相同；另k−10之前值合法且差≥3 ADC格，作是否有較早經驗可區分之候選。對兩個dev跨run的共同短史key按固定排序，只選每key最早且兩run各13格時間窗不相交的合格pair，**選完才評合法 y(k+2)**，不用u(k+1)/y(k+1)選點或決策，不查任何train/test。固定較早差門3格約2.94mm並未從未來標籤調整。

結果：兩dev之共同短史key數**0**，選出匹配pair 0，真未來可評對比亦0。可以說兩個公開真閉環工況資料分布相異、共同短史配對不足；**不能**將0對宣告成「更多歷程必要」或「預測能識別新物理」，也不能宣告所有同資訊歷程等同／記憶必無效。未降低u欄匹配要求、放寬時間窗、改挑另dev或事後選目標證明假設。較長歷程可能影響預測，這組資料前置沒有證成。

另用兩dev的實際前三拍u完全固定且全三個y合法的先前真變化 |y(k)−y(k−1)| 作保守**實際變化proxy**，非真物理噪聲標定：Baseline 3,039個合格槽，p50/p95/max均0mm；Passive 13,308個槽，p50 0.9804mm、p95 2.9412mm、max121.5686mm。無獨立精密校準者不可把觀測變化分成真液位變動與感測噪聲；極端真資料保留，不用事後誤差剔除。這是固定物理格與實際條件的資料診斷、沒有模型分數或目標調參。

## 若另行預登，僅允狹義真資料兩拍forecast/適應候補

作者指出v2已修正v1的Ki/Kd記錄和電動閥欄位問題，原控制物理作用未因修正改寫；作者實作RLS是 y(k)=−a1·y(k−1)−a2·y(k−2)+b1·u(k−2)，不是文章中單拍，亦**不是**證明真plant唯一固定2拍純delay。全部run共用同一階梯setpoint設計，且為已存在控制器的閉環資料，輸入不必充分激勵；外生手動閥擾動近似非精確。不能由閉環預測誤差辨識唯一真機制、聲稱反事實或把下一泵命令視為提前已知。作者公開資料本來已知，test持出非公共盲測。

候補僅限：「固定有限容量者在當下有合法y(k)、實際已發u(k)與合法較早史及當下dropout時，先封閉環**觀測** y(k+2)之預測、其後才揭標籤；在線適應是否有可測、同費的描述性增益。」即使可測，也未必要求更多歷史，且不支持跨新物理機制／真主動控制。禁止模型讀入run/file/category/valve開度、日期、Time_s絕對序號／階梯phase、Setpoint/Error、作者a1/a2/b1與PID gains、未來閥動／擾動flag、下一控制u(k+1)、下一液位y(k+1)或全檔正規化。時間與run identity僅可信隔離評分與固定延遲因果屏障。允模型只知道相對lag及正常採樣1秒，訓練統計在允許的train取得；dev已讀只作這份資料資格。若候補准入，另凍結有限更新記憶、實際byte/運算、擬合和持出流程與精確因果遮罩。最強基準至少上一合法值、合法差分、因果ARX/兩拍輸入延遲與因果RLS、固定vs可在線更新及同資訊較早歷程的簡統計參考；同資訊解析不劣時只收有限觀測預測。每個真run分列（15 training、2 dev、8 held-out）而非把不同隨機種子或行數當獨立真run，報未知label/預測覆蓋和全分母、真穩態/突擾/反向工況分別；第一次突變沒有先知，不能用作者擾動標籤餵actor。真正完整模型、評分、test custody、適應與保留門均未凍定，**不可據本source note直接執行訓練或打開test**。

資源與保管：curl唯一正式取得來源，單CPU、下載程序90s deadline、實際文件mtime差約85.923s；中央目錄與逐檔hash、選擇/提交、兩dev解出與診斷均為獨立短程序（dev診斷內計時.5133s），未啟GPU或重複下載。卷本及兩dev/README/診斷含空下載stderr合44,376,336B，<128MiB。程序資源上限120s、dev診斷獨立≤12s；工具往返及split commit/等待等從下載開始到診斷寫檔的自然mtime差約199.131s，明列不冒稱整個互動壁時間≤120s。原診斷JSON SHA-256 `050fa71da224f86b4a089bb41d47f205c0a5d48588215ab0cfb3103c8378ed89`、3,015B；本機逐檔源保管清冊1,505B SHA `40a82bc609c74ee1f0d024f656456fb1a2ac13266304cf94ed43f87e2d6106f8`，不推raw archive/CSV。先向主控交付此真公開來源資格／陰性可辨識結果；候補若無足夠新增研究價值則止於描述性限制，不更換資料救分。
