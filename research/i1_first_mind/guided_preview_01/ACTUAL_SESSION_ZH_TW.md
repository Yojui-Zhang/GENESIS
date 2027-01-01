# 真實驗收操作截錄：個體「晨光」

以下紀錄來自唯一正式驗收中同一名空白研究個體的實際 CLI 操作，非重新展示或腳本預填答案。僅摘錄實際指令、狀態、回條及已核對數字；省略驗收用世界碼、身份識別碼和未摘錄的原始行。發行包沒有測試世界或個體資料。你的新生個體可能遇到不同位置或失敗。

## 第一次活著探索並取得搬運技能

```text
> explore
STATUS OK EXPLORED
> guide
STATUS OK GUIDED
> skills
SKILL frozen=1 hand_records=3 nodes=4 guided_object=1
STATUS OK READ_ONLY
```

晨光自身實際探索 31 步（成本 71），再經使用者明確授權，引導搬運物件 1，實付 18 步（成本 42）。累計 49 步、成本 113。個體不是預設已會搬運；三筆手部實際經驗及四個技能節點已保存。之後正常 `pause`、`save`、`quit`，同一個體由新程序 `open 晨光` 恢復。

## 明示教導本人兩個已知地點

當事實上可指認的位置出現後，獨立操作員選擇如下名稱及教學次序：

```text
> places
PLACE P1 x=1 y=-4
PLACE P2 x=2 y=-4
> teach P2 聽雨臺
STATUS OK TAUGHT
> teach P1 望月亭
STATUS OK TAUGHT
> skills
SKILL frozen=1 hand_records=3 nodes=4 guided_object=1
STATUS OK READ_ONLY
```

命名沒有花費物理步數，也沒有更改舊技能。保存、退出，再用新程序開啟。起始仍是第 49 步、成本 113。

## 第一項正式工作：同一物件到望月亭

```text
> resume
> deliver 2 望月亭
STATUS OK AUTHORIZED
> run
[中間實際 TRACE 省略]
TRACE step=75 action=4 cost=1 total=185 pick=0 drop=2 move=0 fx=1 fy=-4
RESULT DONE
STATUS OK DONE
```

個體自行使用地點記憶及舊技能，27 步、成本 72，真實把物件 2 放到望月亭 `(1,-4)`，手空，累計 76 步/成本 185。另一次原樣要求只作已達標確認，零動作、零費、原有完成紀錄不變。正常保存退出。

## 第二項正式工作：原本同一物件到聽雨臺

新程序開啟「晨光」後，仍是在第一項工作真正改變的世界，已用 76 步、成本 185，沒有重新教導。第二項工作起始檔與第一項保存檔逐位元組相同。

```text
> open 晨光
STATUS OK OPENED
> resume
> deliver 2 聽雨臺
STATUS OK AUTHORIZED
> run
[中間實際 TRACE 省略]
TRACE step=80 action=4 cost=1 total=191 pick=0 drop=2 move=0 fx=2 fy=-4
RESULT DONE
STATUS OK DONE
```

這次只有 5 步、成本 6，物件 2 從第一終點望月亭搬到另一位置聽雨臺 `(2,-4)`。終點手空、累計 81/128 步、成本 191；物件 1 保留之前真實結果。不是從同一個較早快照分叉去另個地點，而是同一生命連續兩項工作。完整驗收與限制見研究結果（GitHub 獨立研究分支）。
