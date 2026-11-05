# Replication 排查

> 後續更新：本報告記錄舊 panel 嘅狀態。新 ML 檔案已搵到並接入之前缺少嘅 features，獨立 `ml_osbap` 路線已有實際模型結果。見 [新資料更新](ml_osbap_update.md)。舊 panel 嘅 10 個空欄唔再代表新路線嘅資料狀態。

核對日期：2026-11-05。核對基準：首次上載 GitHub 嘅 `5a70834`，以及本地實際 Parquet／run status。本次只新增診斷與方法簡報，冇調參去改寫歷史模型表現。

## 目前最大問題

**現有 exploratory ETL 同 strict paper estimator 之間，仲未完成一個定義、時點、單位都有核實嘅完整 29-characteristic panel。** 呢個同時包含未完成嘅 feature engineering、資料來源差異，以及缺少部分資料。唔係再加 RAM／cores 就會解決。

原來將問題概括為「缺 ICE／日期唔齊」唔夠準確。日期、回報、duration 同 spread 都有現成資料或替代欄位。真正問題係佢哋唔一定等同原論文要求，而且 code 仲未把可修正、可重新建構嘅部分逐個完成。

## 今次實際重跑咗乜

| 檢查 | 觀察 | 能夠證明乜 |
|---|---|---|
| 現有環境跑 `python -m unittest discover -v` | 37 tests，全部通過 | 指定嘅程式邏輯／數值例子通過檢查，唔代表原論文數值已重現 |
| 預設 `run.py --stage all` | exit 1，`Paper data contract not satisfied` | 停喺 canonical input 檢查，未開始 strict 真實數據 ALS |
| 新增 `audit_replication.py` 掃描既有 Parquet | 逐欄 finite counts、canonical 缺口與 alternative 欄位分開記錄 | 避免把 placeholder 全空誤解成原始資料完全不存在 |
| 對照原論文與本地作者 MATLAB | 核對 metrics、rolling benchmarks、portfolio exhibits | 確認實作範圍，並記錄未完成部分 |

`data/paper_input.parquet` 及經核實嘅 `data/paper_factors.parquet` 目前不存在。程式冇自動從 raw ETL 建構 strict canonical input。現時 strict runner 實際係「接收已準備好資料嘅 estimator」，未係從原始 WRDS 一路自動完成論文嘅 pipeline。

## 資料真係冇，定係 code 仲未完成？

以下數字來自今次直接讀 Parquet，完整輸出見 [replication_audit.json](replication_audit.json)。有值只代表有有限數字，唔代表其定義已經正確。

| OSBAP + 本地 issuer panel | 有限值 bond-months | 判斷 |
|---|---:|---|
| 全部列 | 1,347,263 | 2002-08 至 2020-12 |
| `credit_excess_return_osbap` | 1,347,220 | 已有 OSBAP `ret_vw − tret`，唔係完全冇 return |
| `duration_proxy` | 1,293,065 | 已有替代 duration，唔可直接宣稱 ICE spread duration |
| `spread_proxy` | 1,293,065 | 已有替代 spread，唔可直接宣稱 OAS |
| `rating_band_only` | 1,347,263 | 只有 IG/HY band，唔係完整 1–22 numerical rating |
| `book_leverage_no_minority_proxy` | 1,075,414 | 部分 accounting inputs 已經有，minority-interest 定義仲要核實 |
| `market_leverage_no_minority_proxy` | 1,071,893 | 同上 |
| `naive_distance_to_default_proxy` | 1,095,104 | 目前係簡化公式，未核實等同指定 D2D |
| `value_at_risk_proxy` | 620,719 | 已有 rolling 計算，return definition／window／形成時點仍要核實 |
| 29 個 canonical characteristics 同時完整 | **0** | 10 個 canonical 欄位刻意留空，strict complete-case 一定無法通過 |

全空嗰 10 個 canonical 欄位：duration、spread、rating、momentum_rating、book_leverage、market_leverage、distance_to_default、spread_to_d2d、value_at_risk、vix_beta。

本地 repaired TRACE panel 另有 1,756,052 列，但 canonical age、face value 都全空，總共 12 個欄位全空。呢啲係舊 local 路線嘅欄位狀態；OSBAP 路線已經補返 age 同 face value。

**零 complete-case 唔等於零有用資料，亦唔等於一定要買返全部數據。** 一部分缺口可以用現有欄位重新計算；另一部分需要其他來源，或者接受並清楚命名為 TRACE 方法 replication。

## 逐類修復優先次序

| 優先 | 問題 | 下一步可執行工作 | 需要額外原始資料？ |
|---|---|---|---|
| P0 | Strict input 冇建構路徑 | 建立 canonical builder，逐個記錄 source、formula、units、availability 和 profile | 唔應靠手動把 metadata flags 改成 true |
| P0 | Rating 只有兩個 band | 尋找本地／WRDS FISD／供應商歷史評級，做 date-valid rating join | 大概需要額外 rating history；先檢查存取權限 |
| P0 | OAS／spread duration 與替代 analytics 有差別 | 原 ICE 路線保留供應商 analytics；TRACE 路線按作者公開方法定義及驗證替代值 | exact ICE 路線需要原來源；TRACE 方法路線可以有已披露替代值 |
| P1 | D2D、spread-to-D2D、leverage 定義未完成 | 實作／核實指定 D2D；檢查 minority interest 能否從已有 accounting 欄位有根據地取得 | 部分可能現有資料足夠，未完成核實 |
| P1 | VaR canonical 空，但已經有 proxy | 核對 second-lowest return、36 個月曆月、至少 24 個有效 return、formation timing，並綁定聲明嘅 target | TRACE 方法路線可先用現有 OSBAP returns 做；唔應聲稱 ICE VaR |
| P1 | VIX beta 未完成 | 60-month regression，包含 current/lagged VIX、Mkt−RF、SMB、HML、DEF、TERM | 已有 VIX／FF3，但欠已核實 DEF／TERM return series；yield level 唔係 return |
| P1 | 已有數字嘅 features 仍有定義差異 | 檢查 equity volatility window、industry classification、accounting publication lag／restatement、rolling 最少觀察數 | 唔係全部透過買數據解決，仍有 code verification 工作 |
| P1 | Benchmark factor input 未備妥 | 加官方 FF5 及原文 BBW factor vintage，同日期／單位／樣本交集 | FF5 可公開取得；BBW 要保留版本來源，唔可默默換成 corrected series |
| P2 | 原論文完整 exhibits 未實作 | 補 portfolio comparisons、K sweep、alpha bootstrap、交易成本與 integration | 先完成可用嘅 canonical panel，再執行 |

唔需要用日期插值去補回 1999–2002 嘅交易歷史。OSBAP panel 由 2002-08 開始，相對 Table IV 1999-01 起點缺 43 個月；local panel 由 2002-07 開始則缺 42 個月。呢個係來源樣本起點差異，唔係把日期字串 parse 好就會出現。個別月份債券冇交易亦唔等於可以插值製造 realized return。

## 論文 metrics：我哋有冇？

`paper.py::paper_metrics` 已實作四個主要統計指標，分別支援 article-text 同 author-code weights。佢哋用 realized factor fits，唔係事前 factor-mean forecasts。

| 指標 | 原意／公式摘要 | Code | Strict empirical 結果 |
|---|---|---|---|
| Total R² | `1 − Σ e² / Σ r²`，唔 demean denominator | 已實作及測試 | **未有** |
| Time-series R² | 每隻 asset 各自計 R²，再以 observations 加權 | 已實作及測試 | **未有** |
| Cross-section R² | 每月各自計 R²；article 等權，author code observation weights | 已實作及測試 | **未有** |
| Relative Pricing Error | `Σ alpha_i² / Σ mean_return_i²`，按 profile 使用 weights | 已實作及測試 | **未有** |
| Re-estimated CS R² | 對 observable models 重新估 cross-sectional slopes 嘅額外診斷 | **未實作** | 未有 |
| Sharpe、turnover、net cost metrics | paper portfolio implementation 與 gross/net evaluation | 只有舊 exploratory gross long-short Sharpe，**未完成 paper implementation** | 未有 |

Author-code profile 亦保留 `T_i > 36`、`N_t > 5` 篩選；article profile 與作者程式唔完全一樣。Python solver 已做數值／algebra 檢查，但冇 MATLAB／Octave runtime 對照，唔應講 bit-identical。

`managed_predictions` 已以同一組 bond fits 聚合 30 characteristic-managed portfolios，而唔係另估一個模型。呢條路徑有 synthetic checks，但未有 strict empirical panel，因此亦未完成原文 Panel B 數值。

## 論文 comparisons：我哋做咗幾多？

| 原文方法／test asset | 目前 code 範圍 | 未完成部分 |
|---|---|---|
| MKT | Own-sample scaled equal-weight bond market；個別債券 rolling regression 已寫 | 真實數據完整 common-sample run |
| BBW 四因子 | Bond market、downside、credit、liquidity factor regression 已寫 | 經核實原 BBW series 同 empirical run |
| FF5 | `mktrf,smb,hml,rmw,cma` regression 已寫 | 現有 FF3+UMD 唔齊，未有 canonical factor input |
| IPCA vs 三個 observable models | 共用 factor dates、IPCA comparison refit、共用 test observations 已寫 | Strict input 未通過，所以未執行正式 comparison |
| 30 managed portfolios | IPCA aggregation 已寫 | Observable-model managed-portfolio comparisons 未寫 |
| 25 size/maturity portfolios | Formation attributes 有支援欄位 | Portfolio construction／comparison 未寫 |
| Industry portfolios | 原文 FF30／28 retained industry 設計已核對 | Portfolio construction／comparison 未寫；原文與公開 MATLAB coverage rules 仲要分開核實 |
| K=1…5、in-sample comparisons | Solver 核心可接受 factor count | Strict runner 固定 K5，未有完整 sweep／paper tables |
| Alpha extension／wild bootstrap | 原理已記錄 | 未寫及未跑 |
| Tangency、交易成本、EWMA turnover | 原作者 source 已核對 | 未移植完成 |
| Characteristic-factor / equity-factor alternatives、bond–equity integration | 已讀原文／作者 code | 未移植完成 |

Rolling observable benchmarks 跟作者 convention：最近 36 個 retained sample positions，要求 >24 個 complete observations，training 估 intercept 但計 factor fit 時只用 slope；factor means 用 expanding history。原文 Table V 比較窗口為 2004-07 至 2019-12。

之前嘅 historical-mean、pooled characteristic regression、FF3+UMD 比較屬 exploratory benchmarks，唔等同原文全部 comparisons。

## 點解以前數字睇落「唔 work」

1. **比較目標混淆**：舊結果嘅 forecast R² 用過去 factor mean 去預測下一期；論文主 Total R² 用過去估嘅 Gamma／beta 加測試月份 realized factor。兩者唔可以直接比。
2. **實驗配置不同**：舊 stable 路線係 60-month initial train、篩選可用特徵、missing imputation、unscaled returns、較後起點；strict paper route 係 36 months、完整 29+constant、DtS scaling、complete-case。唔係同一個實驗。
3. **部份早期模型曾經識別不穩定**：歷史 OSBAP 初版曾因薄弱特徵方向而出現極端因素／預測；舊 stable revision 已加入 availability screen。嗰個修復屬 exploratory 設計，唔應冒充原論文設定。
4. **資料差異確實存在，但唔可以誇大**：OSBAP duration-matched Treasury adjustment 同 ICE curve／option hedge 不同；完整 rating、原指數 membership 等亦有差別。不過已有大量可用回報與 issuer records，唔支持「整份 data 冇用」嘅結論。

## 建議執行路線

先完成 **作者公開 WRDS/TRACE 方法 replication**：以既有 OSBAP／本地資料補齊定義，建立有證據嘅 canonical builder，補 ratings 與 benchmark factors。期間保留原 ICE exact-replication 路線作獨立目標。

驗收次序：每個 feature 有來源與小樣本手算核對；sample attrition table；lag／date-valid joins；K5 individual + managed 四指標；MKT／BBW／FF5 共樣本 comparison；再補其他 portfolio／bootstrap／investment exhibits。原 ICE sample 完全一致嘅數值目標，要等相應資料，唔靠重新命名欄位達成。

本次 **冇**把 metadata flags 強行設為 true、冇將 proxy 悄悄改名、冇憑 synthetic fit 宣稱成功 empirical replication，亦冇更改舊結果。

## 方法 deck

[HTML deck](methods_deck.html)：25 頁，英文內容、Cantonese speaker notes。方向鍵翻頁，`N` 開 notes，`O` 開 overview，`F` 全螢幕。Tables 同 SVG teaching charts 保留可編輯文字／元素。圖只解釋機制，唔展示研究 findings。

之前 2026-09-25 AMS 520 deck 係內容脈絡參考，今次冇覆寫舊檔案。

## Sources

- [Kelly, Palhares and Pruitt (2023), original article, DOI](https://doi.org/10.1111/jofi.13233)：Sections I–II、Appendix A–C、Tables IV–XI。
- [Authors’ research page](https://sethpruitt.net/)：下載 package 本地 hash 記錄喺 `external/kpp_author_manifest.json`，包括原 MATLAB preprocessors／metrics／comparisons。
- [Kenneth French official five-factor definitions](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_5_factors_2x3.html)。
- [OSBAP ML panel documentation](https://openbondassetpricing.com/machine-learning-data/)：341 predictors 已 rank／rescale，唔應把 ranked duration×ranked spread 當 raw DtS。

作者 package 嘅 zeroed-out MAT 檔案並非真實 empirical inputs。報告及簡報冇分發專有數據或作者下載 package。
