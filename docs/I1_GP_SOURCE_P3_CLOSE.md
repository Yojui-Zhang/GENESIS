# GP P3｜INCOMPLETE_ARTIFICIAL_CONTRACT / HOLD（0真資料）

**依主控與預登停損：P3人工工程門未完成，不准真training-only source資格，非科學結果。** 原 [P3紙預登](I1_GP_SOURCE_P3_PREREG.md) `84f8b07`、澄清 `726f241`／`d6967da`。獨立雙紙審只批准原生21固定人工例與3+1純memory子控；唯一固定矩陣在N04退出1，保持失敗，不再修理由、不補跑、不改名另做同P3工具。原 [P1/P2](I1_GP_SOURCE_P1P2_RECEIPT.md) `ACCEPT_METADATA_ONLY`仍有效，只證官方opaque transport及metadata：P1/P2未開任何NPY，本次人工另**0整檔進入真 GP、0 training/validation/test NPY header/payload、0真資料行、0模型/訓練**。此前未做且此後不自行啟；原 S01/SRC-G01/HOLD等皆不動。雙獨立終審待主控接收。

## 1. 實環境與精確凍版

僅在人工施工前預驗實際 Python3.12.2、NumPy2.1.3 import以及3×3人工identity SVD：單CPU affinity `[1]`、AS256MiB；OPENBLAS、OMP、MKL、BLIS、VECLIB、NUMEXPR 各env=1；`.09s`、time maxRSS30,420KiB exit0。`threadpoolctl` 未安裝，runtime reporter提示，不另裝；以上不是實測第三方BLAS threadpool數或硬體峰值，不接任一source。NumPy origin init SHA `39c42db027548f958e096e8babe3fa0e3e773d24aa39eb6363fc0e3abbec34b1`。非因Python/NumPy或GPU依賴失敗。

凍 `c549a8eedb208238439e3edfed38e3b4838ae6f4`，`scripts/gp_training_source.py` SHA `e7ddc4a4383d02d2e11cf28d506fe59d5d08817ac4b34c50603911503f9bfb61`、`tests/test_gp_training_source.py` SHA `8866eca0cd631dbb2c8436695df790e3e1846566a3e44efe77444c89030c4824`，import原GP `gp_source_admission.py` SHA `88fd71f7f32e79651c4861ddc25c9527c5bb5949f27c09f6cb17efb735e2b405` 原樣；原官源manifest、P2 raw pins與receipt亦原樣。新reader僅研究候補（同舊metadata門、官方training專用格式；在此階段**禁止真執行**），將AST三鍵型別驗及格式拒原因、source選擇/完整CRC、人工作用數值診斷隔離。沒有任何該程式或其輸出用於真物理模型或實源資格。

## 2. 唯一人工固定矩陣的實結果與未完成分母

建例先驗21個明示 IDs、全部真正人工source/manifest bytes與故障層的簡易獨立核證**21/21全部成立**，fixture原件205,308B，raw construction收據 SHA `273a392eb2cec97c45627d10c53c766e29bbb339bb6bb3043f0bcd08dc105bdf`。建例外monitor真read attempts=0，無先試跑checker。fixture的N13事前已建立EOCD指定root中央CRC差並凍人工metadata，**但正式人工矩陣未執行N13**，不能把fixture construction證明當真CRC read測過。

| 固定子例 | 真人工判分 |
|---|---|
| P01、P02 | 合法人工 little-endian / big-endian f64 C-order 解碼各1葉，2/2 ACCEPT（不是真GP dtype/shape）。 |
| P03 | 人工小型兩段×32×3五葉完整讀，source scope、finite、identity、rank、torque差及固定運動學控制符合，1/1 ACCEPT。附M1同一plan不同response（完整identity=2、plan=1）、M2已知10ms及zero-motion與INF狀態、M3不一致ratio門不過而finite 三純memory子控3/3。未對真GP做此運動學診斷。 |
| N01–N03 | 人工magic、version、header cap皆依原預登拒因拒絕，3/3符合。 |
| N04 | 人工header descriptor含未執行的 AST `Call`（非literal），預登預期 `header_literal`，實體安全拒因 `header_dtype`；有1次已允人工member open、metadata preflight通過，**未達依原預登reason gate**，即停止。 |
| N05–N18 | **14 case未執行**（包括重複header鍵、其他dtype、order/shape、長度、實CRC、非finite、duplicate episode、讀權、rank支持等）。附N14 finite-derived overflow pure memory負控亦未跑。既不得重跑補分，不把已造fixture誤計測試證據。 |
| 全原分母 | **實7/21 case，6符合／1錯拒因層／14未執**；真執行3 ACCEPT、4 DENY，其中一拒因不符原預登。11個真**人工**NPY member opens（P01/P02各1、P03五、N01–N04各1），全屬人工fixture；真GP 0。 |

唯一停止點安全性與規範須區隔：N04已證 AST Call 不被作為dtype literal採認；實拒因邏輯為直接判 `descr` 的AST `Constant`/str/<f8/>f8型別，故`Call`不符合`header_dtype`。此前 `Dict`及keys結構已過，沒有執行這個Call或用作資料。這一拒保證此次未把非法descriptor當合法，但是**與事前人工 `header_literal` 故障層不合**，不能事後改reason或把拒因抽象成「任何拒皆算」補完整控制。這是工程問題，不是GP資料壞、研究候選敗、數值預測或真因果結果。即使前段7例部分安全行為有效，剩下真stream/CRC/finite/derived overflow/shape等工程門未收件。P3 source資格仍完全未知，梯形耦合門亦未施於GP，不能宣布資料適合或不適合多步意圖→後果預測。

## 3. 原件、資源、嚴格停止線

- 唯一artificial matrix `.15s`、maxRSS `34,416KiB`、exit1，30s／256MiBAS limit內；單CPU、每檔1MiB。不是訓練或超時，不借未用額度。此前runtime precheck `.09s` exit0單 separately；合兩個程式觀察.24s，不宣稱全自然壁時/機器峰。人工fixture205,308B，最大個別原件47,894B，總小證據73件288,913B（含runtime前置3件、全21已造fixture、7已執、部分觀察，未計最終清冊），≤8MiB。
- 原 `/tmp` 環境與人工中止目錄保留，gitignored 私副本 `runs/private-world-receipts/gp-p3-artificial-bp2HZqVd-incomplete` 逐個SHA確認，0700 dirs/0600 files，總清冊 SHA `31c12fe92b75f5681d4df6b8807c1b332c700f31d06571704313a7481cbb8830`；人工P03三memory原件 `3f49b37f61fe01641b646c8a375b05b54f6d7d1eb5c2c79ed51e6aaa4384969f`，N04原拒收據 `afbf21cbfbee0497b8b38f950b9aed7ec13250a8b0512d759642a335e25e70ec`。stdout/stderr/time及未執項建例全部存，stderr SHA `d63284758460a403269237e65115494cb7aec454f5e278e1afe04b413a194645`、唯一人工time `e00dbe3655961770787f09f1b438775dfb9b7cf508cca2a4c1c2ad14da86f7a0`；環境 time `4e6021589d411bb1c2b58e6b72189292618f2a36d528cfefb60448c79f05d1dd`、env stdout `0e004796dea0da742980c972e513cef2638b46406776aba01d82397c7ee58331`。無raw真data推Git或生成原model父。P1/P2完好的originals另按原收據，未被本階段打開。
- 主控裁定立即停損，**不再修改reason/fixture/reader、補測剩14、再試P3、或另造同題工具繞過**。本結案記未驗完，不把安全提前拒或記錄類型上的不一致當已通過。未來方向需獨立主控及兩審另裁；不能用原S01/SRC-G01或GP P3作未收件工具進真資料，更不能讀validation/test。正式世界、個體、M1/M2/First Mind/First Genesis原樣。
