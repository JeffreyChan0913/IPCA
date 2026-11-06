# 實作核對與固定樣本實驗

日期：2026-11-05。檢查對象係 `1596d92` 之後嘅 Python project，原始資料、舊 model fits 同歷史實驗保留。

## 結論

1. 核心 ALS 嘅獨立數值核對通過；目前未發現足以解釋幾個百分點 R² 差異嘅 solver／metrics 邏輯錯誤。
2. 發現並修正咗 metrics 用 float32 加總嘅精度問題，最大變化約 **0.000003 個百分點**，原先顯示至兩位小數嘅結果不變。
3. 同名 features **唔完全同定義**：provider age 係年數除原定年期，KPP Appendix A 係年數；provider industry momentum 係 FF17 行業組合動量，本地舊版係扣除 SIC2 行業平均嘅債券動量。
4. 固定所有可比較條件後，19 個共同 features 嘅來源切換影響約 **0.32–0.83 個百分點**；回報來源切換影響約 **2.55–3.06 個百分點**。呢個實驗唔支持「一定只係 features」嘅判斷。
5. 呢啲測試比較我哋可存取嘅資料路線，**未有原始 ICE 回報作逐筆對照**，所以無法解釋與 Kelly 原文之間所有數值差異。

## 實際做咗嘅 implementation checks

| 檢查 | 方法 | 結果 |
|---|---|---|
| 四個 metrics | 用 asset×month 矩陣獨立重算，唔用 production groupby 邏輯 | 修正精度後最大差 <2.3×10⁻¹⁵ |
| 一步 ALS | 用原始 observations 做 regressions／pooled least squares，唔用 production Kronecker normal equations | Early／late 真實資料最大 fitted-return 差 <7×10⁻¹⁵ |
| ALS 至收斂 | 獨立 observation-level QR least-squares estimator，跟 production 比較 | 兩段各 3,600 observations，兩邊同為 33 iterations；relative fitted-return RMSE <9×10⁻¹⁵ |
| 實際資料 lag | 逐個比較輸入 source scores 同 used scores／2，核對 formation t 到 calendar t+1 | 全部 690,341 列一致 |
| 回報及 DtS | 從 saved raw `ret_vw,tret,duration,spread` 獨立重算 target | 最大差 0 |
| Regression tests | 原本 tests 加獨立 reference／float32 precision checks | **50 tests 通過** |

原作者 MATLAB `num_IPCA_estimate_ALS.m`、`Table_4.m`、`JF2_scaling_choices.m`、`r2_ts.m`、`r2_cs.m`、`alphanorm.m` 已逐項對照。包括 Nt 加權、vec／reshape 次序、Cholesky/SVD normalization、sign convention、stopping rule、realized factor 計法、36-month rolling regression、>24 observations，以及 metrics minT／minN。

### MATLAB runtime：有嘗試，但未跑成

後續檢查發現 `/Applications/MATLAB_R2023a.app`，修正咗之前只查 PATH 而認為冇 MATLAB 嘅說法。但實際啟動時，`MATLAB_maci64`／`path_per_install` 回報 **Bad CPU type in executable**；檔案係 x86_64。冇安裝 Rosetta 或更換 MATLAB。

因此只會講獨立 Python/SciPy 數值驗證通過，**唔會講已通過原作者 MATLAB runtime 對照**。供 runtime 驗證用嘅輸入／driver 已喺本地 `results/implementation_check/matlab/` 準備好；`check_matlab.py` 保留重跑路徑。

## 修正咗乜

部分 saved target returns 係 float32。Production metric function 原先計平方／加總時保留咗較低精度；獨立矩陣版本用 float64，揭示 Total R² 約 2.96×10⁻⁸ 嘅差異。

`paper_metrics` 現在明確將 returns、fits、forecasts 轉成 float64 再計算。已從 **相同 saved predictions** 更新 metrics／benchmark summaries，冇重新估模型、改參數、改樣本或改回報值。原 metric 值同修正幅度喺本地 `metric_precision_fix.json` 保留。

## Feature 定義檢查

來源論文 *Factor Investing with Delays*（October 2024）Table A.5，PDF 第 83 頁，將 age 定義為 issuance years scaled by tenor，industry momentum 定義為 FF17 industry-portfolio momentum。KPP Appendix A 寫 age in years、industry-adjusted bond momentum。

| Feature | 同一批月份嘅平均 rank correlation | 解讀 |
|---|---:|---|
| Coupon，新 ML vs 本地 | 0.9997 | 基本一致，支持 join key／日期冇整體錯配 |
| Face value | 0.9915 | 高度一致 |
| Equity momentum | 0.9960 | 高度一致 |
| Age，新 ML vs 本地「年數」 | **0.0766** | 不能當作相同量度 |
| Age，新 ML vs 本地「年數／原定年期」 | **0.8396** | 同 provider 定義較一致，仍有來源／填補差異 |
| Industry momentum，新 ML vs 本地 residual | **−0.0397** | 接近零；兩邊計嘅係不同概念 |

呢個係 adapter／feature definition 尚未對齊嘅具體問題，唔係證明 OSBAP 資料錯，亦唔係 IPCA solver 錯。之前「有齊 29 個欄」唔應被理解為「已逐個核實同原文完全一致」。新資料路線嘅 experiment specification 現已明列已知差異。

## 固定樣本：分開換 features 同回報

實驗固定以下條件：同一批 bond-months、同一組可用月份、K=5、zero alpha、36 個月初始訓練、expanding estimation、同一個 DtS denominator、相同 monthly ranking transformation、相同 metric 計法。

舊版只有 19 個共同可用特徵，主 comparison 使用同一組 19 個。原始 local 特徵須全部有值；保留至少 30 bonds 嘅月份。只係做 controlled checks，唔冒充原 paper sample。

- 估計總樣本：221,710 observations，2008-04 至 2020-12，153 個月。
- OOS：**189,190 observations，2011-04 至 2020-12，117 個月**。
- 六個 case 嘅 test `(bond_id,date)` keys 完全一致。
- Local return 係早期 TRACE price/coupon/Treasury approximation；OSBAP return 係 provider `ret_vw−tret`。兩者都唔係原始 ICE target。

| 特徵 | Target return | Total R² |
|---|---|---:|
| ML 19 個共同 features | OSBAP | **52.44%** |
| 本地 19 個共同 features | OSBAP | **52.77%** |
| ML 19 個共同 features | Local approximate | **54.99%** |
| 本地 19 個共同 features | Local approximate | **55.82%** |
| ML 全部 29 個候選 features | OSBAP | **52.75%** |
| 同上，但 age 改用實際年數 | OSBAP | **52.38%** |

### 呢張表能夠講乜

- 固定 OSBAP target，ML vs local 19 features 相差 **0.32 個百分點**。
- 固定 local target，兩套 19 features 相差 **0.83 個百分點**。
- 固定 ML 19 features，只換 target，相差 **2.55 個百分點**；固定 local features 則差 **3.06 個百分點**。
- 加入其餘十個 ML features，呢批資料上提高約 **0.31 個百分點**，唔代表喺任何樣本都會提高。
- Age 改成 KPP 年數定義，呢批資料上 R² 減約 **0.37 個百分點**。較高 R² 唔代表定義較正確，唔應以追高 R² 決定 feature 定義。

兩種未調整 credit return 嘅 correlation 係 0.9729，但 mean absolute difference 約 **41.06 bps／月**。Correlation 高唔代表數值相同，亦唔保證 R² 相同。

呢張表 **唔可以**同之前全樣本 47.84%、MKT/FF5 共樣本 36.09% 直接當作進度改善比較：日期及 bonds 都不同。亦未證明原文 R² 差異主要由 features 或 returns 邊一項造成，因為冇原始 ICE 回報作同樣切換。

## 仲未驗證到嘅部分

- Original ICE returns／OAS／spread duration／original raw missing mask。
- 原 paper 全部 feature formulas、ranking universe、資料發佈／修訂時點嘅完全一致性。
- 原作者 MATLAB runtime execution（本機 CPU compatibility 阻礙）。
- 全部 portfolio、BBW、bootstrap、投資成本 exhibits；本次 audit 唔會將佢哋當作已完成。

方法 deck 繼續保留 methods-only，冇加入呢次 findings。

## 重跑及證據

```bash
python -m unittest discover -q
python check_replication.py --stage numeric
python check_replication.py --stage controlled
python check_matlab.py --stage prepare
# Compatible MATLAB must run the generated local run_author_checks.m first.
python check_matlab.py --stage compare
```

Controlled cases 有逐個 case checkpoints；本次加 age sensitivity 時，前五個 case 實際成功重用 checkpoints。數據及 predictions 留喺本機 `results/implementation_check/`，GitHub 只包含程式、報告及 aggregate JSON。

完整 aggregate evidence：[implementation_check_summary.json](implementation_check_summary.json)。

## Primary sources

- [KPP 2023, DOI](https://doi.org/10.1111/jofi.13233)：Eqs. (1)–(10)、Appendix A。
- [Authors’ research page／replication package](https://sethpruitt.net/research.html)。
- [DNR October 2024, Table A.5](https://www.cesarerobotti.com/wp-content/uploads/2024/10/DNR_Bond_Anomalies.pdf#page=83)：provider feature definitions，同文 Section 2.1 載述 upstream median imputation。
