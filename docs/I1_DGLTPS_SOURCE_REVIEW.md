# I1 候補新物理來源 DGLTPS v2｜SOURCE_ACCESS_HOLD（只來源，未判科學）

**現狀：官方metadata與來源授權有據，但實際公開原件下載拒絕，0B真資料收到，不能判定可辨識、共同表徵、資料品質或科學效益。** 只做來源資格，延續AL-1.4 §5.1比較相連物理觀測的有限共同表徵之依賴，不開已HOLD的A3/P1F、不救L07候選、不把物理來源名稱當新能力；沒有訓練器、沒有實驗或正式預測、沒有開任何一列或任何ZIP member。

## 官方來源、授權、檔案metadata

原作者 *Experimental dataset for system identification of a dual-phase gas–liquid transmembrane pressure system*, [Mendeley Data v2](https://data.mendeley.com/datasets/r92bsc5ksw/2)，DOI [10.17632/r92bsc5ksw.2](https://doi.org/10.17632/r92bsc5ksw.2)，2026-09-08，CC BY 4.0；Trung Dat Phan, Cong Toai Truong, Huu Nhan Nguyen, Hai Dang Ho, Huy Hung Nguyen, Jinpil Ha, Thandapani Marimuthu, Tan Tien Nguyen, Hee-Tae Jung, Van Tu Duong。所指關聯原作者資料論文 [DOI 10.1016/j.dib.2026.113269](https://doi.org/10.1016/j.dib.2026.113269)／[PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC13635002/)。公頁直接確認氣液兩相PTFE膜、不同水流率、獨立gas inlet pressure及water outlet pressure工業壓力轉換器，PLC同步1Hz；但尚無法從原資料核實stepper command與真壓力的欄單位、實際記錄順序、兩類輸入激勵獨立性或兩壓是否冗餘。不把描述上的兩路壓力名稱當成已證的兩個獨立測量通道，不把控制命令當作實測閥開度／流量或真干預。PMC頁CAPTCHA、DOI工具不可存取，未登入或繞過。只採原存儲庫及已公示的研究架構資料作候補。

已從同官方public-api固定v2的根資料夾 `https://data.mendeley.com/public-api/datasets/r92bsc5ksw/files?folder_id=root&version=2` 取得4件官方metadata；未限定folder的最初請求回JSON error400，增加公開文件定義的root參數後成功。以下SHA為**官方metadata宣告的預期完整源hash**，不是本機收到的實際原件hash：

| 官方v2 filename | 期望bytes | 官方SHA-256 |
|---|---:|---|
| 1_Low_Flowrate.zip | 188963 | `e4092706ff4f233597e95ba5644e1f02f15bf19224f660746dc83d9fffaaeabe` |
| 2_Medium_Flowrate.zip | 171976 | `9e5dbcd0f29f9fc828916559217e5da420674122984f796113de1712a7247c78` |
| 3_High_Flowrate.zip | 167198 | `d714a3abaa07555b35c5ae3cf7220925176302de766beb1346215a040b86dd0f` |
| README.txt | 2413 | `2f7f4d24521e74306b2013fac11f42872fde25fb1e85b9cd8c76a592f8ec9731` |
| 合計 | 530550 | 4件狀態均 COMPLETED |

完整成功獲取的官方v2 metadata JSON 2,879B，SHA `a04d09bb3138f5529508f6d412e2bfad069d105700765fff733a12b9a23fcdb3`。原metadata包含官方公開下載連結與檔案UUID。初個別檔下載使用官方給的低流量ZIP [原file_downloaded URL](https://data.mendeley.com/public-files/datasets/r92bsc5ksw/files/3edebdd6-c081-4cac-89fe-79f811745b5a/file_downloaded)，在普通無登入curl GET真回HTTP403、curl exit22；外層程序exit1 (0.08s、time maxRSS15,680KiB)。由fail-fast未逐個重試其他ZIP或README、**4件均0B實際源檔落地**。公頁本身可以純read，129,708B，SHA `eb3ae3c641dfb1b7907d7368c49bf0cd9121c9531d9c5eb951fd400d0e6cd399`，但其公開HTML的Download All是初始disabled的JS button、無可直接核實的download href；不能宣稱已嘗試互動按鈕或整個網站所有合法路徑均失效。未以猜測API、OAuth憑證、仿身份、破解CAPTCHA／cookie或替換來源繞阻。

官方metadata非資料實測、不將壓縮元件名字當實際source member名稱。根資料夾清單已可固定下載目標及預期hash，但**ZIP中央目錄未取得，尚未實核9成員名稱、結構、安全路徑、壓縮／解壓尺寸、實際行數、schema及真原件**；README亦未下載。任何後續源行分析必須先完成合法原件取得與實SHA、中央目錄安全驗，先凍exact run split與成員名再讀第一筆。外部授權CC BY4.0只代表可依條款使用公開資料，不代表已能繞過網站當前存取拒絕。

## 事前擬定、不可依資料內容改動的整run分割

原題候選依作者已公開設計：三種flow .45/.9/1.35 × 3 waveform family（sine/saw/multistep），預期9個獨立實驗run各約1200行；**尚未由ZIP或README實核**。在任何源實數及中央目錄對應之前先明定以下intended split（只以設計軸、不是真verified member manifest或已可用的資料集）：

| 已固定水流組 | sine | saw | multistep |
|---|---|---|---|
| low（1_Low_Flowrate.zip） | train／唯一許可source preflight | train／唯一許可source preflight | test，禁開 |
| medium（2_Medium_Flowrate.zip） | train，現階段禁開 | train，現階段禁開 | test，禁開 |
| high（3_High_Flowrate.zip） | test，禁開 | test，禁開 | test，禁開 |

訓練意向4個run、持出意向5個run；當前預定的source資格讀取只允low sine和low saw兩件train、其餘2train/5test全部保持未讀。若將來依法取得官方exact ZIP，必先檢查ZIP安全目錄是否確有此成員對應，再單獨commit exact member名/原檔CRC、byte尺寸和完整整run split；不得將現若干著者提及實驗當成已知可靠檔名或暗讀高flow/heldout。只有主控另明示准許，才開這兩件source preflight；不許模型擬合、讀其他train/test、調參、變分割、訓shared net或測持出。不因來源存取問題直接換資料集救分。

若有合法資料，再核來源欄的實際單位、time/tick真一致及缺測/飽和、stepper command與氣液兩真壓時序；計固定設計因果輸入rank、condition及兩壓是否為複製/代數同一label。這只是物理資料資格，若共線、無法證時序或實際樣本不足，原題停損；若清楚可用也僅再提可否證的有限共享表徵方案，需預登、雙審及主控正式批准，不聲稱因果定律、真控制、跨裝置遷移或First Mind。L07及所有舊HOLD保持。

資源：小來源取得預算僅2MiB、單CPU、總程式時間上限120s；單次實原件取得0.08s失敗、不借剩餘資源重試。只保管成功metadata、初錯metadata、公開HTML及首次HTTP403/time原始收據，共4件134,044B、源ZIP/README合0B。Git忽略私有source清冊SHA `4b6460c8ec6e1f34235a6a5b02224cdce60d957fa9b8530d72b66c12d8dddae8`，失敗原time SHA `e8299f60a90c7785d021153564bb3e05dbdef622ea23aa161bbd7e0a2eefa944`。未讀ZIP目錄、未讀1列、0模型／0實驗；**SOURCE_ACCESS_HOLD而非科學NO-GO**。任何再取原件須為正常公開官方路徑及主控決定，未取得不啟下一題。

## 後續正版公開Download All成功，精確split先封（來源前置已完成，仍無訓練授權）

上方SOURCE_ACCESS_HOLD是當時個別file URL之真403歷史，原件不改。主控在正常公開網站的JS介面看到、實際成功點擊原生[Download All v2](https://data.mendeley.com/public-api/zip/r92bsc5ksw/download/2)，未登入或處理CAPTCHA；獲其明示批准後，本機僅一次同一已證正式連結GET成功 (2.92s/time maxRSS14,824KiB)，outer ZIP 529,843B，兩不同正常環境所得外層完整SHA相同 `4de1ae9b344b69e7a6b52efbf006c9c9ed95ab1b4747f3d22a152dc1bf011f36`。這是官方正常下載入口，不是重試推測、偽標頭或繞過個別file 403。外層實際有固定正常包裝目錄 `Experimental dataset for system identification of/`，首次預期無prefix的中央目錄檢查在讀之前停；其後從中央目錄明核正常固定prefix，不需更動原ZIP或任何讀值。逐4內檔原尺寸、真CRC及完整SHA均等於上方官方metadata，外與內皆保留。對外ZIP4件及內三ZIP各3成員檢查相對path無父層/絕對/反斜線、無同名／加密／symlink，逐檔size受控。九個內部XLSX實際檔名為三各自具名資料夾內的 `Multi_step.xlsx`、`Sawtooth.xlsx`、`Sine_wave.xlsx`。9成員中央目錄真原件1,539B SHA `4e6b3c1995a20013b6597395ff0e89228d8e310f6fdf865891444bf8631a2c9b`。

**先凍exact整run split**： [I1_DGLTPS_SOURCE_SPLIT.json](I1_DGLTPS_SOURCE_SPLIT.json)獨立commit `469e1d458469dda9c55cd73d51ef3f298750f6e7` SHA `ad03a002ba84258b02301a431db295cb42e7dced2a568d4e6a755498679d3ab6`，含官方內4檔SHA、真九個member byte/CRC/路徑、精確4train/5test；在該commit前真9個XLSX全部未解/未讀。固定沿最初intended split，low/medium的sine/saw共四train、高全三＋低中Multi_step五test。其後只按主控許可開原README及low `Sawtooth.xlsx` `Sine_wave.xlsx` 兩個指定train成員；餘兩medium train及五test**七件XLSX一律未open/未解/未讀**，未將其當調參dev。

原README SHA `2f7f4d24521e74306b2013fac11f42872fde25fb1e85b9cd8c76a592f8ec9731`，明確說1Hz、三種baseline泵設定0.45/0.9/1.35 L/h、兩stepper命令百分比（100%=6,400 pulses/一圈，非實測閥位/流量）、兩實測壓力transmitter PT1氣側上游及PT2液側下游（bar gauge，量程驗標0..3.5bar、作者殘差不確定性<0.5%FS）。作者寫13-bit整數reg但又列0..27648工業映射，後者非13-bit字的可能全域，不能據此偷偷設定更精確ADC真格/解析度；壓力已由作者轉成工程單位，不當真未測物理值。兩壓為同步PLC讀，README不提供足以核實同tick u/y先後或實際stepper到位延遲的時序證據，不把同步data列的控制命令當事先精確干預。未用表格內任意sheet名稱（例如Sine實sheet內部命名）當模型環境的phase/先驗。

### 實源差異如實留存（不裁末筆）

| 已合法開列的兩個low training XLSX | 來源原件 bytes／SHA | 真有值header、行數／Time_s |
|---|---|---|
| 1_Low_Flowrate/Sawtooth.xlsx | 71477／`592bb3224b84d8037f2db94f7786215a48cdbb6431c5533f1ec8e0da1adf7501` | 五欄、1201真數值列，0..1200每1s |
| 1_Low_Flowrate/Sine_wave.xlsx | 73748／`14d4f9642aed2d5881e151aa438f778af1efc976d15184e68a6b5fc308d8aaa8` | 五欄、1201真數值列，0..1200每1s |

五欄為原 `Time (s)`, `Pos_Gas (%)`, `Pos_Water (%)`, `Gas_Pressure (bar)`, `Water_Pressure (bar)`。兩者都只有一sheet；無非有限值、缺欄／重複時間、公式／macro或external link。既有本機Python與專案venv均無openpyxl，**純stdlib安全ZIP/XML parser**處理這兩個原件，限定小內部成員與總展開2MiB、先檢路徑與無DTD/entity、禁止formula和外連，不安裝軟體、未執行不可信內容。兩份真XLSX原始檔完整私存，兩個train合法取得合2402實數列，times均1s單調且各唯一；u全部0..100，真壓數值均在0..3.5bar已說明校準範圍。

**README與原數據真差異**：文件稱各1200資料列、t0..1199；兩實檔均1201、t0..1200，真1200值存在且不刪尾，不灌造共10,800或10,809全資料列總數。另文件第三波形名 `Ascending_ramp.xlsx`，官方實際中央目錄名 `Multi_step.xlsx`；本split以實檔名固定持出，不從持出行推測是否實為ascending ramp或multistep。若後續真准開正式train/test，每run真實行數、初末ticks、合法窗口與暖身/尾成熟須據事前公開時序規則按實資料全留、不以README把合法行裁到1200。本輪不查其餘七件去補文件差異。

### 有限可辨識資格（不擬合、不選模型或目標）

只以兩合法源run的本地兩輸入u（%）及兩實壓y（bar）做有限代數rank/condition診斷：all paired rows同時、中心化SVD（秩容差 eps*max(N,d)*最大奇異值），**非以future target選inputs／擬合物理或預測模型**，其數字只說本觀察場的非冗餘。兩資料各1201行，不是假獨立自然1201次實驗；兩run形態不同。以下數字無任何持出標籤：

| 指標 | Sawtooth low | Sine low |
|---|---:|---:|
| 兩u centered rank | 2/2 | 2/2 |
| 兩u corr | −.00844342 | +.02984744 |
| 兩u centered condition（原%刻度） | 2.398960 | 2.501140 |
| gas/water真壓同值列 | 0 | 0 |
| 兩y centered rank | 2/2 | 2/2 |
| 兩y corr | .08487121 | .21502267 |
| 兩y centered condition | 3.213426 | 4.366401 |
| 兩y最弱正交axis RMS bar（s_min / √N） | .09665266 | .09759966 |
| causal input Hankel [1,u_g(k−1)/100,u_w(k−1)/100,u_g(k−2)/100,u_w(k−2)/100] | 1199×5 rank5, cond263.570645 | 1199×5 rank5, cond95.014518 |
| causal Hankel 四u欄各自中心及尺度化（僅資格診斷） | rank4 cond50.876052 | rank4 cond8.072244 |
| causal設計加兩壓各兩過去lag/3.5 | 1199×9 rank9, cond649.375923 | 1199×9 rank9, cond147.382706 |
| 全run合法已達壓力範圍gas／water bar | .7230084..1.711547／.8431142..1.407564 | .5343837..1.695565／.8491274..1.490483 |

兩個嚴格過去input設計不跨run地堆疊2398×5 rank5、cond115.605994；不是full excitation或因果唯一可辨證明。近lag時間關聯明顯（特別saw的cond263/649），不可用rank=full偷宣稱良好conditioning，更高order未知。兩個真壓在這兩run並非相同、固定比例或精確仿射同一列（中心rank2，相關低），且在**假定作者校準量程3.5bar等於FS**的條件下，作者0.5%FS為.0175bar，兩壓最弱axis實變化約.097bar，超該估計量級。仍不是兩個sensor誤差統計獨立或壓力來源因果獨立的證明；沒有額外真精密獨立校準、同時擾動counterfactual。合法有限前置支持兩非冗餘時序目標的共享/獨立表示之後續可否證比較，不是說共享一定優、不把兩物理輸入的相異性稱為已辨全部動力學。未有模型參數、真target score、軌跡分桶調參或選rate；下一預登任何forecast必避同tick內命令/量測先後的不確定性，**最低保守可用以嚴格過去u/y，從當時合法資訊先封未來觀測**；依據若要使用同tick實u需另證順序。不能宣稱主動控制能力或外部施力。

### 保管、准入限界

真官方正常download 2.92s；兩限定low XML初覽與源數值資格各.16s（maxRSS35,432/38,284KiB，前置程序，不是train）。初始個檔403及metadata失敗仍保留；只先讀學術public metadata、不索求登入。不因工具互動自然時鐘而稱整段wall≤120s；正常程序在源預算內。真源所有4內件、outer與已固定split；私當前18件1,353,010B（不含本清冊），≤2MiB，最終清冊 SHA `0582fb037e628da6d2f416a5340ca9f7a616b9b89d897cbb3fc82105a1fa162b`，保留舊403清冊 `4b6460c8...`；原兩低XLSX真SHA如上，來源header receipt734B SHA `ce135e32fd2bda460be7d1be1523cde47e07f1705ec59b4f8197799a930d7886`，資格診斷7,892B SHA `a5fa7b4e13701bbdb72e718cf1689665612ed188f20e54221a6de61e642c82fc`。源ZIP與低檔原始碼、metadata/diagnostics皆Git忽略，公開只允來源及資格數字，不推原rows。嚴格兩allowed members已opened、其餘2train+5test members 0open，無訓無test、0模型fit、0真因果干預或預測成績。

**現階段結果：SOURCE_PREFLIGHT_AVAILABLE_WITH_DOCUMENTED_DISCREPANCIES。** 403時點已由原正規Download All得到同官方hash真正解除，本低兩來源無空欄、上述有限兩路非退化/秩資格成立；README時界/第三波形與同tick排序/近共線風險明列。可由雙獨立審查及主控另裁是否用相連真兩輸入/兩壓的狹義共享/獨立表徵對照，**本收據不授實作、訓練、開剩餘train或持出**，不判共享優勢、因果學習、主動控制、跨設備、正式First Mind/Genesis。V02只工程、L07方法HOLD、全部原停止點維持，不反覆開新相近資料救分。
