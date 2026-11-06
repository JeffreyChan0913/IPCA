# Strict KPP paper and author-code configurations

`run.py` now defaults to `--revision paper`. Previously produced `osbap_stable`
results remain exploratory and are not regenerated or relabelled as replication.

## Two explicit specifications

The published article and the authors' downloaded public implementation differ.
They are separate profiles, not silently mixed:

| Rule | `paper` (default: article text / Table IV) | `author_code` (public WRDS/TRACE implementation) |
|---|---|---|
| Factor model | K=5, zero alpha | K=5, zero alpha |
| Initial estimation | 36 months, expanding thereafter | 36 retained sample months, expanding thereafter |
| Instruments | All 29 Appendix A characteristics + constant | Same 29, VIX beta before VaR, then constant |
| Missing values | Complete-case formation characteristics | Complete-case formation characteristics |
| Spread bounds | 50–2,000 bps | 20–2,000 bps |
| Duration floor | 0.25 years | 0.25 years |
| DtS | duration × decimal spread; 0.25 floor, Eq. 10 literal convention | duration × decimal spread × 4.25; 0.25 floor |
| Ranking | Average ranks / cross-section size, [-0.5,0.5] | Author denominator uses maximum tied rank, not N |
| Leverage/turnover sign | Economic Appendix A signs | Negate book leverage, market leverage, turnover volatility |
| Extra month screening | No added 30-bond/5% availability heuristic | Public JF2_pubdata.m retains months with N>29 |
| Calendar | Full Table IV Jan 1999–Dec 2020 | Available in-window months after author N>29 screen |
| CS R2 averaging | Equal across months, article Eq. 8 | Observation-weighted, min cross-section strictly >5 |
| Relative pricing error | Unweighted assets, article Eq. 9 | Observation-weighted, assets with strictly >36 OOS observations |
| Time-series R2 | Observation-weighted asset R2 | Same weighting, assets with strictly >36 OOS observations |

The code profile DtS conversion follows the actual MATLAB line
`DTS = duration * OAS_bps / 1000 / (1/0.425)`; with canonical decimal spread,
that is duration × spread × 4.25. The public WRDS preprocessor first converts
its percent-point spread to bps. The main ICE preprocessor also uses bps and
the same conversion. Neither unit choice is guessed from data magnitudes.

The article text defines DtS without documenting this extra conversion.
Therefore `paper` labels its literal convention explicitly and requires metadata
attesting units/floor, rather than claiming it is bit-identical to author code.
For reproducing the downloaded MATLAB computations, select `author_code`.

## Verified source package

The author link from https://sethpruitt.net/research downloaded successfully:
`external/kpp_author_replication.zip`; exact size and provenance are recorded in
`external/kpp_author_manifest.json`.
The manifest records the archive and individual MATLAB files' SHA256 hashes.
Relevant original files are preserved under `external/kpp_author_source/`:

- JF2_pubdata.m, JF2_zeroedout_aqrdata.m
- JF2_scaling_choices.m, num_IPCA_estimate_ALS.m
- Table_4.m, JF2_obs_factor.m
- r2_cs.m, r2_ts.m, alphanorm.m

The author's README explains that non-NaN DATA values in zeroedoutdata.mat were
replaced with zeros. That file is **not** real empirical input and is not used
as such. No random values are substituted to manufacture empirical results.

## Solver

`author_als.py` ports the author's zero-alpha ALS update, using monthly Z'Z and
Z'r sufficient statistics. Counts are already incorporated in these unnormalized
moments; this is equivalent to MATLAB's W and X multiplied by Nt in the loading
update. Initial loadings/factors come from SVD of managed returns. Each iteration
uses Cholesky/SVD normalization, diagonal factor second moments and nonnegative
factor means. Stopping uses maximum absolute parameter change <=1e-4, with the
author's `MaxIterations=2000` loop permitting up to 2001 updates. Singular systems
fail explicitly; the strict runner does not drop instruments or add a ridge.

Tests compare a complete ALS update to an observation-level least-squares design.
The initial PATH check did not find MATLAB. A later inspection found MATLAB
R2023a under Applications, but its x86_64 executable returned `Bad CPU type in
executable` on this Mac. Original-author runtime validation was attempted and
could not execute. Independent observation-level numerical checks are documented
in `docs/implementation_check.md`; they do not constitute a MATLAB runtime pass.

## Input contract

Expected files:

- `data/paper_input.parquet`
- `data/paper_input.metadata.json`
- Optional `data/paper_factors.parquet`

The canonical panel has `bond_id`, calendar-month-end `date`, **unscaled**
`credit_excess_return`, and the 29 canonical names in `features.CHARACTERISTICS`.
Characteristics are measured/available at row date t; the runner uses them for
the return ending in the next consecutive month. Include December 1998 formation
data if requesting the first January 1999 return. Do not supply already-lagged
characteristics. Duplicate bond-months and missing months are audited/rejected
according to the selected profile, never bridged by a row-based lag.

Units are duration in years, spread as annual decimal and returns as decimals.
Metadata must contain:

```
{
  "source": "actual provider name",
  "universe": "actual universe, H0A0_C0A0 only when verified",
  "units": {
    "duration": "years",
    "spread": "decimal",
    "credit_excess_return": "decimal"
  },
  "formation_information_available": true,
  "credit_excess_return_definition_verified": true,
  "dts_units_and_floor_verified": true,
  "characteristics": {
    "bond_age": {
      "source": "actual source and formula reference",
      "verified_against_appendix_a": true
    }
  }
}
```

All 29 characteristic entries are required, not only bond_age. These flags are
provenance attestations, not independent proof: never set them merely to bypass
validation. Canonical leverage and turnover values use positive economic
definitions; author-code sign flips are applied by the runner. Proxy columns
are never automatically renamed to required exact characteristics. Metadata
does not turn a TRACE dataset into the original ICE universe. An exact-data claim
requires both ICE and verified H0A0/C0A0 universe provenance.

## Evaluation and benchmarks

Primary metrics are total R2, time-series R2, cross-section R2 and relative
pricing error, with the selected profile's weights/observation rules. These use
realized test-month factors and frozen training loadings. Forecast R2 based on
training factor means is a separately labelled supplemental statistic.
Thirty characteristic-managed portfolios use Z'r/N and the same individual-bond
model fits, not a separately refitted IPCA model.

The optional original benchmark path requires canonical monthly decimal-return
columns: `date`, `bbw_mkt`, `bbw_drf`, `bbw_crf`, `bbw_lrf`, `mktrf`, `smb`, `hml`,
`rmw`, `cma`, and metadata `benchmark_factors_verified=true`. MKT is the own-sample
equal-weight scaled bond return. Each static-beta regression uses the most recent
36 sample positions, requires more than 24 complete observations, estimates an
intercept but uses only the slope for fitted/predicted returns, as in Table_4.m.
Factor means use the full expanding history. IPCA is refitted on the common
factor-date training sample. Final comparisons use common observations within
July 2004–December 2019. FF3+UMD is never substituted for FF5.

This implementation covers individual-bond benchmark comparisons. Full benchmark
tables for managed/size-maturity/industry test assets, the additional two test-
asset portfolio constructions, tangency/transaction-cost exhibits and bootstrap
tests are **not implemented by this update**. They remain listed as missing
exhibits; the runner does not claim the entire paper is reproduced.

## Commands and actual status

```
/Users/jeffreychan/ml/bin/python run.py --stage audit
/Users/jeffreychan/ml/bin/python run.py --stage all
/Users/jeffreychan/ml/bin/python run.py --revision author_code --stage audit
/Users/jeffreychan/ml/bin/python -m unittest discover -v
```

The default real-data run was actually attempted and correctly stopped: a
verified complete canonical input is absent. Available local/OSBAP tables have
zero complete-case rows across the 29 exact columns. Audits are saved under
`results/paper/` and `results/author_code/`. Old alternative-data estimates are
preserved in their original revision directories and must not be cited as
strict-profile empirical results.

Numerical validation used clearly labelled synthetic data. A 38-month author-
profile OOS smoke run is saved under `results/validation_author_synthetic/`.
It validates code execution, not empirical performance.
