# ET01 · 實際運算未變時，只更換外部標籤的單流殘差

**預登記，僅供主控收件。** 從已公開 [VG01](../i1_versioned_residual_guard/README.md) 91a397c3c7917a45193f8794f3172ff1f118b42e 開分支，繼承待審 [VR01](../i1_versioned_residual/README.md) 6ae027896e5、[SM01](../i1_self_model/README.md) f152c156ce8，另參其唯讀[VC01](https://github.com/Yojui-Zhang/GENESIS/blob/a70149d4736498a8c1974d0124d9aa13e768c69e/research/i1_version_cut_atomicity/README.md)。正式基準 main 37b04104a304abda0ef4ebd98a24772c01695122 原封 [delayed_residual.hpp](../../native/world/delayed_residual.hpp) SHA-256 097eb0362af24212a179b523d90bab61737128967f8f38746d559e6c9d40ceff 不動。VG01 已有條件工程 pair state4360B，VR01 等值換版冷啟的 AE .625 vs .377475；本題只問能否在**實際依賴全不變且只換報表標籤**時，保留一個原生 state，不無故失去合法舊經驗，並讓各發出的預測仍按原標籤分帳。不是實際父權重換代後沿用、不同個體/分支共享 mutable state，不能因名字、有限樣本或 offset 一次相同而視為等價。

依 AL-1.4 [§5.4](../../docs/ARCHITECTURE_LOCK.md)，同純運算需同完整依賴並個別重驗權利，不能快取授權。R4F/H/N 已驗源頭綁定、陳舊與重複回報；R5A/B/E/F 已驗恢復、容量與因果包；[L06](https://github.com/Yojui-Zhang/GENESIS/blob/87a959d/docs/I1_L06.md) 明示同摘要不足搬回撤源派生狀態。不是重做治理、快取、版本相容或權重/真跨機。原單生存個體、同唯一流、同權利仍有效才有此題含義。

## 事前固定域與最小負例
- 唯一可信合成 fixture contract 是同一個不可變 C++ object／固定函數位址（外部報表 A/B **不屬於父模型版本**）。完整合法合成輸入域：本人測量的 bit x∈{0,1}、anchor∈[0,1] 正規化無單位、兩者合法到達；features(x) 的 f0=x 其餘0、同固定 parent offset f(x)=x/8，H=2、同雙精度後端、無 RNG、同一原生學習律與同一人工已授權物理流；功能係數與任何原始數位資料都未變。兩外部標籤直接用**該同一函數、同一物件**，所以是事前構造的全域同一運算，並非從實測誤差小宣稱真模型函數等價。人工已知授權 flag 每次重驗，只針對本 fixture；無真權威、簽章驗證或模型 artifact ID，真 caller 還需完整來源／權利／數值配置及派生狀態合法之證據。
- 只加定長H2的 pending tag sidecar（old/new label 或空；不含新模型、ledger 或真身份表）。每個 native 成功 advance_timed 之後才更新 tag：先按 t%H 回傳原發標籤及原 native 結果；只有 Applied 才有原發 scored_prediction，Missing/Uncertain 等也按原 tag 報未評後過期；同一物理採樣仍受同一實例的去重上界。異常不更新 sidecar，不發布切點結果；caller 只記成功回條。對照原單控制器直接無標籤執行逐拍數值/score/feedback/update 完全一致；同物理合法資訊的冷重置雙體則固定按 t1 切開、第二 X 排除給空讀以保原去重契約（只作效益和尺寸對照，不再實作 VG01 協調器）。
- t0 先用 A 合法發出；t1 更名前只嘗試五種獨立拒例，均不得進 native、消耗原 pending 或發預測。① 另一父函數 g(x)=1/8，其在當筆 x=1 與 f 同值但在另一合法 x=0 不同；② feature map 改 f0=1−x；③ 另一來源（其餘值相同）；④ canonical contract/來源卻本次權利不明或未允；⑤ 未有 contract identity（null）。全部用同樣 B/合法時鐘/數值，不以其他錯誤層掩飾。只接受 canonical immutable contract + 此次權利 valid，這是人工已知的 fixture 前提；真撤權不能靠轉標籤再開，負例只是無效嘗試而非真歷史撤權。
- 另外 t2 故意一次新 origin anchor=−1（同 contract、非法原生輸入），其舊 X 原本可合法更新；native 原有原子拒後，兩 tag 和 learned count 不變，原本最後可見回條仍 t1；同拍更正為 anchor1/8 後只更新一次，old 原發 tag A 及 score 完整。這是 sidecar 與已驗單實例原子狀態的一次必要連接，不重做舊 native 拒錯矩陣。原生 domain_error 要保留，不將非法 x/anchor 變合法。

## 固定實際 C++ 時序
Horizon2，全局 t0..6，cut=10t；t0 A origin (x=1,anchor=1/8) target[11,30]，t1 B 同 x/anchor/target[11,30]；兩者初始發出.25。t2 舊A origin 合規回報同人造物理唯一採樣 X=[15,15] available16/value=.50/target_tick2，同拍正確B origin x=1 anchor1/8 target[31,40]；只有在上述一次非法後更正成功才發B。t3 重報完全同一X、target_tick3（B t1到期），native 應 Uncertain 且無 score、無更新。t4 新合法採樣 Y=[35,35] available36/value=.625/target_tick4（B t2到期），並發 B x=0 anchor1/8 target[51,60]，檢查完整合成域另一值；t5 無到期、無發出；t6 真缺測（B t4 到期），無 score，不能補發。

單流配 tag 與無 tag 原生強對照 7/7 拍逐欄相同；t2 原發 A score=.25，learned1，B 新發=.25+.25/1.01=.4975247524752475（第一合法 x=[1,0,0...] 殘差 .25，ridge=.01）；t4 評原B t2不重算且 learned2。所有其後分數保留原發標籤：A 發1/評1；B 發3/評1/Uncertain1/真Missing1。cold split 此一對照在 t2 舊流學1後，新流無權借舊狀態，B t2=.25；t4同 Y 合法學新流1、B 原 score=.25。t3 同X排除，cold2個物件合計也只學2份合法 X、Y，不將較多讀當收益。報已評兩題的原始絕對誤差：tag/直接 .25+(.625−.497524…)=.3774752475；cold .25+(.625−.25)=.625。兩缺評仍計發出分母4（非原 I1 正式驗收），t4 新發到 t6未測，不取 t4預測數值當已驗準確率。僅限這個合成域和同一完全未變模型，不能證另一父模型/域也受益；header 本身只涵蓋有限 residual control，不是新增習得方法。

硬門：5 identity/authority 拒、1 native 非法拒、正常重試1次，兩 label pending、learning counts、已發布最後原發全部相符；錯配/未准不偷用原流。原生 tag/直接逐值一致，第一手算誤差≤1e−10、上述 cold 退步保留，同一物理採樣只學一次，報固定 Model+tag、對照冷雙體及暫時本地 native copy，不把固定 payload 當全部程序常駐或真 ACL 成本。若候選固定總 payload 不在 4096 B 內，否決作低成本替代建議。無真實世界、訓練、P1/J2/P0、HOLD 或 runtime/權重變更；單核90s、暫存8MiB、一次編譯及實測、不重跑舊矩陣。上游新真父/來源/權利變動若無完整合法等價證據即停止此窄徑，不再造同構 toy。此題與下游成果均待主控裁決。

## ET01 結案 · 外部標籤更換的有限工程證據
預登 7cc79b8（實作前推核），鎖碼 af13403。[一次原生 stdout](ET01_NATIVE.txt)，exit0。唯一同資訊合成序列中的7個合法切點，tag候選與**無 tag 同一原實例**在每拍 prediction、feedback、scored_prediction 與 learned 全部逐值相同。五個不具等價／合法使用前提的標籤嘗試，並對 native 故意非法 anchor 的第六個拒例，既有 pending tags、last已發布結果、learned皆保留；t1合法更名、t2原同拍修正成功且 X 不重複學。不自稱拒例重新測了所有原生錯誤矩陣或真簽章／真權利；native 內部隱藏 bytes 未另讀，後續各拍精確相同只支持此時序的可觀測回退。

|全分母分帳|發出|Applied原評|Uncertain未評|Missing未評|
|---|---:|---:|---:|---:|
|原發A標籤|1|1|0|0|
|原發B標籤|3|1|1|1|
|合計|4|2|1|1|

t2 同拍回傳老 A 原分.25（合法 X 值.50），不因現報表為 B 而歸錯；B 新發 .49752475247524758。t3 B 收重報同X，原生 Uncertain、無分且仍 learned=1；cold 試件同合法資訊，刻意同X給空讀，原生 Missing且外標 shared-excluded，沒有多一次學。t4 新 Y 值.625，B 原分 .49752475247524758，不拿學過新結果後的預測 .12881612857133951 重算過去分；新發用另一完整合成域輸入 x=0，仍保持同原生直接對照。t6 真 Missing，該筆 t4 新發未評，不能因其數值看起來接近或遠離而聲稱有品質收益。兩個合法採樣各學一次，冷雙體 old/new 各1，單流總2，非兩臂各自獨立樣本。已評 AE **tag/direct .37747524752475242，cold .625**；因此只換外部報表標籤而無故清空真正相同的計算 state 會在此例失去有用殘差。這不是實際父版換代等價證明。另一父函數 g 在有限歷程 x=1 與 f 相同，但其共同完整合法域 x=0 分歧（C++ static_assert），不能用歷史同值或近似容差當等價；三份非 canonical immutable contract（分別另父、另特徵、另來源）、同 contract 但未允及未知 contract 都因人工信任條件不成立而拒絕此窄徑。

**成本**：原生2104B、定長兩 tag 原欄4B，tagged model固定 payload=2112 B（含padding），比較原冷雙體raw4208 B，VG01已實測含共享界/回條pair4360 B。tag return record48 B；live tagged+一次原生內部 model副本4216B（算術固定下界，不等於工作棧/程序峰值）；本試件另有無 tag 參考及冷雙體，不稱實際產品總RAM≤4096。候選若接真來源必保完整合法身份/權利/血緣/時間與版本證據，這些成本未入2112B。GNU time編譯+執行0.98s（user.90、sys.08）、max RSS130440 KiB，單執行約0.00s時鐘精度／max RSS3760 KiB，唯一原生輸出1935B、binary41288B、計時106B、stdout/stderr空，結束暫存目錄47425B（非連續峰值），單核11、90s、8MiB限制內；使用 -pipe、全新 TMPDIR、每檔1024 shell blocks。未量測真整機功耗、長時持久記憶、真正跨版權重載入。

重現（在分支頂層，選許可空閒核）：

```bash
out=$(mktemp -d); export out TMPDIR="$out"
(ulimit -f 1024; timeout 90 taskset -c 11 bash -c '
set -eu
g++ -pipe -std=c++17 -O2 -Wall -Wextra -Werror -Inative/world research/i1_equivalent_version_tag/et01.cpp -o "$out/runner"
"$out/runner" > "$out/native.txt"
')
sha256sum "$out/native.txt"
du -sb "$out"
```

輸出 SHA-256 078e8a3128c08c9da433ed39cf816a60aadc11e70210925448d69b4aa7b67b92。原 header SHA-256 097eb0362af24212a179b523d90bab61737128967f8f38746d559e6c9d40ceff 未改。

**實際接入結論：** 這是已知同一凍結運算及同一合法個體流下，附原發標籤且不冷啟的**條件式資源替代**，非跨請求快取可變經驗、非真父權重更新、非任意等價驗證器。外部證明缺失、實際權重/特徵/規則/數值後端/權利/來源改變或舊衍生資料不再被允，即拒此路徑；不能靠保留原模型地址、重新命名、冷啟、或人工 true flag 繞過實際權限。真 caller 還須來自原有可信權威，不以 pointer、版本標籤或本試件當認證。不為尚無真 caller 而建通用 manifest/router/cache。保留 VR01/VG01/VC01 及 ET01 獨立分支；此方向收束，待真正合格依賴再議，不進正式驗收、不解除 HOLD。

雙反審 Dot 均在執行前唯讀核凍碼和預登，事後各自核對原1935B收據摘要、4發2評、tag歸屬、兩採樣、6拒、手算201/404與AE、direct逐值等和固定payload尺寸。同意限域工程證據；兩份審查不作獨立訓練樣本、真等價證明或正式部署。主控決定是否採納。
