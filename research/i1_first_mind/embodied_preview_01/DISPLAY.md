# 看見這個個體所能知道的事 | Reading the preview

`look` 是「我現在看見什麼」；`map` 是「我在這一個世界記下什麼」。兩者可以不同。例如，剛出生時眼前已有地形，地圖卻應全是未知。拿起物件後，眼前的物件會消失，但記憶可能仍標著它，直到個體下一次正常觀察並決策。查看、暫停、存檔不會替它學習。

| 指令 | 讀法 |
|---|---|
| `status` | `owner` 是個體身分，`world_id` 是本世界。 `step` / `remaining` 是已用／剩餘的行動次數，`world_cost` 是本世界累計實付代價，三者不是同一個量。`holding=empty/1/2` 是手持物；`target_object` 及 `target_station` 是任務給定的目標。方向 N/E/S/W 是北／東／南／西。`paused` 是操作介面的暫停旗標，`terminal` 是世界已結束，只有 `success=1` 表示成功送達。 |
| `look` | 以身體為中心的真實 5×5 局部視野。上方是面朝方向，右方是身體右側。 `@` 標出中心，`?` 是看不見（不可當成空地），`#` 是可見的牆；如 `2:1:0` 依序表示地形 2、站點 1、沒有物件。ID 0 表示沒有該站點或物件，不表示看不見。 |
| `map` | 本世界私有 25×25 記憶格，不是真實世界的完整尺寸或全圖。從起點 (0,0) 量起，東為 +x、南為 +y。每列左到右由 x=-12 到 +12，三欄畫同一列：上次記下的地形、上次記下的地標、目前是否可見。 |
| `memory` | `lifetime_steps` 為一生中已確認的動作數；`lifetime_entries` 為實際成功走進格子的次數；`known_cells` 為本世界曾登記的格數（含牆，不含未知）。六行 `COST` 依「3 種地形 × 空手或持物」列出實際進入次數與最早記得的費用，並非總費用或平均。零樣本標示 `value=?`，不把導航器暫用的估計當成經驗。 |

**地圖三欄。** 第一欄 `?` 未記、`#` 牆、`0/1/2` 地形。第二欄 `?` 未記、`#` 牆、`.` 無地標、`S` 站點、`O` 物件、`B` 站點兼物件；圖後的 `LANDMARK` 行列出兩種實際記得的 ID。第三欄 `@` 是個體所在位置，`V` 是現在確實看得見的位置，`M` 是只留有記憶但現在看不到，`?` 是兩者皆無。前兩欄永遠只畫已存記憶：相同位置的第三欄即使是 `V` 或 `@`，前兩欄仍可標 `?` 或舊值。要找最新的內容請看 `look`。

**上一個動作。** `LAST action=none` 表示本世界還沒有已確認動作。其餘動作依序可讀為 `forward` 前進、`left/right` 左轉／右轉、`pick/drop` 拿起／放下、`stop` 停止。 `accepted=1` 僅表示收到合法回執，不代表動作已達成任務；看 `moved`、動作前後的手持物、實付費用及 `success` 判斷結果。這不是情緒、內心獨白或完整回憶錄。

## Read-only contract

The display accepts a started, settled `const gnle7::Individual&` from the preview. It has no world, evaluator, layout, law, seed, or answer-key handle. It does not invoke an action, install observations, update the learner or write a checkpoint. `look` reads the latest real body-local projection. `map` reads the actor’s own navigator bytes and uses only the current legal 5×5 visibility mask to tag positions in a **separate** column. `memory` reads the actor's own six conditions, never an unknown prior. All four functions return plain ASCII text without a final newline.

The settled actor's canonical `GI7\x01` export is exactly 2,697 bytes (birth / zero current-world steps) or 2,746 bytes (with last receipt). After the 47-byte header and 107-byte legal observation, an optional 49-byte own receipt precedes a length-prefixed 32-byte model (v1, arm 4), then a length-prefixed 2,503-byte v1 navigator. The latter is version/x/y plus 625 four-byte records `[wall+1, station, object, surface+1]` in row-major order. The display verifies schema, lengths, position, cell legality, own counts and end-of-input; different formats are not guessed. No absolute board or global snapshot is used. See [the actor format](../growth_09/INDIVIDUAL.md).
