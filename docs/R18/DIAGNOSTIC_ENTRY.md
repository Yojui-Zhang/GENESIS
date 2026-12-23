# R18-G2-D 預登記｜量原粗面，不重跑生成

**唯一問題：** R12 已知負例「南向、seed 29、1.26 格銷」在封存的 A、C **粗場各自抽成表面**時，相對體積差是否已超過原 5%？[紙面裁決](CONTROL_REVIEW.md)已證粗外形不同，未證粗體積超線。[原第 0 階段入口](https://github.com/Yojui-Zhang/GENESIS/blob/194ce553a4e216ea63ef5a8e486c2c659f9c962a/docs/R18/G2_ENTRY.md)已交回；本頁另登記一次、兩臂、條件式的新診斷，不是修復或新生成。本回只寫文件，**未執行、無新量測**。

## 1. 先守門，再讀兩臂

- **只認這一件。** 先以[封存 R12 原列](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/docs/results_reuse/r12_selective.json#L3861-L4045)及[回條識別表](CONTROL_REVIEW.md)核對 report seal、末 coarse.f32、末細 mesh、兩臂同量規、原輸入／軸／格距。原件唯讀；A 後 C，各一度抽面。B=C 只核對既有身分，不能第三次抽面或增加分母。既有 R6 和合格件只保留原收據；不重跑、不換件、不更改鎖區、身份或安全線。
- **凍結可執行檔。** 原安裝版 `build/runtime/bin/genesis-inspect` SHA-256 `dea74f0c5ca889c3b18f9aedd6acc62b6d8aaa2732570c388fa137a12768294a`，[P6 工具清單](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/docs/results_layers/p6.json#L125-L128)可核。不准換用 `build/native/runtime/genesis-inspect`（`da5bc1637d410cf6d65cea4bad2f4ca233fb41d1b0d6eda2cbdafb8e32f1a3c1`）。後者即使與原 R12 抽面者的 surface.cpp.o 相同也不是前者。靜態核對過來源物件 `871bba02a13858c065af697a3f44fd738524558838e4eedb4810287127b258cc`、同 VTK 7.1；批次仍須驗工具、物件與實際載入庫的身分及相容性。用同版 `build/runtime/bin/genesis-check`（`c543a58dead2cb3ae907a40a50029fb2b6a95b8e7683ab15383ac388759d8c9f`）；其建置與 R12 同源 libgenesis-contact.a（`1aad6d897dab996141d564598f0d087bb03ed06463732a980ed5f6195ac5978d`）。不能證明即停止，不重新建置或安裝。
- **唯一抽面入口。** `build/runtime/bin/genesis-inspect field <封存 coarse.f32> <全新該臂目錄> 24`。核每份恰 55,296 bytes、24³ 個原生 float32、字節序與原機相符。[歷史保存／抽面](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/sections.cpp#L23-L37)和[既有 field 入口](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/inspect.cpp#L36-L52)都拒絕非 finite，絕對值小於 1e−5 時依原符號取 ±1e−5（零取正）。[FlyingEdges 零面](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/surface.cpp#L41-L88)原點 [−1,−1,−1]、格距 2/23、沿用原序並交換 x/z。不可用 Marching Cubes、直接計負體素、重排序或用 `samples_per_axis=70`；70 是封存**細**面取樣，並非這兩份粗場的尺寸。
- **無重試。** 下輪只在獨立研究 worktree。N 先凍結小型離線讀尺／資源守門器的程式、摘要、記錄格式和下述證明，Q/I 獨立核對通過才有一次額度。只許準備讀尺／守門；不能修改輸入、原幾何程式、量規、系統或原研究分支，不能試跑兩臂打樣。有任一門檻不成立即 UNKNOWN，保留失敗收據回主控，既有支援不足不繞過。

## 2. 量尺與反例（事前凍結）

1. **細面正控先行。** 只讀同件已封存、[17 位有效數字輸出](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/sections.cpp#L137-L142)的 A/C 細 OBJ，不再提取、平滑或重網格化。原量度為 [trimesh.load_mesh(process=False) 與 mesh.volume](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/scripts/study_support.py#L41-L55)，[比較式](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/scripts/study_support.py#L64-L71)以該層 A 為分母。原測量依賴版本未封，不能宣稱環境相同。可用原讀法或先書面證明等價的閉合有向體積讀尺；用同一讀尺做粗／細與自身對自身（差 0），不能用 bounding box、絕對面積或把每面體積先取絕對值。細面正控的向外區間須同時涵蓋凍結 A=.15170121244324158、C=.14063679840983467、二者比值及原絕對差 .07293556758847008；同一層的單位／座標／面序須一致。不成立即 UNKNOWN，不在看見粗結果後加容差或更換讀尺。
2. **粗面品質是必要條件。** inspect [寫出 12 位有效數字及預覽](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/layer_io.hpp#L103-L118)，[預設四張圖](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/runtime.hpp#L20-L23)；不是細面 17 位或原粗面字節的副本。各臂回算三軸 span（格）對[原封粗面三軸值](CONTROL_REVIEW.md)，每軸只容許 `2δ/(2/23) + 1e−13` 格（兩端座標寫出誤差及原雙精度跨度運算向外裕度）。只作身分正控，span 不作主判。核面索引、座標有限、三角形非退化、每條邊恰兩個相反方向、單分量 Euler 0、正有限有向體積，不得悄悄翻面、補洞或去除自交。以[同源靜態審核](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/check.cpp#L16-L47)及[原粗檢標準](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/sections.cpp#L38-L65)，核兩臂各自封存的參數（靜態、clearance 0、深 12、probes 4096、contact samples 128；max_tests：A 79,556,439、C 79,133,410，不增額）。結果均須 static PASS、自交 0、unverified 0；缺欄、預算不足、精度造成失配便停止。
3. **數值界。** 在拓撲及方向無誤下，用有向三角形求和 `S = Σ a·(b×c)/6`；這是閉合表面的體積恆等式，不能套用到開面或先取絕對值。用十進位精確有理運算或有證明的向外區間。每個原始座標 |x|≤1，12 位有效數字四捨五入保守取 δ=5×10⁻¹²；對 F 個三角形，座標寫出誤差界 `E=3Fδ(1+δ)²`。每個三重乘積的三個因子依序替換，各項誤差至多 δ(1+δ)²；取行列式六項並除六，再累加 F 面。量尺計算誤差亦須向外計入，不能把 decimal 讀成未計誤差的浮點。細面可用同一已宣告的跨輸出精度界做正控；若用二進位原讀法須另證其計算界，不可用它冒充純座標誤差。超出座標域、定向未證、正控不含歷史值或任何分母下界不為正即 UNKNOWN。
4. **唯一主判。** 同層各以原 A 為基準：粗 `D₀=abs(V_C0/V_A0−1)`，細 `D₁=abs(V_C1/V_A1−1)=7.294%（約）`。粗、細各自的 A 分母數值不相同，不能共用細 A 或將兩層當同一個量體。對各自有界正體積 A∈[Lₐ,Uₐ]、C∈[L𝚌,U𝚌]，粗比值區間向外取 [L𝚌/Uₐ,U𝚌/Lₐ]。**全在**閉區間 [.95,1.05] 內（等號合格）才裁「可見粗截點未超」；全在 .95 下方或 1.05 上方才裁「粗截點已超」；任何跨邊界或證據不全一律 UNKNOWN。保留上下界及精確量，不以顯示百分比取整裁決。
5. **推論上限。** 粗未超、細已超只表明這兩個可見截點判定不同；粗已超只表示當時已可見。不能說第一次越線發生在哪裡，不能排除中間跨線又回落，不能說「因為細分」或歸到單一支撐柱。[adaptive 細面](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/section_detail.hpp#L8-L46)另用場、查詢及預測，並非從粗網格幾何單調細分。即使能定位，也不改 R12 quality=false，不計入修復／交付成功或實物安全證據。

## 3. 新的整批硬上限、收據和停止條件

| 項目 | 必須先成立的約束 |
|---|---|
| 份量／時間 | 一個固定件，A/C 各只提取一次，無嘗試費豁免、無重試。全部指令共 **30 秒**，以一個 monotonic 牆鐘期限涵蓋守門預檢、封印與依賴核對、讀尺正控、兩臂抽面、靜態審核、量體、寫收據及清理。限時機制必須能終止整個作業並預留回報／清理；不能只累加成功子命令時間 |
| 處理器／記憶體 | **一個 CPU、整棵程序樹 ≤512 MiB**；綁單核、固定一條執行緒，無並行子程序。主機舊 cgroup v1 的 memory 控制不可由一般研究程序可靠寫入，不能把僅回報成功的 MemoryLimit 當硬上限。替代守門須先證明僅一個監督器（AS≤64 MiB）＋同時最多一個序列非特權子程序（AS≤384 MiB），子程序不能派生程序或執行緒、不能提高限制；其餘任何工作程序／緩衝也必須列入總額。監督器外另開 shell、tee 或未限額清理都不成立 |
| 完整新產物 | **≤8 MiB**，包括兩臂 OBJ、每臂強制四張預覽、stage/失敗暫存、輸出、錯誤、報告及收據；不把輸出移到其他目錄或管線逃避計數。需真實容量配額，或證明所有可能建立檔案有固定檔數與逐檔上限，連同配置開銷與有界帳本合計 ≤8 MiB，限制要涵蓋整套可寫位置；如採逐檔方式亦須防止建立額外檔案／隱藏暫存。只輪詢 du/RSS、time -v 或單獨用單檔 ulimit 均不足。不能證明包括預覽在內的上限即不開跑 |
| 證據與停止 | 前置身份、腳本摘要、安全硬限制與正控在看新結果前凍結。按臂列提取是否啟動、檔案與 SHA、F、量尺／正控／比值界、靜態結果及消耗。分開全部嘗試、未經選件的新生成（本包為零）和交付（本包無交付／回退）；中間步驟不加獨立樣本。失配、缺資料、上限不可執行、任一超限或瑕疵均交 UNKNOWN 與最早缺項／已用額，不能加額、更換二進位、重編、改尺或再試 |

本包**不借 R12／R16／A3 額度**，不啟動生成、下載／訓練／GPU／外部付費、擴樣、外部量測、個體感測、世界寫入或產品升級。即便這一件的兩臂皆可評，也不是 R6 全組或原合格件的新回歸通過紀錄。唯有主控可依回條另裁下一步。
