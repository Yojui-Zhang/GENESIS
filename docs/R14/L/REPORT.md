# R14 L / D2 工具交接：READY（正式確認未測）

BASE 9ebb52cb2aa366b89a66b884840f30bcc1f3bbe0；短支線 r14/semantic。預登記 4b0541c84b88c302a38dcb2e27fe55d542dfa630 早於實作、Q 輸入讀取與推理。工具凍結 **57161246981658acd256d9eb891e6b032ef0f15c**。本報告提供可移植公開回執，不變更凍結工具。僅本機分支，沒有寫入 main、推送、訓練或更新正式模型。

**問題與對照：**機械式標註明示數量、部位、軸向及單位，能否使原底模在雙語未見語句輸出完整正確計畫？同一 Qwen3-0.6B 和 tokenizer、FP32/CUDA、固定語法、greedy 及零 in-context examples；唯一處置是候選的來源標註。正式推理由 Q 用無金標輸入執行；L 根本不讀 Q 私有確認材料。公開稿的 syntax/schema validity 不能充當語意或實體 PASS。

|公開練習，每臂預定 8|有效結構與數值域|拒收越域等無效計畫|逾時／未執行|全臂時間|抽樣 worker tree RSS|
|---|---:|---:|---:|---:|---:|
|base|4|4|0 / 0|75.11 s|4.89 GiB|
|candidate|6|2|0 / 0|77.09 s|4.62 GiB|

兩臂 input SHA 22a5959d395801d7de67c684f7a65dd0766f2c946c4bb3ae1d968c40d62cffa8，出題處公開 commit f87ba5e508c9bc35677dacb18ba51f89651788b0，涵蓋英語、繁中各四列，不能當新確認組。最大／最小 token、記憶體、每列綁定數及例外見 [實測資源](public/resources.json)；逐筆未修改解碼、有效性、實際 tokens、來源詞段、時間、EOS、記憶體分列在 public/base/rows.jsonl、public/candidate/rows.jsonl。各資料夾另含不可覆寫預測、封印、版本及設定；claims 只限實測，峰值 RSS 抽樣非實體資源預留。公開最低反例之一：base 回傳合法 JSON 與合法數值域，第一題卻輸出 center=[0,800]；「有效」不能轉為正確。其他負例和功效由 Q 獨立計分，另表呈現。禁以已見公題結果修改本批凍結候選。

**重播/主控：**以原專案既有環境和已釘選的本地 model dir 執行，工作樹只需可唯讀取得 interpreter/模型。不推送權重、原量測環境或確認組。從此分支根目錄執行（以實際既有資源替換參數，OUT 必須是新目錄）：

~~~sh
"$ENV_PYTHON" scripts/r14_l_predict.py --input "$PUBLIC_ONLY_INPUT" --input-sha256 "$INPUT_SHA" --model-dir "$MODEL" --arm base --out "$NEW_BASE"
# 等待完整封印，再啟動不同 fresh process
"$ENV_PYTHON" scripts/r14_l_predict.py --input "$PUBLIC_ONLY_INPUT" --input-sha256 "$INPUT_SHA" --model-dir "$MODEL" --arm candidate --out "$NEW_CANDIDATE"
~~~

每列 input 僅 id/lang/text；模型看文本不看 id、gold、seed、另一臂結果或 N。每個 ID 一筆 predictions.jsonl。只有三種 action 為可解釋輸出；外層無效列 action=null, plan=null，不能視為澄清。rows.jsonl separately records valid/invalid/timeout/resource_error/not_attempted。根目錄 seal.json 凍結 manifests、outputs 及執行環境（fail 時另封 worker_error）。正式 48 同檔同序、48 次/臂、一次、先 base 後 candidate；完成兩臂並由 Q 核對摘要後才可依受控流程評分。正式預估以公題每臂實測乘 6 = 7.5–7.7 分鐘（包含重複計入載入時間，實際依輸出長度/負載不同；非硬上界），正式牆鐘上限 90 分鐘/臂、抽樣 RSS 12 GiB、單卡。

**工程證據：**原專案入口 `bash scripts/test.sh tests/test_semantic_grounding.py tests/test_semantic_plan_prediction.py tests/test_r14_l_predict.py` → **69 passed in 2.55s**。新控制使用自行製作的公開工程樣例，不用 Q 盲題、分組或評分器；模型實跑與單測分列。已見固定語法可能生成越域值，保留所有列。正式語意門、端到端功能層、獨立盲評、跨族及最終 M1/M2 **未驗**。不授予原生部署身份，無 G1、G2 升級。

**審查与限制：**Gemini（AGY 訂閱模型，僅公開協議反方，不作試驗臂）指出詞彙和出題共構、提示長度/排版的混因、雙語群組相依。本原生 Dot 裁決：由獨立 Q 保管出題/評分，報兩語、綁定覆蓋及群組；兩臂只支持「加上這套標註」的系統效果，不能分離長度/詞序/語意綁定的各別貢獻。不在封存協議內增加 placebo 臂，若需因果辨識改在全新預登記。保留原生獨立稽核、審查角色及工程負例，不假裝有人類觀察者。回退：拒用隔離腳本或在整合支線新提交回退，原引擎未變。
