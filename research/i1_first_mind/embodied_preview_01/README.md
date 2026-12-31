# GENESIS Embodied Individual Preview v0.1

**你決定何時讓時間前進，個體決定下一個動作。** 這是可在 Linux 終端操作的研究版：在一個有牆、物件、站點及不同地面成本的有限格狀世界裡，目標是把指定物件送到指定站點。目標由世界給定；你不是在遙控路線。

## 第一次使用

在解開的發行包目錄執行：

```sh
sha256sum -c MANIFEST.sha256
./START.sh
```

請使用與發行原生執行檔相容的 Linux；預編譯檔不保證在其他架構、系統或較舊的系統執行庫上可用。不需要 Python、GPU、模型權重、網路帳號或安裝另一個 AI 服務。啟動器預設把你自己的存檔放在 `$HOME/.genesis-embodied-preview-v0.1`；也可用 `./START.sh --workdir /完整/實體/專用目錄` 選擇其他位置。使用你自己的專用目錄，不要填共用目錄、符號連結或既有研究個體的資料夾。不會讀取 Genesis-01。

在程式內一行輸入一個指令，先觀察一個新個體：

```text
new
status
look
map
memory
resume
until pickup 128
pause
status
save Trail.gnle
exit
```

`new` 建立新個體與新世界，從暫停、無步數與無學得成本開始。保留尚未觀察的未知，並不是一開始就知道整張地圖。`until pickup 128` 只讓個體在剩餘步數內自行行動，最多 128 步；它不會把物件直接交到個體手上，也不保證每個新世界都成功。用 `status` 或動作回執確認是否真的撿到了目標。

再啟動一次 `./START.sh`，輸入：

```text
open Trail.gnle
status
look
memory
resume
run 128
pause
status
save After.gnle
exit
```

`open` 恢復**同一個體與同一世界**，包含當時手上物件、位置、方向、剩餘步數、已付成本與已保留的經驗。恢復後預設暫停；程式關閉期間不經過任何世界步數。用 `status` 區分任務成功與回合已終止；回合終止不等於成功。不要把此處的檔名輸入 Linux shell。

| 指令 | 能做什麼 |
|---|---|
| `new [SEED]` | 空白個體和新世界，可指定十進位無號整數以重現初始條件。不是載入既有個體。 |
| `status` | 看相對位置、手持狀態、成本、任務、期限與最後一次實際動作。 |
| `look` / `map` | 分別看身體當前的 5×5 局部觀察、個體自己曾記下的格子；不是世界全圖。行動剛結束時，記憶地圖可能仍比目前視野早一步。 |
| `memory` | 看不同地面、空手／持物的實際進入次數與學得成本。未知是未知，不把預估值當作經驗。 |
| `resume` / `pause` | 允許／暫停後續行動，本身不耗用步數，也不啟動背景循環。 |
| `step` / `run N` / `until pickup [N]` | 單步、有限步或遇到目標拾取即停止。只由個體選擇動作；回合總上限 128。 |
| `save NAME.gnle` / `open NAME.gnle` | 暫停並有至少一步完整回執後可存檔。只用工作目錄內的安全檔名；建議每個恢復點用不同名字。 |
| `exit` | 結束程式；想保留進度請先明確存檔。 |

**目前能證明的能力。** 個體依局部感知選路、行動後由實際移動成本更新有限記憶，持物狀態與經驗可跨程式重啟延續。成本記憶分六類，不是自然語言或一般知識。先前對照中，保留記憶使 16 個比較點中的 3 個改變下一步決策，未達預定的 4 個；故不宣稱記憶帶來普遍策略優勢。這不是成熟 First Mind 或 First Genesis，也不是主觀意識、無限成長或社會文化已形成的證據。存檔是工程狀態，不是意識證明。僅開啟自己信任的檔案；格式完整性檢查不是簽章或身分認證。

## English quickstart and source build

Start `./START.sh` from the extracted package. Enter `new` to create a fresh, paused individual and world. Inspect with `look`, `map` or `memory`; none of them advances time. Enter `resume`, then `step`, `run N` or `until pickup 128` to authorize bounded action. **You choose when it may act; the individual chooses the action.** The assigned goal is to carry an object to its target station. Picking it up is not the same as delivering it.

After at least one paid action, `pause` and `save Trail.gnle`. Relaunch in the same work directory, then `open Trail.gnle` to continue the very same owner and world. No progress accrues while closed. A checkpoint is a versioned joint file, not a seed replay, a language-model weight file, or a portable proof of identity. The six private terrain/hand cost records are finite; general skill superiority, consciousness, social behavior and open-ended development are not established. The prior decision-difference gate was **3/16, below the required 4/16**.

To rebuild from the packaged, unmodified sources on compatible Linux using a GNU C++17 compiler:

```sh
./src/embodied_preview_01/BUILD.sh "$PWD/genesis_individual-rebuilt"
mkdir -m 700 "$HOME/my-genesis-rebuild-saves"
./genesis_individual-rebuilt --workdir "$HOME/my-genesis-rebuild-saves"
```

The build script writes **only a new output file**, not the supplied tested binary. Rebuilds may differ by compiler or system. See [RELEASE_CONTENTS.md](RELEASE_CONTENTS.md) for release boundaries and evidence. The package includes no pre-trained individual and no test save to continue.
