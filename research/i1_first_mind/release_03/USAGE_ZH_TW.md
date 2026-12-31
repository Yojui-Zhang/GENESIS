# GENESIS v0.3 個體研究預覽：繁體中文使用指南

Linux x86_64，解壓後另建獨立空白工作目錄。在該目錄使用解壓包內 launch.sh 的完整路徑；不要在既有 Genesis-01 或其他真實個體的資料目錄執行。每行輸入 TSV 指令，下列「<TAB>」請使用實際 Tab，不是字串。逐筆讀取原生 JSONL 至 result。指令 accepted 不等同功能成功，須核對實際 step_receipt。

## 建立、教學與保留資源
依序輸入：
```
create<TAB>A<TAB>my-origin<TAB>X<TAB>Y<TAB>Z
teach<TAB>回想我的實際學習紀錄<TAB>RECALL
teach<TAB>說明我現在的實際理由<TAB>EXPLAIN
resume
grant
pause<TAB>my-paused-1
save<TAB>mind.bridge
exit
```
這是明確建立兩個映射、授權一份尚未使用的學習資源並保存；不代表個體已學會通用語言。重新啟動程式，在同一工作目錄：
```
open<TAB>mind.bridge<TAB>A<TAB>my-fresh-1
inspect
resume
submit<TAB>顯示我的目前狀態
run<TAB>1
```
只有實際回條 action=TEACH 且帶有 question_id 才可答覆：
```
answer<TAB>實際問題ID<TAB>STATUS
submit<TAB>顯示我的目前狀態
run<TAB>1
```
若三個位置已滿，不會額外發出不可接納的付費詢問，資源可保持未用；若有待答詢問，不可使用其他新直接教學占用最後位置。可用 decline<TAB>實際問題ID 拒答，不退款。暫停會令未答詢問失效，同樣不退款。這些合法狀態可依法保存，恢復後不自動運行。

## 有限組合與第二次保存
需有三個互異合法映射、原有已實際付費且匹配答案、空待辦/無待答詢問，方能使用有限組合研究功能：
```
demonstrate<TAB>X<TAB>Y<TAB>顯示我的目前狀態<TAB>回想我的實際學習紀錄
demonstrate<TAB>X<TAB>Z<TAB>顯示我的目前狀態<TAB>說明我現在的實際理由
pause<TAB>my-paused-2
save<TAB>mind.bridge
exit
```
再次以新程序開啟同一合法最新檔案：
```
open<TAB>mind.bridge<TAB>A<TAB>my-fresh-2
inspect
resume
propose<TAB>Y<TAB>Z
```
只在實際回傳 current 合法 proposal_id 時，以 confirm<TAB>實際提案ID 明確授權執行。觀察兩次真實步驟的 functional.status 及 detail。可用 recall<TAB>A<TAB>1 或 explain<TAB>A 檢視有限自身證據，不製造工作或新知識。
 
## 注意事項
舊提案及舊詢問不能再次使用。每個 epoch 使用新的合法標識。無合法活動時 idle 不增加時間；未知需求可保留，不猜測運行。請勿利用重新建立來繞過能力、資源和活動限制。若 checkpoint 讀取失敗先保留原始檔，不覆寫。未自動遷移 Genesis-01。這不是長時間無限制執行環境；目前個體的固定研究容量尚未解除。實際執行示範與量測請見 RESULT.md。
