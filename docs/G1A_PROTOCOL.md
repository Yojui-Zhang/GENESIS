# G1a 預登記 · 舊語意學生的盲生成：可見世界改變時，計畫是否跟著改變？

[AL-1.3 §§5.1、5.5–5.6、6](ARCHITECTURE_LOCK.md)、[域別排程 G1](REUSE.md)、[原語意需求](REQUIREMENTS.md)；基準 `0d79cf4`。 [原監督 LoRA](../TRAINING.md) 以 12 train／12 val 一個 epoch，曾在 12 筆合成舊 test 得到較低的**答案 NLL**；那不是生成完整計畫的成功率。本輪只作離線選型診斷：在本研究事前鎖定、未用來試答的新合成問題上，兩臂都須從**純提示及公開世界**產生結構化 Plan。不是新架構、語意訓練、人物或實際資產；不升級 P2、G1、M1/M2，不依賴 P0-C 正式通過即可隔離比較。禁止拿正式／舊留出、既有生成答案、個資、教師、外部 API 或網路來作題、暖身或作答。

## 一次固定的四組成對語意（16 個輸入／臂）

每組有兩個 cell；繁體中文與英文各有等義版本，四組 × 兩語 × 兩個 cell = 每臂 **16 個不同 row**，兩臂共享這16題。每語四對，兩語合計八個語言標記配對；真正不同的設計組只有四，語言、兩臂、同一世界不互相冒充獨立抽樣。由未參與產生預測的評測方編寫全新中性自然句與各自的 intended Plan，鎖定整份可見題、私有金標、配對／語言映射及程式指紋後才載入正式模型。不照抄原語料模板、不開既有 test；未知大模型預訓練語料，不能宣稱它從未見過某個概念。

| 組 | 兩個 cell 僅改什麼 | 主要可證偽的預期 |
|---|---|---|
| W：座標指代 | 同一自然提示、同一公開中性 ID 與物件列序；兩個同 kind 靜止物件的 x 位置互換（其 AABB 隨之改變）；只要求在最左或最右原物體上方增添指定物件 | 必須換對 anchor，其他要求不變。固定取首列的策略不可能兩格都對 |
| K：宣告用途 | 同提示、兩個中性新 registry 鍵、相同形狀／尺度；交換兩個公開 description 所宣告的平常用途（例如文具收納／展示標記，不含該鍵的字樣），其他欄位保持 | 必須換對新物件 kind；既有錨／相對位置不變。只測讀取宣告，非物理功能驗證 |
| T：換方向詞 | 同一公開世界、明確已存在的錨與要新增的物件；同語只換一個相反空間關係（left／right） | 關係須隨之翻轉，錨、物件及數量不變 |
| P：同語等義改寫 | 同一世界與意圖，用兩個不同而無歧義的自然說法表達同一可見指代／空間要求；中文與英文各自有真正的同語改寫 | 兩格均須正確；固定輸出同一個**錯答**或同時無效不算不變性成功 |

每題均為保留原場景的 append，增加且僅增加一件、一組。任務資訊要足以決定 expected：兩語明確且一致指定或明確約定色彩 RGB、材質、單位 scale 與 dynamic，不能把未說出的私人偏好計為必錯。不使用題內看不到的物件顏色、材質、私有記憶／行動或未送達資訊要求指代。既有 [planning.context/messages/plan_schema](../genesis_lite/planning.py) 只公開 registry 的說明、幾何摘要及既有物件 ID／kind／位置／AABB、固定軸向。選中性 ID，不用 left/right、數字索引或 `g0` 暗示答案；W 或 K 兩格的正確 A/B 目標各出現一次，至少有題的正解不是列表首個，兩語綁定相同目標與相同世界。保留原 registry 排序，不聲稱隨機改了程序內的 canonical 順序。公開題檔使用固定、跟正解無關且無法直接解碼的 row ID，交錯順序在兩臂一致；不得發出金標計畫、配對／語言答案鍵、真值摘要、緊界或評分指令給模型。

## 兩個固定的原推理臂、先封預測後評分

A＝既有本機 Qwen/Qwen3-0.6B；B＝完全同 base＋以前監督式 LoRA（不是 Qwen4 教師或其他 adapter）。base revision `c1899de289a04d12100db370d81485cdf75e47ca`，現有 `model.safetensors` 1,503,300,328 B，SHA-256 `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` 與本機保存的原快照相符；監督 adapter 9,204,512 B，SHA `8ec7e3449496544a1be73eb76468c2d1672850d9b5cccfe9dba8c41d9f196dbe`，配置 `7b2bca73f7144f02d3b38353838e20f8cce397febd332adee937f81e4f7a7360`。兩臂從 base 載入相同 tokenizer 與其 config 內原 chat template（template UTF-8 SHA `a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8`）。不改模型、tokenizer、系統提示、grammar、配置權重或正式介面；以 scoped 研究檔分開託管題目及評估即可，不把全庫和模型帶至另一主機。

1. **盲性是可稽核的資料流。** 新舊工作資料分離。公開資料僅包含允許 schema 的無意義 row ID、新問題及其合法 World；expected、配對映射、逐題金標及其雜湊由獨立側放另一份檔／新私有目錄。工程階段先確認計畫在原 `compile_plan` 可行，所有成對變化如上、其他欄保存。在第一次正式載模型前鎖公開題、獨立 gold（含證明身份的完整 SHA）、scorer／worker、原生產程式、base/adapter/tokenizer。兩次單臂 worker 不拿 gold 路徑、內容、摘要、資料分組或另一個模型的預測；模型推理只得原 system context 與一列 user prompt。兩臂各有一次 fresh 進程、每列無對話記憶，先各自 write-once 封存完整的逐列預測／錯誤及摘要，才由原本未看模型輸出的評分方開 gold。這不是 OS 對同 UID 的硬隔離。禁止先以 `benchmark.evaluate` 在同程序讀取已附 expected 的資料、給模型示例或以答案 NLL 代答。
2. 使用原 [LanguageModel.plan](../genesis_lite/language.py) 與原 `compile_plan`、相同 schema-constrained greedy decoding（不啟用 thinking、teacher、4-bit、offload、CUDA、reference planner 或 fallback）；FP32 CPU，token_budget=4096、每列 max_new_tokens=256、object_budget=2048。不更改任何生成 kwargs／停止條件、不補 JSON、不增提示、不 retry 或調參。工程中可用無答案的空入口或假 planner、固定邏輯、tokenizer／hash／metadata做前檢；不得借正式題或真模型試答挑題、挑 cap。期望的單組精簡編碼須在固定 token 限額內，兩臂使用相同 sha 的提示與 World。記真 prompt／實際生成 token 數（含終止/達 256 的狀態與定義）、每列與全臂耗時、實際成功／無效／逾時／未嘗試；可以旁觀原參數與回傳長度但不替換內容或選下一 token。若無法直接量到一項，明列未知，不能用重新 encode 過的精簡 Plan 長度冒充實際生成。
3. 原 `plan` 會真正做生成、完整鍵／型別及空間編譯。先分開報可解析 JSON／完整 schema／原 compile／有效 Plan（有觀測才宣稱）；之後用原 [compare_plan](../genesis_lite/benchmark.py) 評估 **full exact**：模式、所有屬性與其關係圖均要符合，原實作對色彩與 scale 的身分取到小數三位，不追加寬容比對。另獨立報 requested-core exact：append、恰一個 group、kind、count=1、relative relation、解析出正確既有 anchor ID；不把原 `relations_correct` 錯稱純 anchor 分數。另檢原 compile 後既有物件身分與全狀態不變、新物件位置相對兩側/上方符合已知 AABB 及原 gap=.12 m，幾何比對允許最大絕對 1e−8 m；不把 schema 合法／位置可編譯當成語意答對。沒有正確 gold 匹配或無效輸出不能由重讀時的 Pydantic 預設補全。
4. 每臂以原 16 列為分母；分列語言、四組、各 cell 的 validity、core 及 full exact。配對成功＝**兩格都正確**，並有對的翻轉（W/K/T）或有證據的等義不變（P）；核心與全欄判據分報。兩語各 0–4 對、總 0–8；每結構組的兩語也各給結果，不把 32 次生成當獨立樣本。預先列可反駁假設：若只學 grammar 或抓第一個 ID，合法率可高、成對正確仍低；若 adapter 真能利用這個公開差異，其固定可見配對分數可比 base 高；相同或更差也照報。沒有統計顯著性、泛化或升級門；任何正向結論只限實測家族／語言，不拿一兩題宣稱模型優於一般強基準。

## 對照、停損及交付

- 獨立非正式工程負例：合法但錯錨（另一既有 ID）能 compile 卻不能被 core/full scorer 放行；固定同一答的 W/K/T、P 兩格同錯均不能算成功。缺必要鍵／壞 JSON／不存在 ID、超物件預算、重複／漏 row、交換 arm 或 predictions/gold 摘要錯需明確拒絕；完整新 Plan 在原 compiler 與 scorer 的正例。預測程序在沒有 gold 檔的隔離目錄仍能處理不含 answers 的工程公題；有額外答案欄時整列拒絕且不交給模型。推理與金標沒有共用 ground-truth 選擇器，不使用原 reference planner 決定正式預測。
- 限單一已授權本機研究環境，僅已有的 model/adapter/tokenizer／transformers、torch、PEFT、lm-format-enforcer、原 schema 與 CPU。本機 2 個已授權 CPU 以內、數學推理單緒、全程 **30 分鐘／6 GiB 程序樹 RSS／128 MiB 新產物**（不含既有唯讀模型）。順序先 base 再 adapter，不同進程不共駐，每臂等上限 **825 s**（含該臂載入、推理、封存），保留總額其餘時間給前置與評分；記錄外部牆鐘/峰及負載差，不宣稱同等實際 FLOPs、token、速度或物理預留。依賴或模型不相符、來源／題鍵不一致則不進正式；逐題真 decode/compile 無效記已試且失敗，不新增 token、換精度／機器或回填。若 OS／程序／分攤資源中止，以有序逐列工作紀錄封存已嘗試與確切缺列（尚未生成標為 not_attempted）；若兩臂無法形成各自完整可稽核的成功／無效／未嘗試清單及獨立封印，則不開 gold，整體未驗。未嘗試／未形成可解答案分開，原始分母不縮，報 coverage 及下上界，不能稱「全部模型答錯」或達標。禁止連帶訓練／下載／推送／正式世界或權重更新。
- 僅新增隔離入口 `python -B -m scripts.study_semantic_grounding NEWDIR`（新私人目錄），不改原 CLI。預測側 `scripts/predict_semantic_plans.py`、`tests/test_semantic_plan_prediction.py`；題目／獨立評分／監視側 `scripts/study_semantic_grounding.py`、`tests/test_semantic_grounding.py`。不發佈模型權重、實機路徑、帳號、壓縮依賴或私人資料。只留必要匿名、可審的科學欄與資源收據。最後階段由三 Dot 對照 AGY 反方及盲封、各格與成本裁決。本研究沒有原需求的 ≥200 個獨立樣本、overall exact ≥85%、多容量／同條件教師及各類要求，也不涵蓋長劇情、隱含意圖或真實跨域用途；G1/M1/M2 正式 HOLD。若本輪完成後只剩改硬契約或新增獨立權限／量測，停下請發起人選擇，不用重複這16題延長研發。

**事前反方裁決。** Gemini 提出四類混淆：grammar 合法不等於有指代依據、列表順序可能提示、兩語與四組案例並非獨立、名義 token 上限不能代替實際成本。三位 Dot 對照原介面後採納上述分層、成對反事實、原列表排序的平衡、真實 token／資源計量與封盲；不增多個真實樣本或泛化宣稱。刻意區分「固定的可見差異有無被兩個舊模型用對」與原 G1 的能力認證。
