# 研究來源與取捨

依倉庫中可追溯的研究紀錄整理。連結指向含原始出處、版本或試驗的決策文件。僅有提案或未留下紀錄的搜尋不算查證。下表是用途限制與再查條件，不授權新試驗、訓練或散布。

| 來源與原判斷 | 採用範圍與理由 | 何時值得再查 |
|---|---|---|
| [SQLite 檔案鎖 §2.2](https://www.sqlite.org/howtocorrupt.html) · [交易](https://www.sqlite.org/lang_transaction.html) · [Dot 857cfda](https://github.com/Yojui-Zhang/GENESIS/blob/857cfdad89a0faa0a67cbf05e31c64ad39ad94db/docs/I1_V1_ADMISSION_RETURN.md) | 不由 SQLite 之外另開、讀取及關閉活庫檔案。採單一連線的邏輯快照。這不證明既有試件曾損壞 | 實庫准入前查 VFS、讀取時點、原始欄位型別與失敗清理。其餘來源與限制見 Dot 原件 |
| [P1 交易設計反方](I1_AUTHORITY.md#p1-版本分派與反方) · Gemini Neon Medium | 採用鎖內重驗、共用列函式與建庫身分風險。持有舊檔描述符不證明後續按路徑開啟的檔案相同 | 取得建庫與故障設計後再審，不以模型意見代替實測 |
| [Dot 封版索引](https://github.com/Yojui-Zhang/GENESIS/blob/f8068ac6bf024050fa9d3cc67c905bcc08aaec0e/research/i1_review_index/README.md) SRC-N01、SRC-A02 | 六個來源依 Dot 元資料審查均未准入，未下載。優先保留 PACE、Bath 線索 | PACE 有事件清單、原始時鐘和失敗分母，或 Bath 釐清 5／6 路徑及張力與形態可用時序後，另審元資料。其餘四案見索引，不重試受限介面 |
| [Dot 03A 原件及來源連結](../research/i1_evidence_03/README.md) · RH20T | 只收元資料線索。使用範圍、敏感內容、逐次重置、實際可見時間及失敗清單未核齊 | 有授權且去敏的具體版本、獨立運行和履行收據才重查 |
| [Dot 03A](../research/i1_evidence_03/README.md) · Paderborn 軸承 | 官方目錄取得失敗，欄位及許可未知 | 新的可驗版本、全試次載荷與獨立結果清單 |
| [Dot 03D](../research/i1_evidence_03/README.md) · RICO 熱控 | 只收假說。論文許可不能代替資料許可，視窗數不能代替獨立根。目錄失敗，聯絡提議已撤回 | 新授權清單、重置與失敗分母、時間界、獨立量測及校準。無新證據不重試 |
| [SRC-A03](https://github.com/Yojui-Zhang/GENESIS/blob/e168f79/research/i1_source_acquisition/README.md) RoboLoc-G、RWTH | 八份計畫不能證明逐條執行，整段光學對齊會用到未來資料。振動台協議不等同每次實際輸入 | 新版取得逐條履行、失敗分母、感測可用時間或可追溯的獨立實測，舊下載許可不沿用 |
| [SRC-A04 及結案](https://github.com/Yojui-Zhang/GENESIS/blob/423f614/research/i1_openmct_acquisition/README.md) OpenMCT、EMPS | 前者版本、時序與漏列不明，後者授權和激勵項未核全，馬達編碼器不能代替負載端結果 | 只在有新增版本、授權或時序證據時針對缺口重查，未補齊不建模 |
| [Qwen3 Embedding](REUSE.md)、[Qwen4、llama.cpp](../TRAINING.md) | 前者限檢索候選，語意近似不足以決定相反操作。後者查離線教師流程，不綁正式運行 | 有未見指令、反向編輯與同成本基線 |
| [DINOv2 / Transformers、Diffusers](REUSE.md) | R1a 局部重用前饋結構，不能推論整網收益。Diffusers 僅供條件及材質元件比較 | 跨域增益、負遷移或部署成本可實測 |
| [TRELLIS.2、Household](R1B.md)、[Hunyuan3D、Objaverse](GEOMETRY_TEACHERS.md) | 稀疏結構與條件傳遞有固定來源。教師輸出有污染未知，客製授權或逐件來源不明不得直接混訓 | 有可核准的版本、授權和乾淨切分 |
| [3DShape2VecSet、SparseFlex、Filigree3D、AnySurf、O-Voxel、VGGT](G2_DECISIONS.md)、[FaithC](ARCHITECTURE_LOCK.md) | 吸收稀疏、有向及局部求解思路。薄壁、斷件與開放面仍需獨立驗證，不整體替換 | 同量尺重現失效且新表示能隔離成因 |
| [GSO](P0_DEPTH.md)、[GarmentCodeData](GARMENT_DATA.md)、[穿模](CONTACT.md) | 分用途驗深度、薄片、接觸。剛體水密不證明衣物合法 | 新拓撲、動姿或授權範圍改變 |
| [glTF FlightHelmet、MikkTSpace](R2.md)、[LaFiTe](G2_DECISIONS.md) | 借材質與切線對照。R2a 否決貼圖格作唯一身份，分層材質仍須重打光驗證 | 跨姿勢身份或材質失配 |
| [MuJoCo](REUSE.md)、[CoACD、UniRig](G2_DECISIONS.md)、[TetGen](WF3B_6B_PROTOCOL.md) | 求解、代理、綁骨和體網格各有適用域。不可取代精確接觸與提交閘門 | 有同場景代理誤差、尺度與授權證據 |
| [Processes 1702、Materials 2740、Silverbox、Cascaded Tanks](A3_SOURCE_REVIEW.md) | 保留比較，缺目標跨環境配對或失效證據。R6 接觸也不能補足 | 取得獨立、可追蹤的跨環境正反例 |
| [FlyWire、Effectome、Shiu LIF、FlyGym](COGNITION.md) | 借干預設計。連線不足以指定動態，資料權利有別，不納入受限圖與衍生權重 | 有獨立行為測量與明確權利 |
| [Neural Episodic Control、DNC、DreamerV3](COGNITION.md)、[V-JEPA 2](REUSE.md)、[Alchemy 等反例](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R15/DECISION.md) | 作記憶、預測和因果介入對照。不能用腳本高分或全域真值證明自主性 | 私有感知下跨機制遷移能辨識差異 |
| [誤導與評分](R4K.md)、[雙任務優先序](R4W.md)、[校準](R4Z_RESULTS.md) | 借錯誤修正與競爭任務設計，不把人類現象當代理達標理由 | 等預算下新增可否證的副任務或分布移轉 |
| [Linux 資源](R5D_PROTOCOL.md)、[異機恢復](R5E_PROTOCOL.md)、[部署反例](R16/FINAL_REVIEW.md) | 分開看資源可見、隔離生效與重播一致。讀到容量不足以證明首動已受限 | 新隔離證據能改變原裁決 |

## 維護方式

1. 先用別名、資料集、作者或 DOI 搜尋，例如 `git grep -inE 'FlyWire|Effectome' -- docs '*.md'`。舊索引與封存原件見[歷史](../RESEARCH_HISTORY.md)。
2. 同來源同問題更新原列。新決策只記來源連結及版本、權利範圍、問題、採用或否決理由、負例、重查條件及證據 SHA。若原協議已有明細，只連回原文。
3. 沒有可改變決策的缺口就停。未核實保留未知；新證據推翻舊決策時保留舊 SHA。不另存論文副本、搜尋輸出、憑證或重複逐筆報告。

## 方案 I 的研究依據

- [腦內在活動](https://pmc.ncbi.nlm.nih.gov/articles/PMC4387513/)與[神經能耗模型](https://pmc.ncbi.nlm.nih.gov/articles/PMC3390818/)提示需計入背景成本。思考慢或分層本身不能證明節能，待 C 用整機對照。
- [預測編碼評述](https://pubmed.ncbi.nlm.nih.gov/38030100/)與[動物記憶監控](https://pubmed.ncbi.nlm.nih.gov/11274360/)支持研究預測與查證，不能據此推論意識或人類獨有。
- [LongMemEval](https://arxiv.org/abs/2410.10813)借時間、更新與棄答維度，不拿問答替代主動學習。[推理自修正](https://deepmind.google/research/publications/48252/)作反例；R 比較有無新證據及等成本非語言規劃。以上僅引研究，不引入資料、權重或程式。

## Dot 交回 · 2026-12-24

- [Two-Tank v2.0 來源與署名](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/docs/I1_L07_CLOSE.md)（CC BY 4.0）。只據公報核算，保留延遲對照；要證多步因果需獨立的命令、測量與實際後果證據。
- [來源失敗及 ODRI FingerOne 出處](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/docs/HANDOFF_PAUSE_20261224.md)見 §2.3。GP 僅封存 metadata，ODRI 名義鏈無動態真值；不移入第三方資產、不因相同問題重搜或重跑。

## 多步意圖與實測後果

- [RMPD 結構與方法審查](RMPD_REVIEW.md)保留控制器和雷射分流，待可用時間、對齊誤差及事前軌跡證據。未取 28 GB 主庫。
- [Duke 2D 分散式定位](https://zenodo.org/records/6399688)（Nedeljkovic 等，CC BY 4.0）30 組雙軸量測只列一對共同參考訊號，適合重複性，不足以留出新指令族。[集中式定位](https://zenodo.org/records/5514351)僅據說明無法確認控制意圖與後果完整分流。均只查 metadata，有獨立命令族及可用時序再查。
- [Mini Wheelbot，Hose 等，CC BY 4.0](https://zenodo.org/records/18260659)暫緩。[論文表 II](https://arxiv.org/html/2601.11394v1)機載紀錄 1 kHz，加速度 200 Hz、驅動命令 167 Hz。不能將每列視為新量測。PRBS 參考與回授控制命令須分開，命令也不能當實測扭矩。未證明未來參考在預測前可知、各通道採樣與可用界限，或可按獨立程式族與地面條件切分並包含失敗。僅查論文與 metadata，未取 data.zip。
- [APMonitor TCLab ARX Step Test](https://www.apmonitor.com/dde/index.php/Main/AutoRegressive) 教學程式可事前排定 Q1、Q2，卻將迴圈序號存作時間，兩路讀取後再 sleep。只能借鑑命令排程，不能推定附件採用相同程式、每輪精確一秒或兩路同步。未取得資料授權、獨立程序族及實際採樣界限證據，未下載附件。Silverbox [原站](https://www.nonlinearbenchmark.org/benchmarks/silverbox)的 V1 輸入紀錄亦不直接證明事前可見的命令表，暫緩。
- [Berman、Cohen，Robotic soft ball throwing v1](https://doi.org/10.17632/d75vv3tdkg.1) CC BY 4.0。β、h、R 是 DMP 終點設定，落點 r、α 由相機判定。適合討論整段動作對後果，五欄無逐步控制與時序。清單 PhysicalExperiment_Dataset.xlsx 11637 B，SHA-256 3777a4175009d6a7cd3a027bc9ee771066062742da20dc457a662bbcfc7a8a63。公開檔案 403，API 401，未讀任何工作簿。若取得合法原件按 08b8ba1 再審。
- [UCI 447，Helwig、Pignanelli、Schütze，CC BY 4.0](https://doi.org/10.24432/C5CW21)。官方 ZIP 60 秒逾時，未解感測檔。僅對 [YoverCC 副本](https://github.com/YoverCC/Project-Data-hydraulicsystemuci/blob/39834e5ac31b3a437e50753992304ac294bbaffb/profile.txt)統計重疊，與官方原件一致性未知。[結果及重現](HYDRAULIC_SPLIT.md)。固定載荷下設備工況標籤只供分組，非代理可見的多步命令。
- [Esser、Spina、Rehtanz，EV 充放電 v2.0.0](https://doi.org/10.5281/zenodo.14065331)，CC BY 4.0。[兩份原索引與可辨識性](EV_SOURCE.md)僅保留 EVTEC 作條件預測候選。無逐次事前計畫與可用時界，不取原始或事後合併 ZIP。Severson 等[循環壽命資料的作者說明](https://github.com/rdbraatz/data-driven-prediction-of-battery-cycle-life-before-capacity-degradation)區分程式和資料授權，未接受額外條款或取得資料。
- [Dot 來源覆核及反例](https://github.com/Yojui-Zhang/GENESIS/blob/287037b/docs/I1_EVIDENCE_ADMISSION.md)補充 EVTEC 和 R6 停止依據。[接觸研究的外部取捨與自研理由](https://github.com/Yojui-Zhang/GENESIS/blob/fa285ed/docs/I1_NATIVE_CONTACT_RETURN.md)留在原件，無新證據不重搜。
