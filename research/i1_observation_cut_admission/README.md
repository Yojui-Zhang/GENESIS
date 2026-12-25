# OC01 · I1/I4 跨後端觀測時間切點的准入判別

**靜態設計收件，未實跑。** 2026-12-25，公開 BASE `fcbde6610abfccebcaf9d721c39286f4e956f990`，本地及 GitHub 恢復點 `dot/backup-i1-20261225-1600` 同一 SHA；新獨立分支 `dot/i1-observation-cut-admission-01`。唯一決策：當兩後端使用同一 `decide`，能否在未核對其所接收位置之時點／資料齡前，把多個移動物件的行為、記憶差異歸因於學習或具身能力？依 AL-1.4 §5.7、§9.3、§9.4，先區分送達資訊、控制器、物理及事後裁判。不更動世界／模型／目標或任何 HOLD。

## 來源綁定及反例

以下三原件同 BASE，未改一行：

- [MuJoCo](../../genesis_lite/world/mujoco_backend.py#L77-L119)，SHA256 `c6305e916f2d991982e94ec2df4da35788ea58925f41b2eeecb905ea8e3e8d8e`。L77、80–89 建立深複製世界 w 與 MuJoCo 狀態；L90–109 每個子步中，L103 的本人位置讀當前 `d.qpos`、鄰居卻讀 `w.objects[].position`。所有 agent 提案之後才 L109 `mj_step`，L115 於整個 outer-step 結束才把新位置寫回 w。故當子步索引 >0，若動態鄰居已移動，鄰居仍是 outer-step 初值而本人位置已是當前子步入口。第一子步、單子步、未位移的鄰居不會因這一條而有錯配。
- [ArticulatedPhysics](../../genesis_lite/world/articulated.py#L107-L164)，SHA256 `e569e8346cd6112d02fd89783e02e0ace79873418e5c37a10993631e1f015bfa`。L107 讀本人及鄰居的 w.position；L139–142 先構造全部 BodyState，L143–160 接觸解算，L161–164 才更新位置。兩位置屬同一子步入口切點。兩後端均將**即將到來的子步終點**時標送給 `decide`（MuJoCo L94、Articulated L142）；Articulated 的共同前狀態不等於已驗「現在是終點」的真值，也不是跨後端物理 oracle。
- [共享控制器](../../genesis_lite/world/autonomy.py#L48-L69)，SHA256 `276231fab5e23c3b98411ff6e1bd1b03d83014d5097761ad7098d6d399d39c79`。L51 預定期限未到就沿用舊期望速度；到期、energy 足夠、非 idle 才看最近障礙。水平距離在 `(1e-5,.45)` 觸發 avoid、半速反方向及記錄附近障礙，否則依現有目標和 fear 控制。

**紙上反例（未呼叫任何函式）。** 假設某外步第二個子步入口本人在 (0,0,0)，同一合法鄰居的 outer-step 初值 (.44,0,0)、當前 (.46,0,0)。其餘兩臂完全相同：本次確實到期，seek 目標 (2,0,0)、energy=1、fear=0、speed=.5、interval=.25、arrival_radius=.2、唯一鄰居。按 L56–69 手算：

| controller 收到的 position／neighbor | 意圖 | desired X | 新增的記憶 |
|---|---|---:|---|
| 0／.44（較舊） | avoid | −.25 | nearby obstacle |
| 0／.46（同切點） | move | +.5 | 無 |

這只證明**兩個合法可見輸入**能讓同一規則改變意圖及寫入，不表示任一已跑世界真的到達此態，不代表實際速度、物理作用、後端準確率、錯誤頻率或整體實驗偏差。沒有固定回條、runtime、學習增益或 J2 證據。

## 重疊、反方與裁決

已核對 [GC01](https://github.com/Yojui-Zhang/GENESIS/blob/af7c8a3334bde9b941ee9e6877c7651399f05427/research/i3_decision_invalidation/README.md) 是目標改變後已緩存意圖失效；[EA01](https://github.com/Yojui-Zhang/GENESIS/blob/3baf233ab047db87f39299e47f007091ca121a8f/research/i3_path_cost_cut/README.md) 是路徑成本累積；[R4K](../../docs/R4K.md) 是遮擋身份信念，三者不同於本人／鄰居讀入時點。[tests/test_v8.py:L200–205](../../tests/test_v8.py#L200-L205) 單體 emotion/energy，[L280–282](../../tests/test_v8.py#L280-L282) 單球 MuJoCo，[L335–343](../../tests/test_v8.py#L335-L343) 直接提供固定鄰居座標，[L346 起](../../tests/test_v8.py#L346) 單體記憶回放；[memory-read 57d138b](https://github.com/Yojui-Zhang/GENESIS/tree/57d138b/research/i1_memory_read) 明列無其他個體。以上不能直接覆蓋本條件，不說整個 repo 未驗。

三 Dot（主控、技術反方、科學反方及實作核對協作）確認上述原碼順序；Gemini 獨立文字複審實際退出0，同意風險範圍應限於確有子步內到期、且不同時點的鄰居位移足以影響決策的比較。其警告的逐物件物理中途更新尚未由此原碼支持：MuJoCo 在所有 decide 後才 mj_step，故不把它當 confound。主任裁決：

- 未知資料齡而上述條件成立時，暫不准以兩後端行為／記憶差異證明認知或跨具身優勢。將來真正的成對對照需事前確認本人及鄰居的共同**量測**觀測時、快照／版本、決策到期與各位置資料齡；另可限定起始切點同步或靜止鄰居，建立同資訊對照，再依已有預登記與授權評估。條件不成立則本條理由不排除比較。
- 本案不是修補控制器、統一物理後端或授權新增世界作用的指令。源碼只支持准入限制與手算可能性；未證有可達實景、因果效果或安全性，不視作任何正式 bug 修復或 I1/I4 驗收。**本輪 runtime 0、實驗 0、無程式 patch、無 DB/VM/J2/訓練或新資料。** 不為展示此結論再設人工矩陣。
