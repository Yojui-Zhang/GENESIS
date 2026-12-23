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
