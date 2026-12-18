# 可調整裝備與穿模驗證

## ADR-W06 / IDEA-W06　剛體樹到測試資產

G2、G4、W1、W2、R03–05。只控制關節角無法保證實際表面沒有穿模。假設讓載入的剛體樹帶動幾何及配件，配合 W1 區間檢查，可為衣物和身體的動態驗收建立對照。此為 TEMP 的工程測試人偶。手臂、頭、腿等各段有獨立封閉曲面，關節刻意留間距。替換條件是有連續蒙皮、真實跨體型與布料形變資料、可驗證的接觸後端。穿透則拒絕動作，保留原版。

```bash
bash scripts/build_runtime.sh
mkdir -p workspace/wardrobe
printf '%s\n' '{"head":0.55,"left_forearm":-0.38,"right_forearm":-0.24,"right_arm":0.13}' >workspace/wardrobe/wave.json
build/runtime/bin/genesis-outfit rig configs/outfit_rig.json workspace/wardrobe/pose workspace/wardrobe/wave.json
build/runtime/bin/genesis-check workspace/wardrobe/pose --sweep
build/runtime/bin/genesis-glb workspace/wardrobe/pose workspace/wardrobe/pose.glb
```

* `outfit-rig-v1` 採公尺、Z 向上、正面朝 −Y、右視相機位於 +X。links 順序要求父節點在前，ID 唯一。每個 profile 沿 axis 擠出若干環，reference 在正交平面的投影為局部 +X。rings 每列依序為高度、X 半徑、Y 半徑、Y 偏移、X 偏移、調色盤索引。origin 與 joint 的世界座標依靜止姿勢定義。旋轉採弧度，套用祖先及本關節變換。sockets 描述配件的父節點與起始位置。外部檔案可以改變連接關係、段數與形狀，不改模型權重。
* `outfit-asset-v1` 紀錄靜止網格與顏色各自的 SHA-256、頂點與面範圍、親子關係、角度、材質粗糙與金屬度、實際輸出檔摘要及 [驗收報告](CONTACT.md)。OBJ 為套用姿勢後的世界座標。GLB 保存分件、局部座標、關節樞紐、可編輯節點和線性頂點色。此模式不包含 glTF skin、骨骼權重及物理求解。任何檔案摘要是完整性檢查，沒有身分簽章。
* 對照用 Aster 14 個部件，加入肩肘關節外殼後 11,316 點、22,576 面。範例掃過 91 對、309 個姿勢探測，無穿透。左臂 0.65 rad 碰撞軀幹則拒絕。Blender 4.5.18 離線載入、保存再讀，核對節點、樞紐、顏色屬性、面數與所有世界座標，最大近鄰誤差 2.47×10⁻⁷ m 以內。測試檔 `tests/test_outfit_rig.py` 另改成未見的兩節試件、錯誤索引與受損顏色。剛體測試不能證明角色造型品質或骨架泛化。

## G3 觀察工具

```bash
build/runtime/bin/genesis-outfit render workspace/wardrobe/pose workspace/wardrobe/full.png --size 896 --yaw 25
build/runtime/bin/genesis-outfit render workspace/wardrobe/pose workspace/wardrobe/close.png --size 768 --pitch 0 --yaw -16 --height 1.43 --span .74 --dark --light-yaw 32
```

同一版資產可切換正交相機 yaw、pitch、中心高度及視野高（公尺），調光源的 yaw、pitch（角度）、曝光倍數、`--gray` 灰模、`--dark` 深色背景、`--alpha` 透明或 `--aa 1|2|3` 超採樣。上限 3072 像素且內部邊長不得超過 4096。C++ CPU 預覽以實際三角形光柵化、頂點法線、陰影貼圖、螢幕空間遮蔽與簡化著色輸出。背景接地陰影為工作室示意，沒有物理驗證。以保留資產雜湊、換光不動輪廓及換鏡頭改變投影為工程驗收。正式 M1 仍需量測材質、重打光、跨視角持久性與感知品質。

## W2　建立初始版本

模型依 [訓練與匯出](GARMENT_DATA.md) 準備。下例在專案根目錄執行，指定的新目錄不可已存在。推理、幾何處理、檢查、繪圖和匯出皆由 C++ 完成。

```bash
mkdir -p workspace/wardrobe
W=workspace/wardrobe/Aster
M=workspace/p3/v1/deploy
build/runtime/bin/genesis-outfit create "$M" "$W" --owner aster --prompt '穿藍色短袖洋裝、戴金色眼鏡與黑色帽子，加一條紅色腰帶與銀色手鐲。'
build/runtime/bin/genesis-outfit render "$W/r000000" "$W/front.png" --yaw 16 --pitch 3
build/runtime/bin/genesis-glb "$W/r000000" "$W/initial.glb"
.venv/bin/python scripts/verify_outfit.py "$M"
```

* `--prompt` 為中英文小型標記模型，條件輪廓流及距離場重建衣服。`state.json` 保留排除、不確定片段、款式、模型反推類別與請求是否一致。模型可能漏件、錯色或錯判。不保證自由提示詞完整理解。改用 `--spec plan.json` 可直接給 `{"format":"outfit-plan-v1","items":[{"kind":"dress","id":"outer","styles":["short_sleeve","midi"],"color":"#2f648e","pattern":"stripe","trim":"#ead4a3"},{"kind":"hat"}]}`。圖案可為 solid、stripe、check。未指 ID 預設使用種類，重複 ID 拒絕。可用 `--rig` 指定外部骨架、`--seed`、`--steps` 輪廓流步數和 `--refine` 0–12 輪精修，預設 17、20、8。參數依實驗預算選擇。
* 單張 `--front`、分開三張 `--front --side --back` 或 `--sheet` 三面圖遵守 [正交取景與對齊](GARMENT_DATA.md)。每張設計目前支援一件主要衣物，額外配件可以附 `--palette` 色票，程式保留可見像素統計與視角框。未看到的指定顏色或歧義色票會拒絕。依正面寬度保守調整部分配件尺寸，胸針另用投影定位。此為受控條件，未驗證任意照片的多物件分割。
* 學習造型目前限定 upper_garment、dress、skirt、pants、jumpsuit。靴子、下身衣物先於上身建立，將單件實際三角面產生的有號距離場作為下一件的擬合條件。對組合後整個人偶作 W1 審核。這個人偶和學習資料中的固定參照體型不同。不能以其通過率取代原體型測試。
* hat、glasses、bracelet、belt、brooch、bag、backpack、necklace、earrings、scarf、boots 屬可替換程序模板。顏色、位置、大小、骨架節點獨立。腰帶在註冊位置周圍 11 cm 以下至 3 cm 以上尋找窄處，記錄移動量。局部碰撞與物件漂浮是兩個檢查面向，通過前者不能證明後者。衣物表面顏色、滾邊與花紋同樣為程序性外觀。
* [原生測試紀錄](results_wearables/native-items.json) 含 11 種單件及上述中文組合，皆通過剛體網格檢查及獨立 CGAL 面交集檢查。另有 9 個應拒絕案例。原型開發時帽飾、背包、腰帶扣發生自交，胸針嵌入軀幹，寬袖誤導腰帶位置。依見證修正接縫、三角形支撐範圍及腰部選位後重測。這些已知案例用來回歸，未作外部泛化評分。

## ADR-W07　裝備意圖及修訂歷史

G2/G5、R01/R03/R08/R10。沿用上述 W 和 M，在剛建立的世界依序執行。新版本為 r000001 至 r000003，先轉頭，接著保留幾何換布色和圖案，再增加一枚胸針。

```bash
build/runtime/bin/genesis-outfit apply "$M" "$W" configs/outfit_pose.json
build/runtime/bin/genesis-outfit apply "$M" "$W" configs/outfit_color.json
build/runtime/bin/genesis-outfit apply "$M" "$W" configs/outfit_pin.json
build/runtime/bin/genesis-outfit verify "$W"
build/runtime/bin/genesis-outfit render "$W/r000003" "$W/edited.png" --dark --yaw 7 --pitch 4
build/runtime/bin/genesis-glb "$W/r000003" "$W/edited.glb"
.venv/bin/python scripts/verify_edits.py "$M"
```

所有意圖為 `outfit-intent-v1`，有 actor、event_id、expected_revision、op。ID 限 ASCII 字母、數字、底線或連字號。actor 為本地邏輯控制者，需等於 owner，無網路身分認證。支援下列操作，未知欄位拒絕。

| op | 其他欄位 | 契約 |
|---|---|---|
| pose | angles | 按關節 ID 修改角度，未指定沿用前版，檢查前後及整段關節路徑 |
| adjust | id、changes | 服裝可改 color、pattern、trim，配件可改 color、scale、offset_mm。配件偏移採靜止座標絕對偏移，調色不得改變幾何 |
| equip | item | 建立完整新件，其他件不重新生成 |
| unequip | id | 僅移除指定裝備，例如 `{"format":"outfit-intent-v1","actor":"aster","event_id":"unpin","expected_revision":3,"op":"unequip","id":"lapel"}` |
| replace | item（須含既存 id） | 在候選中原子替換同一物件，可改版型。若撞到既有配件則整次拒絕 |

每次操作鎖住世界目錄並核對已有修訂鏈、模型、目前檔案、重播及版本。保存靜止點、顏色和實際姿勢，檢查後由單次目錄 rename 發布，沒有可覆寫舊版的指令。`verify` 全查歷史摘要，無法抵抗有寫入權者整條重建。此為本機單角色裝備歷史，不包含一般世界的分支合併、多個作者或斷電耐受協議。換裝屬離散資產變更，未模擬穿脫過程。未接上自行決策的行為策略。

[實測](results_wearables/events.json) 轉頭 0.55 rad 的 303 次探測通過，眼鏡與帽子隨動。改格紋時 OBJ 摘要逐位元相同。兩個相同版本的競爭寫入只接受一個。11 個負例、2 類竄改均被拒絕。短袖洋裝測試前臂 −0.35 rad 在剛體衣袖模式發生 61 組相交面，取樣穿透下界 4.61 mm，拒絕整次變更。這是後續動態衣袖的固定失敗對照。
