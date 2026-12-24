# VC01｜兩個各自原子的父版實例，不等於一次原子的研究切點

**預登記，僅公開工程反例，待主控審查。** `dot/i1-version-cut-atomicity-01` 自已公開 SM01 `f152c156ce8c2255c0d1fb2f4fa224186311afde`（待審研究依賴），正式基準 `37b04104a304abda0ef4ebd98a24772c01695122`；`native/world/delayed_residual.hpp` SHA-256 `097eb0362af24212a179b523d90bab61737128967f8f38746d559e6c9d40ceff` 在兩者相同。與另一兄弟分支的父版歸屬、舊/新預測與跨版重報矩陣不重題，只驗「若未來調用端把兩次呼叫視為同一原子切點，失敗是否真能回退」。現有 `tests/timed_residual.cpp` 已驗單實例先學後遇非法 origin 的原子回退；本題不重跑。header 中 `advance_impl` 複製 **單個** `*this`，成功才以 `*this=next` 提交，但兩實例未有共同交易語意。目前真用端只有研究測試及喚醒成本；無正式 client 需改，本題不新增 router、持久交易、正式 Runtime、世界、權限、權重、資料或持出。

**固定唯一反例及續行正控**：兩個原樣 `DelayedResidual`（H=2）單獨狀態，均從全局 tick 0 開始；cut=10×tick，所有 origin 16特徵首項1其餘0，offset=0。
- t0：舊父合法 origin anchor=1/8，available_by=0，target=[11,20]，發出 1/8；新父 idle。t1：舊父 idle；新父合法 origin anchor=5/8，available_by=10，target=[21,30]，發出 5/8。
- t2：先對舊父送合法真標記（僅合成）value=3/8、target_tick=2、bounds=[17,18], available_by=19，無新 origin。應 `Applied`，`scored_prediction=1/8`、learned=1。隨後同邏輯切點 new t2 收到**非法** origin anchor=−1、available_by=20、target=[31,40]，無 reading；應 `domain_error`，learned=0。若 caller 把兩次呼叫整體當作「一起提交或一起拒絕」，收到拒絕後不知是否應重送；本例的舊父已提交並進位，新父未進位。以原相同 t2、cut=20、reading 再送舊父，須 `invalid_argument`（inconsistent clock/out-of-sequence），不二次更新，不視為安全的共同回滾。此為確定順序的記憶體內兩次函式呼叫，不是假定已有正式 transaction API。
- 恢復**正控**不是自動重試協議：試件自身知道 old 已完成且保留舊分，因此單獨更正、重送 new t2 的 anchor=5/8，應 `NoOrigin`、預測5/8、learned=0；old 不再重送。t3：舊父 idle，`NoOrigin`、仍learned=1；新父送其 t1 的 value=1/2、bounds=[26,26], available_by=27、無 origin，必 `Applied`、`scored_prediction=5/8`、learned=1。這顯示雙方局部可各自續接，不聲稱 caller 失去收據也可恢復。無世界或真資料、無實際網路/進程崩潰。
- 一個受控序列及其明示恢復，分母=1 情境，兩個不同時間的合法回報、一次故意非法 origin、一次故意重送；不與兄弟分支合算或宣稱獨立訓練種子。逐事件輸出 feedback/exception、預測與原分、兩邊 learned 計數。若有任一期待不符立即保存、停止、不改 header、數值、門檻或增加案例。單 CPU 90 s、暫存 8 MiB（編譯及執行共用）、一次主跑；只公開最小 C++ source、精確 stdout 與本紀錄。無 GPU/二機/外部資料。若成立，只說未來多版 caller 必先證明自身切點承諾與故障語意（可分開結果或有經驗證協調）；不造通用 router，亦不把本題判成 I1 或全系統原子性驗收。

## VC01 結果｜共同切點不可從局部 atomic 推論

預登 `50c87cebc60863f487ba6e62600e021591f20b8b`，程式凍結 `e2ff2c20737e25b5e5cfc59c08b6b6229ba69a12`。一次原生運行 exit 0，[全部事件原生 stdout](VC01.txt)：

|階段（1 個情境，非獨立樣本）|舊/新 learned|結果|
|---|---:|---|
|t0/t1 原發|0/0|舊發1/8、新發5/8|
|t2 舊到期|1/0|Applied，原發分1/8|
|t2 新非法 anchor|1/0|domain_error；沒有把舊更新一起取消|
|t2 重送舊|1/0|invalid_argument，無重複學習，非回到切點前|
|t2 僅更正新|1/0|新正常發5/8|
|t3 舊 idle、新到期|1/1|舊 NoOrigin、新 Applied，原發分5/8|

**結論**：按兩版分開呼叫時，局部原子成功不蘊含雙物件原子性；不可將整拍外部失敗一律描述成「本拍沒有學」。這不是現有單實例保證失效，也不證正式 World 已有此缺陷。正控只在 caller 仍知道第一呼叫已成功且保留舊分的情況下成立；沒有進程崩潰、未知結果、並發、持久性、任意異常、真同時切換或實際調用端。未做另一分支的跨實例去重負例。**判斷到此停止**：未來若有真跨版 caller 且承諾同拍共同原子性，須另有最小整合測試；若契約允許部分成果，須如實分列其收據及安全重入前提。現在沒有實際 client，不改元件或建通用協調器。與 SM01 歷史歸屬和相鄰 VR01 研究皆未被此例升級到正式 I1 或解除 HOLD。

重現（GCC 9.4.0，空閒單核7可替換）：

```sh
dir=$(mktemp -d)
export dir
(ulimit -f 8192; ulimit -t 90; export TMPDIR="$dir"; timeout 90 taskset -c 7 bash -c 'g++ -std=c++17 -O2 -Wall -Wextra -Werror -Inative/world research/i1_version_cut_atomicity/check.cpp -o "$dir/check" && "$dir/check"') > "$dir/result.txt"
sha256sum "$dir/result.txt"
```

此次0.85 s wall（user 0.78、system 0.07）、RSS 121564 KiB，暫存32653 B（執行檔32136、stdout461、計時56）；輸出 SHA-256 `0bfc3c411e6c692e15166bcfbae9c1c216cb66d0ce794bfe0bb1f11d831e117c`。原header SHA逐位一致，執行的唯一情境中兩合法回報、一次非法輸入拒絕及一次被拒重送全收。只推 source、stdout、本紀錄；未開資料、World、Runtime 或 GPU/二機。
