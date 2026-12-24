# K01 小build與不相交人工收件（待雙末審，未授正式）

雙碼審及主控批准後，原 `ff8ea9bcfcaa5a08660f3a1af6f29e4f4c6f54ba` 無變更、原main `082cc9a40a69381435ff03465201f0bf06983d29`。先驗[原凍檔及人工計畫](I2_K01_FINGERONE_ENGINEERING_PLAN.md) 與四原source bytes、3原native header、2固定JSON、3新code檔的全部SHA相符。僅一次小build及一次A01–A08人工；正式20個未開、無正式replay、無GP/World/mesh/xacro偵測或硬體。這不是正式K01科學收據。

- `g++ -std=c++17 -O2 -ffp-contract=off -Wall -Wextra ... tests/k01_fingerone_kinematics.cpp -ljsoncpp`，唯一一次，exit0，1.19s wall、158,256KiB `/usr/bin/time -v` 報告max RSS（最大程序非全樹），無compiler stdout/err。native 37,656B，SHA `abc781476d22286d125f37346407a281326fa3009511acb3cf6ad849fd255060`。單CPU1、30s、256MiB AS、每檔1MiB。
- 唯一 `python3 -B tests/test_k01_fingerone_kinematics.py --binary ... --out ...` exit0、.15s wall、19,352KiB max RSS、3 native + 2 policy（5真獨立PID，無timeout），3外guard拒0native。全部8/8。人工施工收據SHA `c05e97d51750f64fb96cca1375a066141371fcf50de466d629f5bff7c91583f4`，完整8個IDs與故障層於任何native/policy前檢；人工summary SHA `81a657b2832ce1c2d0dd6d16d25017d33abaf660c4b5b797b1ab93e9b5a04f00`。人工0官方source開啟、0正式rows。

| 異根 | 真實結果 |
|---|---|
| A01 | 6 frames，最大位置差3.46945e-18m、旋轉差0；正交/det誤差0 |
| A02 | 6 frames，最大位置差2.77556e-17m、旋轉差6.12323e-17；正交/det誤差0 |
| A03 | 真native exit1，無合法stdout pose |
| A04 | source_identity guard拒，0 native |
| A05 | unit_tag guard拒，0 native |
| A06 | chain_binding guard拒，0 native |
| A07 | 真policy exit0、域外UNKNOWN（非無解） |
| A08 | 真policy exit1、未授欄位、無合法stdout |

每個input、stdout、stderr、獨立score/child custody、施工/summary、原命令/時間/exit、本binary均逐byte複本封存；原 `/tmp/genesis-k01-eng-jVV8HTLu` 保留未刪，專案 Git-ignore `runs/k01-engineering/ff8ea9b-build-artificial/` 模式0700／檔0600（binary0700）。44檔共49,863B；新增私人manifest 5,548B SHA `f9931fbc9ee0fee714da0bf25542ca0c7cc52b2eb5932265f526f209e8a76eb5`；含清冊55,411B。每檔與總8MiB門皆滿足。未另跑案例或編譯、沒有改凍程式/原kernel/模型，原各HOLD無變。

## 後續唯一正式命令（目前禁止執行）

須末雙審確認本binary與原件、再得主控明確批准。每輪1CPU/10s/256MiB AS/1MiB per-file/8MiB；新私有工作目錄及原始stdout/stderr/time分開。下列僅紀錄實際凍腳本入口（不自授）；若任一硬門未過保存全部原件停止，不修、不補、不調；僅第一輪全部完整才唯一同版重播：

```sh
BIN="$PWD/runs/k01-engineering/ff8ea9b-build-artificial/native"
S="$PWD/runs/public-research-sources/fingerone-k01-a1dfd635"
# T supplied only by a separately authorised formal run, fresh private directory.
(ulimit -v 262144 -f 1024; taskset -c 1 env PYTHONDONTWRITEBYTECODE=1 \
 /usr/bin/time -v -o "$T/main.time" timeout 10s python3 -B scripts/k01_fingerone_study.py \
 --binary "$BIN" --binary-sha abc781476d22286d125f37346407a281326fa3009511acb3cf6ad849fd255060 \
 --source-dir "$S" --out "$T/main" >"$T/main.out" 2>"$T/main.err")
```

正式固定8F6D6O，48真frame及預期17子程序；必獨立核O06精確rest point由F01合法native tip支持但仍UNKNOWN proof-scope，亦不可把理想二解當量尺、通用IK或具身動力研究。
