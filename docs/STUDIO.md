# GENESIS Studio PoC v0.1 · P0-PoC

## R6 · 用剛生成的 B 建立研究世界

在已有下節研究產物的 Linux 桌面，首次更新後先重建生成器。新 Studio 需要支援 `--receipt` 的執行檔。

```bash
bash scripts/build_sections.sh
bash scripts/studio.sh --phase3
```

1. 第一頁保持「WF2 原件優先」。預設種子 29、銷 1.15 格、間隙 .06 格。等待 B 通過，按右上「以 B 建立研究世界」。新頁籤以 R6 和收據摘要命名。第二頁仍保留舊對照。
2. 在新頁按「運行」至 T180，拖回 T60，保持分支重力 −0.25，按「從此刻分支」，再按「運行」。勾選「右側對照原分支」，拖至 T90。點「G2 資產來源」核對原請求，點「掃掠診斷」檢查不同間隙。
3. 回第一頁，選種子 17，分別將銷設 .82、1.16，擴孔上限 .35。每次修改後按「生成對照」再建世界。兩件分別保留原形和重算。若改成 1.15、上限 0 會拒絕；恢復 .35 並勾選限額 1 會顯示未驗證。舊合法頁仍可操作。
4. 終端列出 `live` 開頭的資料庫、來源目錄及摘要。新頁的歷史保存在本機，當前 UI 僅在本次工作階段切回新件。下節舊 `--world` 重開指令只適用固定測件。

[結果及實拍](R6_LIVE_RESULTS.md) · 原生回歸 `bash scripts/test_world_live.sh`。自動 GUI 另用 `xvfb-run -a -s '-screen 0 1800x1100x24' env LIBGL_ALWAYS_SOFTWARE=1 bash scripts/studio.sh --phase3 --capture-live`，結束後將輸出的完整 live 行作為 `python3 -B scripts/audit_live_capture.py` 的四個參數。

## Phase 3 · 同窗分項評閱

在有本機研究產物的 Linux 桌面執行。依下方 E5、WF2 兩節準備原生執行檔、Qt5、OpenGL、SQLite3、凍結權重及 E4b 資產。GitHub 不含本機權重與研究資料。

```bash
sha256sum -c configs/studio_sections.sha256 configs/studio_review.sha256
bash scripts/studio.sh --phase3
```

1. **G2** 自動跑 29-flat-0。開 XY 截面，比較 A 擴孔與 B 用 96 邊量規保留原件。頂端比對上次 B 通過的套筒與 WF2 的網格 SHA-256。改種子後按「生成對照」，比較 17 的重算。勾「限額測試」再跑可觀察未知。切換到 OFFLINE 或重新生成會清空舊比對。
2. **WF2** 按「運行」，再按下方 WF2 步驟於 T60 分支，比較 T90。此頁固定用 29-flat-0 和 0.70 格原銷。上一頁的 1.15 格量規與改形結果不會替換世界資產。
3. **WF3a** 點「材料反推」，量測三次再揭示留出結果，對照兩種誤差下的預測區間。這是獨立合成單軸測件，套筒材料仍未知。

終端會列出新目錄。用 `bash scripts/studio.sh --world 29-flat-0 目錄路徑` 重開該次世界。自動評閱需 xvfb-run，執行 `bash scripts/test_phase3.sh` 會另建資料夾，輸出截圖、索引及重播命令。見[第七輪紀錄](PHASE3.md)。

![Phase 3 預設案例與網格比對](studio/phase3.png)

## WF3b · 三維拉伸與卸載

執行 `bash scripts/studio.sh --pull`，預設 17-flat-0。可指定 `bash scripts/studio.sh --pull 29-flat-0` 或改用 43-flat-0。沿用下節環境及凍結產物。啟動時計算一次原生峰值解。兩窗同步旋轉、縮放，左為原件，右為 Y 軸拉伸。滑桿兩端皆為零載，中點每端 1 μm。線彈性下位移及反力隨載入比例變化，儲能隨比例平方變化。

取消「位移 ×5000」看真實比例。勾選僅放大形變，可能引入視覺失真。色階以該件峰載表面最大位移為上限，數字不放大。無塑性、接觸或世界寫入。[適用範圍](WF3B.md)。附加 `--capture` 保存峰值到新目錄 workspace/studio/wf3b-*/pull.png。

![三維自由孔壁拉伸](studio/wf3b-pull.png)

## WF3b · G2 三維體積及中截面應力觀測

執行 `bash scripts/studio.sh --section`，需要 WF2 的桌面環境及本機 E4b 凍結產物。左側為原生讀入的三維原件，右側為取自 Z=0 的 1 mm 合成試片。切換三個種子，拖動滑桿從零載入至中點峰值再卸載。勾選「位移 ×500」只放大位移，應力色階固定 0–35 MPa。網格可顯示三角形分布。左側物件不會跟著變形。

`bash scripts/studio.sh --section --capture` 切換三例並將 section.png 存至新建的 workspace/studio/wf3b-*。滑桿依彈性解縮放載荷，無世界寫入。[驗證協議與限制](WF3B.md)。

![G2 生成件與中截面應力分布](studio/wf3b.png)

勾選「三維體積」後，滑桿改為由底至頂的水平切面高度。「網格」顯示切面上的四面體邊界。「標出問題單元」把整件所有 q < 0.01 的單元中心投影到 XY 平面，橘點可重疊或出現在切面以外。數量以右下方為準。這個模式不計算應力。取消「三維體積」回到二維載入試驗。上述截圖命令也會保存 solid.png。

![三維切面與問題單元中心投影](studio/wf3b-solid.png)

在「三維體積」中勾選「背景格」，拖動高度並開啟「網格」。橘點為切面所在格層上下兩面的延拓節點，可能位於物件外或投影重疊。橘色區域使用延拓，紫色為未使用延拓的小切格，青色為一般支撐。這是位移基底診斷，顏色不代表應力。全件統計包含其他高度。截圖命令另存 background.png。

![三維背景格及延拓節點](studio/wf3b-background.png)

## WF3a · 單軸載入與卸載

在專案根目錄執行 `bash scripts/studio.sh --axial`。使用下節相同 Linux 編譯環境，不需模型、E4b 產物或 MuJoCo。每次建立新的 workspace/studio/wf3a-* 目錄，內含五個獨立案例的 history.db 類型檔案（cycle-*.db）。`bash scripts/studio.sh --axial --capture` 自動檢查並保存 axial.png。

1. 預設停在 317 MPa 案例卸載終點。按「播放」從頭回看，或拖至 1 秒峰值與 2 秒終點。世界 60 Hz，播放約每 33 ms 顯示一筆，播放速度不改變求解。
2. 上方測件保持原長，中間為當下形狀，下方橘色為從該點完全卸載後的形狀。左拖旋轉、右拖平移、滾輪縮放。取消「顯示位移 ×100」可看實際比例。右圖橫軸及讀數始終使用實際伸長。
3. 切換 250 MPa 和 317 MPa 觀察回復與永久伸長差異，再選剛體比較。這是既定載入歷史的只讀觀測。材料和幾何均為合成對照，適用範圍見 [WF3a](WF3A.md)。

![317 MPa 完全卸載後的實拍](studio/wf3a.png)

### 材料反推與同預算比較 · Phase 3 第一輪

啟動 `bash scripts/studio.sh --axial`，按上方「材料反推」暫停回看。此視窗每次從未受載的 1 m 合成測件開始，與主視窗所選歷史或剛體對照無關。

1. 選 ±10 μm，每按一次量測，固定、主動、隨機各取得一筆。上表比較相同預算下五個留出預測的平均區間全寬及兩種設計預判。觀察屈服強度 Y、硬化模數 H 及各留出載荷的預測上下界。單一讀數保留多解，端點無法反求彈性模數 E。
2. 量完三次按「揭示留出結果」，比較五個預測與 120 Hz 原生合成測件結果。表中實測欄為模擬真值，不是實驗室材料數據。區間只考慮所設誤差界與先驗，並非統計信賴區間。
3. 切換策略可查看各自的讀數、預測與設計。拖動滑桿回看先驗及各次更新，回看早期步驟會隱藏答案且停用重新設計。量測總是接續最新進度。改選噪聲才會重置。相同設定使用相同隨機種子方便比較。單次畫面不能代替[完整實驗](PHASE2.md)的重複量測。按「重來」或關閉視窗不改世界歷史。

執行 `bash scripts/studio.sh --axial --capture` 自動檢查六種設定、揭示時機及歷史版本，於新目錄另存 loads.png、loads-50.png、comparison.json 和 redesign.png，檢查四種工況及鎖定。此分項示範尚未串接 G2 整件反推及重新設計。

![固定選載三次後揭示五個預測結果](studio/wf3a-loads.png)

### 截面重新設計 · Phase 2 第十二輪

完成三次量測後按「重新設計」。沿用當前材料範圍，無需先揭示留出結果。切換加強、減重、維持或質量受限。勾選「鎖定 100 mm」可測試禁止改形的結果。更換噪聲後需重新量測。

青色為原件，橘色為最輕合格候選。兩者各自施加相同拉力，按實際比例顯示卸載後網格。細微伸長可直接比較表格。「待補測」表示仍有相容材料可能超限，「無可行候選」只涵蓋本次支援範圍。未通過時只顯示原件。此操作不寫入世界。

![同一拉力下加強截面與原件的卸載結果](studio/wf3a-redesign.png)

## WF2 · 同一世界的雙視角與重力分支

在 Linux 桌面、專案根目錄執行。需要 g++ C++17、pkg-config、Qt5 Widgets/OpenGL、GL、jsoncpp、SQLite3 開發套件與本機 workspace/ed/e4b 凍結結果。首次自動編譯。每次新建獨立歷史，終端列出案例及資料夾。可用第三行重開自己的資料夾。

```bash
bash scripts/studio.sh --world
bash scripts/studio.sh --world 17-flat-0
bash scripts/studio.sh --world 17-flat-0 workspace/studio/wf2-XXXXXXXX
```

1. 點「運行」，世界每秒目標 60 tick，到 T180 自動暫停。左右視窗各自左拖旋轉、右拖平移、滾輪縮放。橘色軸銷沿 Z 軸通過青色固定套筒。套筒取自 E4b 既有條件生成，銷是程序測件。
2. 暫停後拖到 T90，原分支 Z 約 0.025 m。拖回 T60，設重力 −0.25 m/s²，按「從此刻分支」，再運行至停止，拖到 T90 比對 Z 約 0.11875 m。分支繼承當時速度。
3. 勾選「右側對照原分支」。左右視角同步，左側為選取分支，右側為原分支。T90 應顯示 ΔZ 0.09375 m、ΔV 0.37500 m/s。超出原分支歷史時右側隱藏，不預測未記錄時刻。取消勾選可恢復獨立視角。
4. 按「G2 資產來源」查看生成條件、收據、套筒、量規及模型清單摘要。尺度和密度是 WF2 指定值。這裡載入凍結成果，不重新生成。下拉選回原分支，同一時刻換角度觀看。時間軸只供回看，只有最新版本末端可接續運行，從舊版本繼續需顯式分支。重開預設選最新版本。歷史保存在資料夾內的 history.db，必須保留對應 E4b 資產。

![WF2 同時刻比較，左為變更重力後的分支，右為原分支](studio/wf2-compare.png)

執行 `bash scripts/studio.sh --world 17-flat-0 --capture` 可建立一組分支歷史及四張截圖。用上方第三行指令重開輸出的目錄，選最新分支，拖至 T90 再勾選對照。[Phase 3 驗證](PHASE3.md)。

[驗證與限制](WORLD_REVIEW.md)。若世界試驗入口不可用，以下 E5 仍可獨立操作。

### WF2 掃掠診斷

開啟 `bash scripts/studio.sh --world 17-flat-0`，按「掃掠診斷」。運行中會先暫停。青色為套筒網格沿 Z 軸的局部投影，橘色為理想圓銷，白虛線加上最低徑向間隙。所有百分比相對於一個網格間距，毫米換算沿用 WF2 指定尺度。

- 原始半徑 70%、間隙 6% 通過。改為 100%、25% 可看到圓銷尚有空隙，但無法滿足要求。改為 125% 半徑可看到接觸或干涉。按「恢復原條件」回到原件。
- 固定半徑 115%、間隙 6%，切換啟動指令的案例 ID 比較。29-flat-0 通過、17-flat-0 間隙不足、17-flat-5 接觸或干涉。
- 畫面為隔離試算，關閉後仍用原銷運行。判定使用投影三角形的最小距離，不以畫面像素量測。自動擷取另存 history.db.sweep.png。

![WF2 圓銷仍可通過但徑向間隙不足](studio/wf2-sweep.png)

### 量規精度診斷

執行 `bash scripts/studio.sh --world 29-flat-0`，開啟「掃掠診斷」，將半徑改為 115%，間隙維持 6%。下方列出 48、96、192 邊外接量規的最壞方向裕度。正裕度超過容差代表整個外接圓可通過。負值表示此界限不足以判定，仍需實際三角形檢查。這裡的毫米依 WF2 指定尺度換算。使用 `--capture` 另存 history.db.gauge.png。

![29-flat-0 在相同半徑下的量規裕度比較](studio/wf2-gauge.png)

## E5 · 造物驗收

在本機專案根目錄執行。Linux x86-64、C++17、Qt5 Widgets/OpenGL、jsoncpp、桌面 GL 及現有原生工具與 ONNX Runtime。若缺執行檔，先跑 `bash scripts/build_runtime.sh` 和 `bash scripts/build_sections.sh`。模型與研究資料未上傳，單獨 clone 不含本機證據。第一個摘要固定模型，第二個固定完整重播所需的五份評分表。使用既有凍結資料，勿為不同權重重寫摘要。

```bash
sha256sum -c configs/studio_sections.sha256 configs/studio_review.sha256
bash scripts/studio.sh --review
```

1. 開啟後先看 E2l 固定孔與條件孔。換 E2m 指定高度或 E3b 孔壁細節，修改參數後點「生成對照」。左鍵拖曳旋轉、右鍵平移、滾輪縮放。兩窗共用相機，可切換頂面、正面、線框與 XY 截面。
2. 選 E4b 偏心破壁，比較保持外框與允許局部補強的差異。開啟量規查看 E4a 軸銷，再試尺寸鎖定與引導後仍干涉。勾「限額測試」觀察預算不足。拒絕的粗場切片只能診斷，不可視為合格表面。
3. E3a 是 OFFLINE 已知薄片重建，20 件 × 3 種子。其餘案例以 C++ CPU 執行限定形狀的條件生成與數值約束。灰模不代表材質能力，靜態間隙不代表動態安全。未驗收自由提示詞、承重、任意物件泛化或 G2 正式出口。

每次原生比較存至新的 `workspace/studio/review-<uuid>/`。保留兩份輸入 `0.json`、`1.json`，子目錄的報告、粗場與通過的網格，以及 `comparison.json`。不寫入世界。關閉後用 `bash scripts/studio.sh` 回到原入口，或用 `--study workspace/ed/e2k/scores.json` 回看 E2k。詳見 [實驗與回歸紀錄](G2_SECTIONS.md)。

### WF2 換銷再生成 · Phase 3 第四輪

在 `bash scripts/studio.sh --review` 左上選「WF2 換銷再生成」。預設使用 17-flat-0 的生成條件，軸銷半徑改為 1.15 格、間隙 0.06 格。兩側都允許局部外壁補強。A 固定原半軸，B 使用既有量規引導，在指定上限內調整半軸，再由凍結模型生成。選「XY 截面」可對照量規和實際孔形。

- 預設 A 拒絕、B 通過。改「擴孔上限」為 0 後按「生成對照」，兩側均拒絕。
- 恢復上限 0.35，將銷半徑調到 1.85，再生成，兩側均應拒絕。調整其他參數後的任意組合未逐一驗證。
- 此處直接以格距輸入。第三輪「掃掠診斷」的 115% 等於此處的 1.15。此視窗使用外接多邊形量規，第三輪使用理想圓銷。通過只核准離線比較，沒有寫入 WF2 歷史。

![同一加嚴條件下的固定半軸拒絕與受限擴孔通過](studio/wf2-refit.png)

### WF2 原件優先 · Phase 3 第六輪

執行 `bash scripts/studio.sh --review`，選「WF2 原件優先」。A 直接引導擴孔，B 先驗原件，兩側使用相同銷、孔心和補強限制。切換「XY 截面」可比較實測孔形。

- 預設種子 29、半徑 1.15、間隙 0.06。B 用 96 邊量規保留半軸 2.9 × 1.2。A 的短半軸增加至約 1.313 格。
- 換種子 17，按「生成對照」，B 確認干涉後重算。擴孔上限調到 0 時 B 拒絕。勾選「限額測試」再生成時應顯示未驗證。
- B 的兩次檢查共用接觸限額，回執中 total_triangle_tests 是累計數，若有重算，original_attempt 保存第一次的檢查。兩側結果都不會寫入世界。

![直接擴孔與原件優先對照](studio/wf2-original-first.png)

![條件孔形](studio/e5-pair-0.png)
![截面檢查](studio/e5-section.png)
![偏心破壁與補強](studio/e5-pair-4.png)

## 歷史對照

> E2k 執行 `bash scripts/studio.sh --study workspace/ed/e2k/scores.json`。預設 17/flat-bored-0，切換 local 與 calibrated 比較高度，用「頂面」核對孔洞。高柱是未改動的對照。校正係數由固定扁平訓練類估計，偏心結果在各組 shifted。見 [E2k](G2_ED.md)。

> E2j 執行 `bash scripts/studio.sh --study workspace/ed/e2j/scores.json`。選 17/tall-bored-0，切換 delta 與 local，點「頂面」檢視中央孔。17/flat-bored-0 可見比例退步。local 使用已知軸心與訓練所得單一直孔截面，僅供離線診斷。平移附加案例保存在 scores.json 的 shifted 及 local-種子/shift-高度 目錄，未列在選單。見 [E2j](G2_ED.md)。

> E2i 執行 `bash scripts/studio.sh --study workspace/ed/e2i/scores.json`。切換 delta 與 axis，觀察 29/tall-bored-0 的兩個分量及中央堵塞，或 43/flat-solid-0 的比例退步。通孔件下方列出中央四格全堵層數、三底形孔壁漏填總數、相對實心預測的孔外翻轉格數。詳見 [E2i](G2_ED.md)。

> E2g 執行 `bash scripts/studio.sh --study workspace/ed/e2g/scores.json`。delta 和 fourier 使用相同差異區損失，僅切換解碼座標。比較 17/flat-bored-0 的局部改善與 43/flat-bored-0 的退步。29/tall-bored-0 切至 fourier 會顯示原生拒絕原因。詳見 [E2g](G2_ED.md)。

> E2f 執行 `bash scripts/studio.sh --study workspace/ed/e2f/scores.json`。切換原損失 attributes 與差異區監督 delta，兩組皆使用相同顯式屬性。選 flat-bored-0，比較種子 17 中央堵塞、29 比例退步及 43 合格。可旋轉至俯視檢查，中央狀態取自離線場評測。詳見 [E2f](G2_ED.md)。

> E2e 執行 `bash scripts/studio.sh --study workspace/ed/e2e/scores.json`。預設 17/flat-bored-0，切換 text 與 attributes 可見扁平比例改善、中央仍堵塞。attributes 直接使用兩個已知請求標記，未做自然語言解析。seen- 代表訓練用句型，其餘為驗證句型。重跑方式見 [E2e](G2_ED.md)。

> E2d 離線唯讀對照。以 `bash scripts/studio.sh --study workspace/ed/e2d/scores.json` 檢視 train 和 val 的四種程序式目標。以 `bash scripts/studio.sh --study workspace/ed/e2d-prior/scores.json` 查看短訓預測，選 17/flat-bored-0 並切換 single 和 multi，可見靜態通過但通孔與高度都失敗的案例。test 不顯示。資料製作與重跑見 [E2d 結果](G2_ED.md)。

> 文字條件對照執行 `bash scripts/studio.sh --study workspace/ed/e2c/scores.json`。固定物件與種子，切換 original、rewrite、short 及 0、8 輪上限。上方顯示實際輸入與必要條件結果。

> 發起人已核准 [E＋D](G2_ED.md)。Studio 的「研發對照」可讀取本機 workspace/ed/e1/scores.json，切換 36 件離線重建和三種解析度。也可用 `bash scripts/studio.sh --study workspace/ed/e2b/scores.json` 選擇四種提示、三個種子與八種精修條件。baseline 為原策略，skip 略過首輪，half 將窄帶更新減半，first 選首個達標候選。數字代表輪數上限。畫面只讀，不提交世界。

2026-12-19，E1 操作整合。兩個既有部署包在同一個 C++ 視窗執行。只有服裝路徑能提交到自己的版本目錄。這次沒有改動 [AL-1.1](ARCHITECTURE_LOCK.md) 或 [MAB-1.1](REQUIREMENTS.md)，沒有訓練或合併權重。

## 啟動

在專案根目錄、有圖形桌面的 Linux x86-64 終端機執行。這台主機已建置完成。

```bash
bash scripts/studio.sh
# 直接驗證並載入本機交付的第三個版本
bash scripts/studio.sh --open workspace/studio/20261219-233212-b2e5523759/world
```

重建環境先按 [README](../README.md) 備妥 Runtime 相依與部署包，執行 `bash scripts/build_runtime.sh`。Studio 另需 g++、pkg-config、Qt5Widgets、Qt5OpenGL、jsoncpp、桌面 OpenGL 2.1 相容模式，建議 Noto Sans CJK。Ubuntu 套件包括 qtbase5-dev、libqt5opengl5-dev、libgl1-mesa-dev、libjsoncpp-dev。腳本依時間戳編譯視窗。實測 Qt 5.12.8、ORT CPU 1.20.1，無須進入 Python 或 CUDA 環境。無 GPU 可在圖形桌面用 `LIBGL_ALWAYS_SOFTWARE=1 bash scripts/studio.sh`。僅 clone 公開倉儲不含本機模型、作品或二進位。

| 本機部署目錄 | manifest.json SHA-256 | 可替換同契約部署目錄的環境變數 |
|---|---|---|
| workspace/p3/v1/deploy | `16b675b59bdd7cdea6c5ae15262514bfc7ce7c1f7f5cb2d8bab6a466b37befec` | GENESIS_STUDIO_OUTFIT |
| workspace/production-wtjButX4/deploy | `a623d06fb12e26ad87fdebc2c22b75cc89e706145399d23f940028ff08abebff` | GENESIS_STUDIO_OBJECT |

對應訓練檔保留於 `workspace/p3/v1/outfit.pt` 和 `workspace/production-wtjButX4/train/production.pt`。比較新舊模型時各建新作品，固定提示、步數與種子，對照結果和失敗率，勿用新權重續改舊世界。

## 操作與實拍

1. 選「服裝世界 / 文字」，保留預設提示「穿藍色短袖洋裝、戴金色眼鏡與黑色帽子，加一條紅色腰帶與銀色手鐲。」種子 17、20 步、精修預算 8。按「生成新作品」。左鍵拖曳旋轉、右鍵平移、滾輪縮放。切換視角或預覽、灰模、部件色與線框。右欄選部件高亮並讀取父節點、面數與粗糙度。

![初始世界](studio/create.png)

2. 選 dress 換色，再按轉頭。右上版本選單比較 r000000 至 r000002，舊版本禁止編輯。回最新版本，左欄向下捲動測試左臂。畫面保留最後合法版本，底部列出碰撞對。角度為目標弧度。右側「限額複檢」只給一次測試預算，示範證據不足，無權更改既有判決。

![碰撞拒絕及保留的合法版本](studio/reject.png)

3. 切換「獨立物件 / 文字」，用預設 `round ring with a central hole`、同樣預算生成，切線框觀察內孔。開啟產物可看原生材質與 3 張視圖。回服裝可按「重開服裝世界」選擇 Studio 請求下的 world 目錄，先驗歷史再載入。獨立物件保留在磁碟，視窗未提供重新匯入該類物件。

![環形物件線框](studio/wire.png)

## 請求與證據

`native/studio/main.cpp` 用 QProcess 直接傳參，每次產生新目錄，單一視窗同時只跑一個請求。每次 2 推理執行緒，上限 120 秒。服裝由 [genesis-outfit](OUTFIT.md) create/apply 執行，編輯帶 actor、event_id、expected_revision。沿用 world.cpp 上鎖、候選檢查及原子提交。view.hpp 讀取網格與顏色，僅持有相機及顯示資料。genesis-run 用 strict 模式獨立輸出。genesis-check 只讀。遇程序異常或超時先 verify 再重開，畫面失敗不能推論交易一定回滾。

所有下列路徑相對於 `workspace/studio/`。每個請求有 request.json、result.json，包含 argv、執行檔及部署清單摘要、程序輸出、退出碼與耗時。編輯另存 intent.json。圖片輸入保留原路徑與摘要，需自行保留來源。不得公開私人輸入。服裝每版保存 state.json、rest.f64、mesh.obj、color.f32、report.json、revision.sha256。只有這份原生歷史可寫。

| 操作 | 請求目錄 | 程序 ms | 實際結果 |
|---|---|---:|---|
| 服裝 | 20261219-233212-b2e5523759 | 3317 | world/r000000，40,794 點、81,536 面、19 部件、171 對，靜態 PASS |
| dress 青綠格紋 | 20261219-233216-a1c9cb1b35 | 516 | r000001，網格逐位元相同，只有 dress 顏色摘要改變 |
| head 0.55 | 20261219-233218-60e647c004 | 499 | r000002，區間 PASS。世界座標只有頭、眼鏡、帽子改變 |
| left_arm 0.65 | 20261219-233219-c2da17f8d1 | 407 | FAIL，退出 2。軀幹與左臂、左臂與洋裝、左前臂與洋裝及腰帶共 4 對，無第四版 |
| 環形物件 | 20261219-233220-7a2eac3598 | 276 | object/mesh.obj，716 點、2,148 邊、1,432 面，每邊兩面，Euler 0，靜態 PASS，尺度未知 |
| 重開 | 20261219-233221-801d107155 | 68 | 驗證 3 版，讀回同一 r000002 |
| 靜態限額 | 20261219-233222-8743e2157d | 258 | UNVERIFIED，退出 3，collision test budget exhausted，無寫入世界 |

單次子程序耗時取 result.json，不含視窗載入。初次服裝和環形物件子程序峰值 RSS 分別 162884、38628 KiB。介面與直接 CLI 的初始 OBJ SHA-256 均一致，服裝 `1279c62431c2ed60ffa5dca5c8b8946d4bd13526673be6d83f7bcb104cf59150`，環形 `fc15a3509e47a6a8b3067f3046f09796e745db067ae3dbd0518739fe18e3f03d`。不同事件使用新 ID，歷史摘要可不同。

```bash
bash scripts/test_studio.sh
bash scripts/test.sh tests/test_outfit_rig.py tests/test_contact_native.py
```

第一項另需 Xvfb、xauth、Mesa、Python 3 標準庫。以虛擬桌面操作真實視窗並離線核對，寫入新 check-* 目錄。交付的 `check-bxJ6rYRh/` 包含 actions.log、history.log、screens/ 八張實拍及 edited.glb（19 節點）。第二項 33 passed。本輪共 17 次生成或編輯，含兩次 CLI、三輪各五次視窗請求，工作目錄約 65 MiB。最初沙箱無法連線顯示，改用獲准的隔離 Xvfb。第一次姿勢斷言誤讀靜止摘要，已改驗靜止摘要不變且實際 OBJ 指定部件移動，舊案例與完整重跑通過。未在使用者桌面手動測滑鼠或 GPU 驅動。

## 能力界線與復原

| 能力 | 本次證據與瓶頸 |
|---|---|
| G1 | 服裝受限詞彙、物件文字條件。三面圖 PNG 已接命令，本輪未測。無開放功能圖推理、新物種或未見 Registry 驗證 |
| G2 | 兩條神經條件生成。160 格服裝輪廓與距離場，24³ 物件流及解碼。環孔可見但有切面，裙襬不對稱。沒有測無條件自主生成、已知幾何重建、稀疏 QEF 或 B41 品質 |
| 組裝與載入 | Aster 14 件程序人偶，帽、眼鏡、腰帶、手鐲為程序配件，洋裝是生成件。重開只載入既有版本。胸針、卸件按鈕已接意圖，本輪未驗。無外部預製模型代生成 |
| G3 | sRGB 頂點色、OpenGL 簡易光照。物件視窗用固定黏土色。未驗神經分層材質及重打光 |
| G4 | 已驗剛體關節、碰撞拒絕與附著跟隨。人偶分段有間隙，未驗蒙皮、承重、布料動力學或全姿勢安全 |
| G5 | 已驗事件順序、版本回讀及失敗保護。無連續世界時鐘、自主策略或多物件模擬 |

可重用的是原生事件、身份、驗證與觀測介面。主要可見限制是粗幾何與程序人偶，兩個提示無法判定整體泛化或證明統一學習收益。沒有證據要求改動架構。若需撤回，可在獨立分支依序 revert 本文件提交、`bc3375d`、`7bba978`，保留 `b76ac37` 和全部本機資料。發起人評閱後已核准 E＋D，B41 保留待解。
