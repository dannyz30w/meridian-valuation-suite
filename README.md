# Meridian Valuation Suite

**Live SEC EDGAR 3-statement standardization, 5-Year Unlevered DCF & WACC, Comparable Company Analysis, 5-Year LBO (IRR/MoM), Correlated Monte Carlo DCF, and a 7-tab live-formula Excel workbook export.**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-meridian--valuation.vercel.app-0f172a?style=for-the-badge)](https://meridian-valuation.vercel.app)
[![Excel Export](https://img.shields.io/badge/Excel-7%20Tabs%20%7C%20865%2B%20Live%20Formulas-15803d?style=for-the-badge)](samples/COST_Meridian_Valuation.xlsx)
[![Tests](https://img.shields.io/badge/pytest-21%2F21%20Passing-1d4ed8?style=for-the-badge)](#verification--test-suite)

---

### Quick Reviewer Links (Zero Setup Required)

| Deliverable | Link | What to Inspect |
|---|---|---|
| **Live Web App** | **[meridian-valuation.vercel.app](https://meridian-valuation.vercel.app)** | Enter any US public ticker (`AAPL`, `COST`, `MSFT`, `WMT`, etc.), switch **Bear / Base / Bull** cases, toggle **LTM vs. Forward NTM Comps**, click any cell for SEC provenance, and export `.xlsx` |
| **Pre-Loaded Costco Thesis (URL Overrides)** | **[Launch Analyst-Adjusted `COST` Case →](https://meridian-valuation.vercel.app/?ticker=COST&peers=WMT,BJ,HD&rg=7.5,7.0,6.5,6.0,5.5&em=4.00,4.05,4.10,4.15,4.20&beta=0.78&tg=3.00&exit=22.0&lbo_exit=22.0)** | Shareable query-string state pre-loading `WMT, BJ, HD` peers, `7.5%→5.5%` growth, `4.0%→4.2%` EBIT margin, `β=0.78`, `g=3.0%`, and `22.0x` exit multiple |
| **Sample Excel — Costco (`COST`)** | [`samples/COST_Meridian_Valuation.xlsx`](samples/COST_Meridian_Valuation.xlsx) | 7 tabs · **885 live Excel formulas** · 0 errors · `$0.000000` parity vs. Python |
| **Sample Excel — Apple (`AAPL`)** | [`samples/AAPL_Meridian_Valuation.xlsx`](samples/AAPL_Meridian_Valuation.xlsx) | 7 tabs · **865 live Excel formulas** · 0 errors · `$0.000000` parity vs. Python |
| **1-Page Sample Valuation Memo** | [`docs/COST_Valuation_Memo.md`](docs/COST_Valuation_Memo.md) | Automated baseline vs. analyst-adjusted fundamental case for **Costco (`COST`)** — showing where and why I overrode the model's defaults |

---

## Visual Tour (`COST` — Live Production Screenshots)

### Overview, EV Bridge & 7-Bar Football Field
![Overview and Valuation Football Field](docs/screenshots/01_overview_football_field.png)

### 5-Year Unlevered DCF & WACC Workbench
![DCF and WACC Workbench](docs/screenshots/02_dcf_workbench.png)

### 5-Year LBO Model (Sources & Uses, Cash Sweep & Value Creation Bridge)
![LBO Model Sources Uses and Value Creation](docs/screenshots/03_lbo_model.png)

### Correlated Monte Carlo DCF (25-Bin Distribution & Driver Tornado)
![Monte Carlo DCF Histogram and Driver Tornado](docs/screenshots/04_monte_carlo.png)

---

## Why I Built This (Institutional Architecture)

Most student stock apps hardcode ratios, mix units, omit operating leases, or write static numbers into Excel. **Meridian** treats financial modeling correctness and auditability as hard constraints:

1. **Direct SEC EDGAR Ingestion + Cell-Level Provenance:** Pulls `company_tickers.json`, `submissions`, and `xbrl/companyfacts` (compliant `User-Agent`, thread-safe `≤ 8 req/s` rate limiter, SQLite caching locally / `/tmp` on serverless). Clicking any historical line item opens the exact `us-gaap` tag, form (`10-K` / `10-Q`), filing date, accession number, LTM formula breakdown, and direct `sec.gov` filing link.
2. **Pure, Framework-Free Valuation Engine:** `valuation.domain` and `valuation.engine` (`ev_bridge.py`, `wacc.py`, `dcf.py`, `comps.py`, `lbo.py`, `monte_carlo.py`) contain **zero** FastAPI, HTTP, DB, Excel, or NumPy imports — enforced automatically via an AST purity test.
3. **100% Live-Formula Excel Export (`.xlsx`):** Uses a semantic `CellRegistry` (never brittle hardcoded strings like `"C14"`), Wall Street color coding (**Blue `#0000FF`** inputs, **Black `#000000`** same-sheet formulas, **Green `#008000`** cross-sheet links), and classic Excel functions only (zero `_xlfn` incompatibilities).
4. **Fast Concurrent Peer Resolution & Shareable Research Workflows:** Parallelized peer loading (`ThreadPoolExecutor`) skips redundant 2Y OLS beta regressions on comps peers (~3.6s cold loads on Vercel). Includes **ROIC vs. WACC & FCF Conversion**, interactive **Bear / Base / Bull** operating scenarios (synced side by side in Excel), optional **Forward NTM Comps** consensus mode (strictly labeled vs. SEC-audited LTM), and **Shareable URL Overrides** (`Copy Link`) encoding ticker + custom assumptions in the query string.

### 7-Tab Auditable Excel Workbook Structure

| Tab | Contents | Formula Highlights |
|---|---|---|
| `Executive Summary` | EV Bridge, KPIs, **Capital Efficiency (ROIC/FCF)**, 7-row Football Field + chart, **Bear/Base/Bull side-by-side table**, Audit Status banner | `COUNTIF` audit health, green cross-sheet links, `MIN`/`MAX` DCF range, live scenario spread |
| `Historical Financials` | 4–5 annual FY + LTM Income Statement, Balance Sheet (w/ Balance Check & memos), Cash Flow (`$M`) | `SUM`, margins, YoY growth, EBITDA, Operating NWC, Debt excl./incl. leases |
| `DCF & WACC` | Editable assumptions & toggles, CAPM WACC, 5Y UFCF schedule, PGM & Exit bridges, **live Bear/Base/Bull scenario models** | Live Mid-Year toggle (`t-0.5`, PGM TV `4.5`, Exit TV `5.0`), two closed-form 5×5 sensitivity matrices |
| `Comps` | Target + 4–6 SEC-audited LTM peers (`EV/Rev`, `EV/EBITDA`, `EV/EBIT`, `P/E`) + implied price table | `PERCENTILE`, `MEDIAN`, `AVERAGE` strictly **excluding Target**, `"NM"` guards |
| `LBO Analysis` | Editable leverage/rates/fees, balanced Sources & Uses, 5Y BOP debt & cash sweep, Value Creation Bridge, Ability-to-Pay | Non-circular BOP interest, `MIN`/`MAX` cash sweep & revolver, `15%/20%/25%` IRR solver, 5×5 IRR matrix |
| `Monte Carlo` | Deterministic Cholesky-correlated simulation parameters, percentiles, VaR/CVaR, 25-bin histogram + native Excel chart | Live Frequency %, Cumulative %, `SUMPRODUCT` variance share %, vs. Market flags |
| `Audit Log` | Metadata, SIC/Beta/Risk-Free sourcing, warnings/fallbacks ledger, full LTM/FY XBRL tag table | Direct clickable `sec.gov` filing hyperlinks |

---

## Modeling Conventions & Known Limitations

Writing these down explicitly matters more than any UI flourish — these are the exact choices I'm prepared to defend in an interview:

- **Units:** All statement monetary values strictly normalized to **USD Millions (`$M`)**; share counts in **Millions**; per-share outputs in **USD (`$`)**.
- **ASC 842 Operating Leases:** Excluded from Total Debt by default to stay consistent with GAAP EBITDA (avoiding an EV/EBITDAR numerator/denominator mismatch). Both the UI and Excel workbook include a live **Include Leases** toggle, and lease liabilities are disclosed on the Balance Sheet memo and Audit Log.
- **Stock-Based Compensation (SBC):** Not added back to UFCF. Starting from GAAP EBIT treats SBC as a real economic expense rather than free cash flow (SBC is displayed as a transparent memo line).
- **Mid-Year Discounting (`t = 4.5` vs. `5.0`):** When Mid-Year is ON, explicit UFCFs discount at `t − 0.5`, **Perpetuity Growth Terminal Value** discounts at **`t = 4.5`** (reflecting continuous terminal cash flows starting at `t = 5.5`), and **Exit EV/EBITDA Multiple TV** discounts at **`t = 5.0`** (point-in-time Year 5 transaction). When Mid-Year is OFF, everything discounts at whole years `1..5`.
- **LTM Operating NWC Anchoring:** Default `NWC % of Revenue` is anchored to **LTM Operating NWC / LTM Revenue** rather than a 3-year average, eliminating artificial Year 1 working-capital jumps when a company's latest balance sheet differs from its 3Y mean.
- **Non-Circular LBO Cash Sweep:** Interest expense uses Beginning-of-Period (BOP) debt balances to avoid circular references in Excel while preserving exact `$0.0M` Sources & Uses and Value Creation Bridge reconciliation.
- **Known Limitations (Why Human Judgment Still Wins):**
  - *Peer Fallback on Unmapped SIC Codes:* Tickers outside curated clusters or mapped 2-digit SIC groups trigger a loud `PEER_FALLBACK` warning in both the Audit Log and Comps tab rather than silently polluting multiples with generic mega-caps.
  - *Financials & REITs:* Unlevered EV/EBITDA DCF is inappropriate for banks, insurers (`SIC 6000–6499`), and REITs (`SIC 6798`); Meridian surfaces an explicit methodology warning instead of pretending the multiple applies.
  - *GAAP LTM vs. Optional Forward NTM Comps:* Trailing LTM comps are 100% SEC-audited GAAP (`COST`'s `GrossProfit` tag reconciliation is bridged via `other_opex` so Excel's `EBIT` always equals SEC-reported `OperatingIncomeLoss`). The optional **Forward NTM (Consensus)** toggle blends Yahoo Finance FY1/FY2 analyst revenue consensus and Forward EPS (applying SEC LTM EBITDA margin for implied NTM EBITDA) and displays an explicit non-GAAP disclosure banner.
  - *Serverless Ephemeral Cache:* On Vercel, SQLite caching lives in `/tmp` per warm container; cold instances re-fetch live data directly from SEC EDGAR and Yahoo Finance (requiring `SEC_USER_AGENT` set in env vars).
  - *Monte Carlo Calibration & Limited Liability:* Python executes the deterministic Cholesky draws (`seed=42`) to avoid volatile Excel `RAND()` recalculation churn; Excel recalculates all frequency, cumulative, variance-share, and vs.-market formulas live. Implied share prices are floored at **`$0.00`** (equity limited liability), default `EBIT Margin σ` scales proportionally at **`12%` of average EBIT margin (bounded `25–150 bps`)** so thin-margin retailers aren't distorted by software-sized margin swings, and if the current market price sits outside the visible P1–P99 histogram range, the chart renders an explicit **off-scale badge** rather than clamping the line to an edge bin.

---

## Verification & Test Suite

Run locally from `backend/`:

```powershell
uv run pytest -v
```

**Latest Verified Run — `21/21 passed` (12.00s):**
- **Unit (`15/15`):** AST purity check (`domain/` & `engine/`), EV bridge & lease toggle, hand-calculated WACC, hand-calculated 5Y DCF (negative NWC, mid-year PGM `4.5` vs. Exit `5.0`, LTM NWC zero-jump anchor), Comps target exclusion & `"NM"` handling, NTM consensus comps & missing-coverage guards, 52/53-week retail calendar & cumulative YTD LTM stitching, unmapped SIC peer fallback warning, hand-calculated LBO + `20.00%` Ability-to-Pay round-trip, deterministic Monte Carlo zero-sigma collapse, Monte Carlo `$0.00` limited-liability floor & proportional thin-margin `EBIT Margin σ` calibration, ROIC vs. WACC & negative-IC `"NM"` guard, Bear/Base/Bull scenario ordering & thin-margin scaling, and negative Excel formula-auditor tests (`#DIV/0!`, `#NAME?`, `#REF!`, cycles).
- **Live SEC EDGAR E2E Integration (`3/3`):** `AAPL`, `COST`, `MSFT` (`$0.0M` balance-sheet variance, positive EV reconciliation, WACC bounds, populated `sec.gov` provenance, capital efficiency, Bear < Base < Bull ordering, NTM coverage).
- **7-Tab Excel Static + Live Formula Parity Audit (`3/3`):** Independently parses & evaluates every formula cell using `openpyxl.formula.tokenizer`, verifying **0 errors**, **0 null formulas**, **0 `_xlfn`**, **Blue/Black/Green** color rules, and **`$0.000000` max diff** across 25 parity checks (incl. ROIC/FCF & Bear/Base/Bull scenarios).

| Sample Workbook | Tabs | Live Formulas | Blue Inputs | Formula Errors | Max Diff vs. Python |
|---|---:|---:|---:|---:|---:|
| [`samples/AAPL_Meridian_Valuation.xlsx`](samples/AAPL_Meridian_Valuation.xlsx) | 7 | 865 | 423 | 0 | `$0.000000` |
| [`samples/COST_Meridian_Valuation.xlsx`](samples/COST_Meridian_Valuation.xlsx) | 7 | 885 | 452 | 0 | `$0.000000` |

*(Desktop Excel COM recalculation is also supported via `RUN_EXCEL_COM=1` on Windows with activated Microsoft Excel.)*

---

## Local Setup

```powershell
# 1. Configure SEC-compliant User-Agent (required by sec.gov)
Copy-Item .env.example .env
# Edit .env -> SEC_USER_AGENT="Your Name your.email@domain.com"

# 2. Install backend dependencies
cd backend
uv venv --python 3.10
uv pip install -e ".[dev]"

# 3. Install frontend dependencies & run
cd ..\frontend
npm install
cd ..
.\run.ps1
```

Open `http://127.0.0.1:8000`.
