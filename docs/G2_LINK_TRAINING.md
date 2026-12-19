# G2 結構化配對訓練

## B12 預先登記，訓練與原生解碼的格面上限

2026-12-19 ｜ 父版本 0cf437b ｜ M1/M2 G2 R02/R13/R14。[AL-1.1 §3、§6](ARCHITECTURE_LOCK.md) 要求訓練與解碼共用合法集合。此處處理格面內的配對，頂點一環、分量、硬鎖、接觸與跨格面驗證另計。B11 的確認資料不參與此實驗。

**缺口**　同一份 100 件來源切片（manifest SHA-256 925fee1d08b08bbb07a1a575830a9a1d58837b2f7e82cc2e2ca3bbf388c9e1a4）共有 1,196,972 個格面，84 面超過 8 個端點，最大 14。64 格點 GXD1 掃描報告的 shifted_bins 合計零。GLE2 與 GLE3 分別因列舉上限排除 63、65 個有候選且無已知局部衝突的格面。原生配對上限 96。方向衝突、交錯或禁止的折返不能為增加樣本而當作合法。

**假設**　以 log 空間的區間動態規劃計算較大格面的精確配分函數。開口零分、禁止弧為負無窮。以反向區間機率求每條弧的邊際與梯度。每批工作記憶體 O(Bm²)，時間 O(Bm³)。小格面維持既有矩陣快速路徑。幾何特徵、輸出權重格式與原生核心不變。大格面按實際樣本數納入原有小批次，避免把少量稀有格面當成完整一大批而過度加權。

**工程驗收**

- 對每筆來源 GXL1 重新分類，核對原生候選、真值 ID、周界次序、同向、禁止折返與交錯。逐格面合法弧都能表示，衝突聯集和排除數一致，未分類為 0。另記純開口無候選的零損失面，不能宣稱這能保證全域驗證放行。
- 對 2–8 端點含遮罩及補位的枚舉結果，CPU float64 的損失及梯度最大誤差 ≤ 1e−9。對較大格面以整數計數、有限差分或獨立列舉交叉驗證，96 端點前後向皆有限。GPU FP32 與雙精度小例絕對誤差 ≤ 1e−5。非法序位、重複、非有限值、共用端點與交錯標註拒絕。
- 新選項使同一百件的 GLE2/GLE3 合法有候選面因大小被排除的數量為零。先做實機單輪和跨端檢查，通過後才跑 GLE2 三種子 17、29、43 各 24 epochs。相同 manifest、學習率、更新次數與既有開發 20 件，使用相同 GXD1、fan guard、rim tips 及 B10 淨空。GPU 記憶體不足、非有限損失或跨端誤差超出 1e−5 先停止排錯。記錄實測時間與資源，不跑無門檻長訓。

**品質決策**　同報原合格退步、拒絕、非流形、自交、FN、FP、分量與 F@5mm。新權重只有開發三種子原合格零退步、整件不減且有淨收益、無來源自交門檻通過，才可另凍結未見資料確認。無此證據時維持既有基準，只依工程門檻判斷是否保留可選訓練能力。不以損失下降、覆蓋率或測試通過宣稱生成能力已提高。

## B12 實測 · 6daba68 預登記 · E2 TEMP

100 件重切與 GXL1 一致，1,196,972 格面。獨立重建周界次序、候選及標籤與 C++ 逐列比較通過。GLE2／GLE3 合法候選弧 1,338,663／1,359,961，衝突聯集 2,145／916，無候選合法格面 28,932／28,749，訓練格面 1,165,895／1,167,307，未分類 0。大格面補回 63／65，大小排除皆 0。保留小面枚舉，大面依實際大小分組，計算 log 配分與反向邊際，併入打亂後首個最大批次，每輪仍 143 步。

1080 Ti 單輪 GLE2／3 的 1,543／1,695 條大面候選，PyTorch CPU FP32 對原生分數最大絕對誤差 1.73e−6／1.23e−6 以內。訓練 CUDA 配置峰值（torch allocated）314,171,904／344,667,136 bytes，非整卡用量。三種子 GLE2 各 24 輪含取樣約 18.76–19.29 秒，行程 RSS 最高 1,306,896 KiB，原生分數最大誤差 2.57e−6 以內。未測其他小格面權重跨端全量誤差。

同版 C++、64 格點、fan guard、rim tips、B10，開發 20 件，拒絕計零，弧數只計雙方有輸出者。FN 是漏接，FP 是 FN 加上真值與預測開口數差的一半。

|種子|整件|拒絕|FN|FP|無來源自交 F5|
|---|---|---|---|---|---|
|17|15→15|0→0|866→878|716→727|.989887→.989832|
|29|15→15|1→1|846→849|718→722|.989891→.989891|
|43|15→15|1→1|861→857|734→727|.989900→.989937|

各組原合格零退步、零新增合格，返回者自交及非流形皆零，分量錯誤各 5/4/4 件不變。無來源自交各 12/13，零拒絕。保留 --interval 選項，維持原權重，不開封未見組或延長訓練。報告在 workspace/p18，重現時使用新目錄及既有 GLE2 基準。

```bash
set -e
unset PYTHONPATH
export CUBLAS_WORKSPACE_CONFIG=:4096:8 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
p=.venv/bin/python
d=$(mktemp -d workspace/b12-XXXXXX)
g++ -O2 -std=c++17 -I native/runtime -I/usr/include/jsoncpp tests/link_energy_probe.cpp -lcrypto -o "$d/check"
"$p" scripts/audit_links.py workspace/p7/train/manifest.json "$d/audit" --structured
"$p" scripts/train_links.py workspace/p7/train "$d/smoke2" --interval --epochs 1
"$p" scripts/train_links.py workspace/p7/train "$d/smoke3" --interval --folds --epochs 1
"$p" scripts/check_link_export.py workspace/p7/train "$d/check" "$d/smoke2" "$d/smoke3"
for s in 17 29 43; do
  "$p" scripts/train_links.py workspace/p7/train "$d/full$s" --interval --seed "$s"
  "$p" scripts/check_link_export.py workspace/p7/train "$d/check" "$d/full$s"
  "$p" scripts/probe_sheets.py "$d/base$s" --link-model "workspace/p10/energy$s/links.bin" --fan-guard --rim-tips --rim-clearance
  "$p" scripts/probe_sheets.py "$d/dev$s" --link-model "$d/full$s/links.bin" --fan-guard --rim-tips --rim-clearance
  "$p" scripts/compare_sheet_models.py "$d/base$s/scores.json" "$d/dev$s/scores.json"
done
```
