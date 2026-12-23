# I1-L07｜唯一 TRAIN_ONLY 真父模型收據（持出仍禁止）

唯一校驗版 `688cc32831d10e81588fa47e76914c39401fb71e`，按 [I1-L07 事前方案及末凍實作](I1_L07.md) 只執行一次真正15個train run資料擬合；主控、科學反方、技術裁決此前只許TRAIN_ONLY。**test仍未開，dev亦未重開；本文件不是預測／適應效果收件或開test授權**。不是3個獨立自然種子，不因訓父值調整模型、特徵、clip、容量或分母。

唯一native train真PID1277560；15次真串流open／完整EOF+CRC，共459,000行（每30,600），源缺測歷史重算全相符，8,990真缺測；真h2 label 449,950、真ARX label 433,801。合法h2由k2..n−3與當時已封anchor、實到目標決定，缺目標無數值訓標；ARX要求當前及前兩actual y都合法。6-run Baseline-only父的183,576 h2與183,588 ARX是在未加入其他run前凍值；all-train父保留該累積再讀後九run，兩者均真正由同一確定性訓練順序擬合。未重新訓練、未用外擾、作者PID增益/RLS、絕對時刻、valve或test資訊。實際learnable內容是固定ridge的真觀測資料回歸，不是物理機制辨識。

| 完整固定順序（檔名去共同 Dataset/ 前綴） | 來源真缺測 | 合法 h2 | 合法 ARX |
|---|---:|---:|---:|
| Baseline/Baseline_10pct.csv | 0 | 30596 | 30598 |
| Baseline/Baseline_30pct.csv | 0 | 30596 | 30598 |
| Baseline/Baseline_40pct.csv | 0 | 30596 | 30598 |
| Baseline/Baseline_60pct.csv | 0 | 30596 | 30598 |
| Baseline/Baseline_70pct.csv | 0 | 30596 | 30598 |
| Baseline/Baseline_90pct.csv | 0 | 30596 | 30598 |
| PassiveOutflow/PassiveOutflow_0pct.csv | 276 | 30320 | 29791 |
| PassiveOutflow/PassiveOutflow_10pct.csv | 384 | 30212 | 29481 |
| PassiveOutflow/PassiveOutflow_30pct.csv | 1025 | 29571 | 27668 |
| PassiveOutflow/PassiveOutflow_40pct.csv | 1237 | 29359 | 27098 |
| PassiveOutflow/PassiveOutflow_60pct.csv | 1809 | 28787 | 25610 |
| PassiveOutflow/PassiveOutflow_70pct.csv | 1703 | 28893 | 25852 |
| PassiveOutflow/PassiveOutflow_90pct.csv | 2251 | 28345 | 24408 |
| Disturbance/Disturbance_HighOutflow_100pct.csv | 304 | 30292 | 29710 |
| Disturbance/Disturbance_LowOutflow_50pct.csv | 1 | 30595 | 30595 |
| **合計** | **8990** | **449950** | **433801** |

## 凍父與獨立核來源

15套合法projection真原bytes（5,049,000B）、逐列native ACK原bytes（459,000B），每檔SHA與順序固定；全部成熟位元、逐run counts由外層獨立歷史／三拍條件重算；兩父各保留原G/b及按固定α=.01的SPD Cholesky解。獨立向量化合法投影常態矩陣協方差最大逐元素絕對偏差2.4080509319901466e−07，均低於事前固定的依矩陣尺度誤差；最大正規方程殘差1.4551915228366852e−11。**不是訓練MAE分數，不可由解方程一致誤稱預測成功或泛化。** 兩名獨立反方與技術裁決已各自從15套真projection/ACK/兩Gram獨立重累加G/b、逐列重算合法成熟旗與來源SHA，核真凍值的正規方程殘差（不另solve新父或重擬）；均接受父來源且0 test access。主控正式test仍依精確父／receipt另門。只保留一次訓父權重，不提供真原始資料作模型輸入，future test臂每run真新PID從同320B父重啟、無跨test權重。

| 封件 | bytes | SHA-256 |
|---|---:|---|
| original public CC BY4.0 TwoTank v2 archive（開前後相同） | 35517324 | `e31b41da2376d885774891606d346b26926d93db8483d9d7ac6bfcc23e24128e` |
| frozen run-level split | — | `10c7e892d780073b57de167de975ae7d38139481ee4b127875e0b00e0816aab7` |
| native executable | — | `8c564ce870a8c2edfa3eb387c12ac4f52a265411a74259045d6612adf64248c0` |
| full projected row stream（按真開啟順序） | 5049000 | `e7bcb7cec972a536963392a9e0fc3d74cb0b0aa190c6d760af52d0a63af4d121` |
| Baseline-only 160B θ/a | 160 | `f620bbe962ddd8095ccce0f80ccfd06cab799d730ab69a4e0b55e53467968593` |
| all-train 160B θ/a | 160 | `1a8fa8a013f099286e486d1416937c499e2df729e84fc061f2f99fdf1ee9112b` |
| baseline.gram | 2512 | `ab4c8f22bf2ef53d28e5d5c3e18c878272e48c95473ffd848b2ed48e6656ff10` |
| all.gram | 2512 | `53dbc7006703b0e3b564982d6ff1a5bdee237e105098cd302d07688224989752` |
| **parents.bin**（Baseline-only then all） | **320** | `f04aff2103b773f778e87bc7fd01e7a1050fd409742e4f7e37c4fa01e2bb612a` |
| **receipt.json**（train only） | **9320** | `e982645d065a749ca526fc8138c7857d1e363f54dcd97f4773a1a58460e79e4b` |
| train.time | 1757 | `7908e149445477358df05541636373972ebce083950ec99bfb322f1e9712537c` |
| private manifest | 6323 | `b57627f05ba2d615b94e20f9321ce2d547ae8e4eaf7f75f3b4785883ff71e419` |

一次、單CPU、60s timeout、512MiB位址空間、1MiB每輸出檔上限：退出0，真壁時7.44s（user4.71s / sys2.72s），time所見最大單程序RSS50,652KiB，不是全程序樹同步實測峰。真IPC 5,049,033B送／464,279B回，合5,513,312B，完全等於事前預計。完成40檔真原件合5,581,348B（不包括manifest本身、既有source ZIP及人工工程原件），各輸出最大336,600B；此是實存大小，非測整機暫存高水或能耗。所有正式原件及監護log已在gitignored狹義私存區保留且逐原件SHA與原/tmp對等；原輸出目錄及公開原ZIP未刪。真phase source open的stderr 15個只列事前允許train，沒有dev/test。未讀壓縮heldout內容；原archive whole-file SHA核對不等解壓或查看未允許member。

## 下一道門（尚未執行）

唯一已收：TRAIN_ONLY 父模型建構工程與來源收據。**未解決新方法是否勝14臂同源強預測、未有適應收益證據、沒有控制、沒有完整I2/First Mind/First Genesis證據。** 必須待雙獨立父原件審查及主控明確准許兩個上述精確SHA，才可依原預登正式heldout唯一主與其同父唯一重播；原所有HOLD保持，不得重新訓練或對Test改門。
