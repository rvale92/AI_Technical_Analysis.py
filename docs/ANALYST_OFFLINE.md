# Analyst offline integration

## Scope and immutable profile

Repository: `/Users/reimundovalentin/audit/AI_Technical_Analysis`.
Origin: `rvale92/AI_Technical_Analysis.py`. No fetch, clone, package download,
provider test, balance check, credential copying, commit, push, or service restart
was performed for this integration. No broker/order-execution code was added.

`analyst/config.yaml`, `.env`, and `SOUL.md` were left unchanged. Configuration is
v53, deepseek/deepseek-flash, existing base URL, manual approvals, and the original
workspace cwd. The key placeholder remains empty with mode 0600. Profile show
reports the gateway running; it was not started, stopped, or independently audited.

### Important tool-isolation finding

`hermes -p analyst tools list` currently enables terminal, file writes, browser,
code execution, connections, delegation, cron, and other broad capabilities.
Manual approvals are NOT a read-only sandbox and do not approve every file write.
Local Hermes source confirms the `file` bundle combines reads and writes; the
`safe` preset includes web/vision/image generation, so it is not an offline preset.

After explicit approval, use `hermes -p analyst tools` to disable all unwanted
capabilities for EACH intended platform, then verify with the tools list/summary
and start a fresh session. Do not use `--safe-mode` as a financial safety setting:
it discards custom configuration and rules. Do not use `--yolo`.
A strong read-only boundary needs a separate OS identity/read-only mount or a
purpose-built allowlisted reader, not just SOUL.md, cwd, or chmod under the same
owning user. None of those isolation/config changes was applied here.

`workspace/inputs/` and `workspace/drafts/` are separate private directories (0700).
The operator supplies exports under inputs. Code opens inputs read-only; it does
not make the owning user's directory physically unwritable. The analyst persona
still cannot write files: run the deterministic wrapper yourself, then supply its
JSON in chat. This preserves the existing no-write/no-live-trade SOUL prohibitions.

## Offline snapshot (Python 3.10+; standard library only)

From the repository root, use your installed Python 3.10+ executable:

```sh
python3 scripts/analyst_snapshot.py \
  --csv "$HOME/.hermes/profiles/analyst/workspace/inputs/bars.csv" \
  --ticker AAPL --timeframe 1d --adjustment unknown \
  --output "$HOME/.hermes/profiles/analyst/workspace/drafts/aapl-snapshot.json"
```

Output must be a NEW `.json` under this analyst's drafts directory. Existing files
are never overwritten; outputs are created 0600. Omitting `--output` prints JSON.
The symbol, timeframe, and adjustment status are user-declared, not verified.
No API key is required. The wrapper imports the repository loader and indicators.

OHLCV CSV header:

```csv
Timestamp,Open,High,Low,Close,Volume
```

Supply ascending unique ISO timestamps WITH a timezone offset. Prices must be
finite/positive with valid high/low bounds; volume must be finite/nonnegative.
No sorting, filling missing bars, implicit timezone conversion from naive dates,
or adjustment reconstruction occurs. `--as-of` accepts an explicit offset-bearing
time for reproducibility. `--fixture` explicitly labels invented TEST fixtures;
it must never be used to make fabricated data look like market observations.

Freshness is a conservative elapsed-time heuristic (stale after two declared bar
intervals), NOT an exchange-calendar/feed-latency guarantee. Even recent CSV data
is labelled historical/unverified. Timestamps and incomplete bars require review.
Warm-up indicators are null. RSI and ATR use simple rolling means (not Wilder);
Bollinger uses sample standard deviation; EMA uses adjust=False. Volume comparisons
use the PRIOR 20 bars and do not correct intraday seasonality.

### Portfolio drift / optional sizing

`--portfolio-csv PATH` reads:

```csv
sleeve,ticker,market_value,target_weight,as_of
```

Use one aggregated row per sleeve/ticker, fractional target weights summing to 1
PER sleeve including cash, nonnegative market values, and one consistent ISO date
per sleeve. Drift is `(actual_weight - target_weight) * 100` percentage points.
No cross-sleeve buying power is inferred. Short positions/leverage are unsupported.
No tax-lot, wash-sale, replacement-purchase, or household compliance inference.

`--sizing-json PATH` reads an explicit object with ALL these fields:
`sleeve`, `sleeve_equity`, `risk_fraction`, `entry`, `stop`, `available_cash`,
`existing_risk`, `spread_bps`, `slippage_bps`, `fee_per_share`, and optional `lot_size`.
Long-only cash-equity scenario: stop must be below entry. Remaining risk budget is
`max(0, sleeve_equity * risk_fraction - existing_risk)`. Round-trip per-share
friction is `entry * (spread_bps + 2 * slippage_bps) / 10000 + 2 * fee_per_share`.
Whole lots are capped by BOTH this remaining risk budget and same-sleeve cash
(including modeled entry-side costs). Existing correlated exposure is not modeled;
the user must supply a conservative existing-risk estimate. Gaps can exceed stops.
Nothing is transmitted, staged, or executed.

## Audit findings and pipeline changes

- Loader already requested auto-adjusted prices on its online paths; the problem
  was not simply unadjusted downloads. Provenance was missing, fallback schemas
  differed, and failed downloads generated synthetic prices. Synthetic fallback
  is removed; online fetching now requires explicit `allow_network=True` and is
  only used by the UI in Live mode, not by the CSV wrapper. Corporate-action
  reconstruction remains deferred.
- Old indicator warm-up used backward-fill (future information); old RSI mapped
  zero losses incorrectly. Warm-up stays null and rising/flat RSI is explicit.
- Old MinMaxScaler fit all rows before random splitting. New research baseline
  uses training-fold-only scaling and expanding chronological folds, purging any
  training label whose end reaches a test feature timestamp.
- Old next-price regression recursively put raw predicted prices into scaled
  features without updating other indicators and omitted the latest bar.
  Removed raw-price recursion and misleading R-squared-as-confidence reporting.
- `MLPredictor.predict` now returns structured JSON, not a Predicted-price frame.
  It uses a deterministic nearest-centroid BASELINE (not a production estimator),
  with log returns, ATR-normalized SMA distance/range, volume z-score, and trailing
  volatility. Features reduce scale dependence; stationarity is not established.
- Labels use next-open to horizon-later-open log returns beyond a trailing
  volatility threshold plus explicit round-trip spread/slippage/fees. All feature
  inputs are available at the preceding bar close. Horizon means BARS.
- Walk-forward accuracy and a training-fold majority baseline are descriptive,
  not confidence probabilities or a profitability backtest. Test labels overlap.
  No calibration, hyperparameter search, or financial performance claims.
- Legacy strategy page had summed rather than compounded returns, drawdown from
  the asset rather than strategy equity, no costs, and misleading RSI flags.
  Replaced it with descriptive scenario checks, now under Home's **Reference bands and invalidation**.

Remaining research plan: point-in-time data/universe and corporate-action tests;
exchange calendars/completed-bar checks; nonoverlapping evaluation and a frozen
final holdout; sensitivity to friction; fold-contained tuning/calibration; optional
barrier labels with explicit both-barriers-hit handling. No broker integration.

## UI

Supported launch: `streamlit run Home.py` from repository root. Home and **Scenario research**
are the two views. RSI, MACD, and the deterministic snapshot are under Home's **Market indicators and snapshot**.
Both views default to Yahoo Finance for market bars. Switch the sidebar to **Offline CSV
upload** to prevent market requests. The dashboard labels the source, last bar's UTC
timestamp, and (for Yahoo) fetch time. Feed delay is not verified. Yahoo OHLC is
adjusted, and the latest bar may be incomplete. Provider errors fall back only to
matching bars already fetched in the same session; otherwise use a CSV or retry.
The theme uses native Streamlit tokens plus scoped dashboard CSS. No model API
calls or order execution are involved.
Old alternate root/src demo applications and Prophet components are not supported
entry points for this integration; they were not comprehensively migrated.

## Manual activation steps — NOT executed

Funding an account is separate from provisioning a key; do not send keys in chat.
1. Explicitly approve activation and decide the read-only tool/OS boundary above.
   Funding or entering a key alone does not lift SOUL.md's scaffold-only restriction.
   Keep all trading, credential-copying, and tax/sleeve prohibitions intact.
2. In a trusted local editor, set ONLY this profile's existing DEEPSEEK_API_KEY
   placeholder at `~/.hermes/profiles/analyst/.env`. Do not copy another profile,
   pass the secret on a command line, or perform a provider balance check.
   Retain mode 0600 (`chmod 600 ~/.hermes/profiles/analyst/.env`).
3. Run `hermes profile show analyst` and `hermes -p analyst config check` locally.
   Check tool isolation for each intended surface with `hermes -p analyst tools`.
   This task did not change the profile or authorize gateway restart/paid testing.
4. Put real dated, adjustment-documented exports into inputs; run the wrapper
   yourself; inspect JSON for stale flags, warm-up nulls, sleeve boundaries and costs.
5. If network package installation is separately authorized, provision a NEW UI
   environment, leaving the old .venv and its files untouched:

```sh
cd /Users/reimundovalentin/audit/AI_Technical_Analysis
python3.12 -m venv .venv-analyst
.venv-analyst/bin/python -m pip install -r requirements-analyst-ui.txt
.venv-analyst/bin/python -m unittest discover -s tests -p test_analyst_offline.py -v
.venv-analyst/bin/python -m streamlit run Home.py
```

The Python 3.12 executable and package resolution must be verified at that time;
no installer was run here. UI/snapshot operation does NOT require DeepSeek.
6. Only after explicit paid-call authorization and a separately reviewed activation
   policy, start a NEW analyst session (`hermes -p analyst`) with restricted tools,
   then paste the operator-generated snapshot for commentary. No provider request
   was sent to test this step. Never enable broker credentials/order tools.

## Test scope and hygiene

Run `python3 -m unittest discover -s tests -p test_analyst_offline.py -v` with Python
3.10+. Tests forbid network sockets and use clearly synthetic fixtures. They test
prefix invariance, warm-up/RSI, CSV validation, purged folds, risk/portfolio math,
input immutability, JSON serialization, and output-path rejection.
No real portfolio or market CSV was available, so no real-market snapshot claim.

Five .venv entries and test_permissions.txt were removed ONLY from the git index;
all six on-disk objects were verified unchanged. Ignore rules cover those files,
financial inputs/drafts, key/env files, Streamlit secrets and the new UI environment.
The current tracked text files had no hits in a limited credential-pattern scan.
This is not a full secret-scanner run or a historical git-object audit. No commit
or push was made. Index-only removals are staged; ordinary edits are unstaged.

Runtime caveat: early terminal probes were reported as auto-approved by the host's
smart-approval layer. No paid model/API call was explicitly requested by this task,
but the host approval layer may use an auxiliary model; its billing was not checked.
Subsequent deterministic Python execution did not request a model or provider.
