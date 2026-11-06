# 新 ML dataset 接入

> 後續核對：已確認 provider age 及 industry momentum 同原文／本地版本有定義差異，唔應將 29 個同名欄當成已完全對齊。亦已修正 metrics 嘅浮點加總精度（顯示至兩位小數嘅結果不變）。見 [實作及固定樣本檢查](implementation_check.md)。

日期：2026-11-05。呢條路線叫 `ml_osbap`，同原來 `paper`／`author_code` strict input 路線分開保存。舊資料及結果保留。

## 新資料檢查

使用現有 `ml` environment，直接讀使用者放入既有 data folder 嘅 `OSBAP_ML_Panel_Oct_2024.pkl`，冇建立環境或安裝依賴。

- 檔案：1,102,569 列、381 欄，2002-07 至 **2022-11**。呢個係實際檔案日期，唔係網站概述嘅 2022-12。
- `(cusip,date)` 冇重複。`ice_idx` 包含 H0A0／C0A0。
- 29 個指定 scores 全部都有值，包括之前 10 個全空欄位嘅對應 predictor。
- 完整數值評級欄 `RATING_NUM` 取值 1–22。
- `dts`、duration、spread predictor 都係 **排名值**，唔可直接用嚟做原始值篩選或者算 DtS。
- **供應商上游已做 median imputation**。其原始論文寫明每月用橫截面中位數填補 missing characteristics，再排名。所以完整有限 scores 唔等於原始 complete-case 特徵；本程式冇再填補，但亦無法由 released scores 完整恢復原始 missing mask。
- pickle reader 只容許已核對嘅 pandas／numpy serialization helpers，唔容許任意 global；轉成精簡 Parquet 後重跑會用 cache。

## Features 與回報接合

程式 `ml_osbap.py` 用明確 `FEATURE_MAP` 選 29 features，排除 lasso、ridge、neural network 等預先計算嘅 ML predictions。大部分欄有原論文編號；equity momentum 使用 `ret_6_1`，依據原作者 `JF2_pubdata.m` 嘅 WRDS mapping。每個 provider 特徵嘅原始計算公式仍需更詳細核實，唔會宣稱 exact definition certification。

| 設定 | 實際做法 |
|---|---|
| 特徵分數 | 保留 provider ranks，直接除以 2，唔在接合後重新排名，亦唔任意改符號 |
| 時間 | formation 月 t，對應下一個 **calendar month** 嘅 target return |
| Join key | Exact CUSIP + 月份，唔插值、唔用上一個有資料嘅 row 跨過缺月 |
| Return | OSBAP `ret_vw − tret` |
| 原始 analytics | formation 月 OSBAP `md_dur`／`cs`，要求 `sig_dt <= formation_date` |
| DtS | `max(md_dur × cs × 4.25, 0.25)`，跟公開作者 conversion |
| 原始篩選 | duration >=0.25 年；spread 20–2,000 bps |
| Instruments | 全部 29 features + constant，冇刪欄、冇填零 |
| Model | K=5、zero alpha、作者 ALS、36 個月初始訓練、expanding OOS |
| 評估 | Author-code weights／minT／minN；另外保存同一 fits 嘅 article-weight aggregation sensitivity |
| 最後日期 | 2020-12，保留原論文結束年份；較後 2021–2022 資料只做來源檢查，未放入呢次估計 |

OSBAP 月檔 `cs`／`md_dur` 同日檔 `credit_spread`／`mod_dur` 亦按 CUSIP + `sig_dt` 做咗 cross-check：1,794,218 個 joins，兩項數值差嘅 median／99th percentile 都係零。其定義係 QuantLib yield／Treasury credit spread 同 modified duration，唔係 ICE proprietary spread duration／OAS。

## Sample attrition

| 步驟 | 保留 observations | 該步排除 |
|---|---:|---:|
| ML formation rows，target 截至 2020-12 | 961,759 | 0 |
| 全部 29 scores 完整 | 961,759 | 0 |
| 有 formation raw analytics | 745,229 | 216,530 |
| Signal 當時可用 | 745,229 | 0 |
| 有 target credit return | 702,574 | 42,655 |
| Return dates 屬前一月／不超過 target month-end | 702,574 | 0 |
| Duration floor screen | 702,550 | 24 |
| Spread screen | **690,341** | 12,209 |

最後有 17,265 隻 bonds、220 個月，2002-09 至 2020-12。每月 design matrix 都有 rank 30，最高 condition number 52.84。39.27% observations 用到 DtS 0.25 floor。

呢次最大 attrition 係 **ICE-derived feature sample 同 TRACE return／analytics 嘅交集**，唔再係十個特徵全空。

## 實際模型結果

第一個 OOS 月係 2005-09，最後 2020-12，共 184 個月；個別債券 OOS 有 609,202 個 observations。184 次 expanding estimates 全部收斂，最高 140 ALS iterations。

| Author-code metric | 個別債券 | 30 managed portfolios |
|---|---:|---:|
| Total R² | 47.84% | 99.07% |
| Time-series R² | 40.75% | 87.64% |
| Cross-section R² | 30.92% | 96.13% |
| Relative Pricing Error | 43.43% | 4.96% |

Total／TS／CS R² 用 realized-factor fits。額外嘅 factor-mean forecast R²，個別債券係 **−0.073%**，managed portfolios 係 −0.853%。唔應用 47.84% 去聲稱有同等事前預測能力。

Author-code TS／RPE 使用 OOS history >36 observations 嘅 assets（7,128 隻），Total R² 則用全部 scored rows。另一份 same-fit article-weight 結果保留所有符合 article-profile metric 規則嘅 assets，唔應混用兩份指標。

## Comparisons

MKT 同官方 FF5 使用同一批 test observations，同 IPCA 比較。FF5 從 Kenneth French 官方下載，百分比轉 decimal，下載版本／SHA256 保存喺 results provenance。呢個係現行官方歷史，唔係凍結嘅 2023 paper vintage。

完成狀態及共樣本數值見 [machine-readable summary](ml_osbap_summary.json)。原版 BBW factor input 仲未備妥，唔會用其他 factor family 冒充。Observable-model managed portfolios、size/maturity、industry portfolios、alpha bootstrap 同完整交易成本／tangency exhibits 仍未完成。

## 仍然需要注意嘅實證限制

1. ML features 來自 ICE，回報／raw analytics 來自 OSBAP，版本與樣本唔完全一致。Provider 已排名嘅母體同原作者重新 ranking 嘅母體亦有差別。
   上游 median imputation 亦同 KPP 原論文 complete-case 規則不同。實測 bond volatility／skewness 有 13.34% scores 等於零，VIX beta 12.40%，D2D 10.11%；呢啲 mass points 同來源政策相符，但唔能將每個零都斷言為缺失值，更唔會任意刪零去聲稱重建原始 mask。
2. 原文 Jan 1999 起點無法喺呢個來源重建。呢次按公開作者運算設定做 adaptation，唔係 original ICE sample exact replication。
3. ML 回報相關特徵可能用 ICE history，target 用 TRACE history；唔保證等同用同一回報來源重新算全部 signals。
4. 有 316,934 個 observations 嘅 return 起點早於 formation calendar month-end，317,934 個終點早於 target calendar month-end。呢個係 TRACE stale endpoints／實際交易日問題。日曆形成時間檢查通過唔等於已消除所有 price-overlap／implementation bias，forecast 唔係已驗證可交易策略。
5. 比較表只放已完成方法；原 strict data contract 冇被繞過，亦冇將全部 verification flags 改成 true。

方法 deck 保留 methods-only，冇加入本次 findings。

## 重跑

```bash
python run.py --revision ml_osbap --stage audit
python run.py --revision ml_osbap --stage all
python -m unittest discover -v
```

細節、predictions、source hash、monthly sample counts、ALS diagnostics 同 article-weight sensitivity 保存喺本地 `results/ml_osbap/`。GitHub 只上載 code／tests／文件及 aggregated summaries，唔上載原始 pickle 或 bond-level records。

## Sources

- [OSBAP ML dataset documentation](https://openbondassetpricing.com/machine-learning-data/)
- [Factor Investing with Delays, October 2024, Section 2.1](https://www.cesarerobotti.com/wp-content/uploads/2024/10/DNR_Bond_Anomalies.pdf)：上游 median imputation／ranking 政策。
- [OSBAP bond analytics dictionary](https://github.com/Alexander-M-Dickerson/trace-data-pipeline/blob/main/stage1/DATA_DICTIONARY.md)
- [OSBAP monthly definitions](https://github.com/Alexander-M-Dickerson/trace-data-pipeline/blob/main/stage2/DATA_DICTIONARY.md)
- [Official FF5 documentation](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_5_factors_2x3.html)
- 本地原作者 `JF2_pubdata.m`、`Table_4.m`、`num_IPCA_estimate_ALS.m`、`r2_ts.m`、`r2_cs.m`、`alphanorm.m`。


## 已完成嘅共樣本比較

全部模型用相同 **277,255** 個 bond-months、172 個 OOS 月（2005-09 至 2019-12）。相比全樣本，rolling-regression history 要求會再縮細樣本，唔應將本表 IPCA 同上面全樣本 47.84% 直接混用。

| Model | Total R² | TS R² | CS R² | Relative Pricing Error |
|---|---:|---:|---:|---:|
| MKT | 25.85% | 32.51% | 21.18% | 45.10% |
| FF | -4.52% | -7.22% | -18.32% | 61.63% |
| IPCA | 36.09% | 38.87% | 28.15% | 30.74% |

本次 46 tests 全部通過，包含原來 37 tests、新接合／timing／raw-screen／pickle reader checks，以及 partial benchmark 唔冒充 BBW 嘅檢查。
