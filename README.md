# Automated Institutional Valuation Suite (Phase 1 MVP)

An auditable institutional equity valuation workstation built with **pure Python financial modeling**, **live SEC EDGAR XBRL ingestion**, **FastAPI**, **React/Vite/Tailwind**, and a **5-tab live-formula Excel workbook export (`.xlsx`)**.

## Key Principles
1. **Auditability & Financial Correctness:** Every standardized line item carries US-GAAP tag provenance, filing form, filing date, accession number, and a direct `sec.gov` filing link.
2. **100% Pure Calculation Engine:** `valuation.domain` and `valuation.engine` contain zero web, HTTP, database, or Excel imports.
3. **100% Live Excel Formulas:** All totals, ratios, EV bridges, WACC, 5-year UFCFs, terminal values, cross-checks, and both 5×5 sensitivity matrices are live classic Excel formulas with Wall Street font coloring (**Blue** inputs, **Black** formulas, **Green** cross-sheet links).
4. **Strict Unit Consistency:** All monetary statement figures normalized to USD Millions (`$M`), share counts in Millions, per-share prices in USD (`$`).

## Modeling Conventions
- **Enterprise Value Bridge:** Cash includes Cash & Equivalents + Short-Term Marketable Securities; ASC 842 Operating Leases are **excluded** from Debt by default with a live toggle in UI and Excel (and disclosed in the Audit Log).
- **DCF Base & Discounting:** LTM base year (`10-K + YTD 10-Q − Prior YTD 10-Q`), Mid-Year discounting ON (toggleable), GAAP EBIT (no SBC add-back; SBC shown as memo line).
- **Comps:** 100% SEC-audited LTM multiples; peer summary statistics (25th / Median / Mean / 75th) strictly exclude the target company.

## Quick Start
1. Copy `.env.example` to `.env` and set a real `SEC_USER_AGENT="Your Name your.email@example.com"`.
2. Backend setup:
   ```powershell
   cd backend
   uv venv --python 3.10
   uv pip install -e ".[dev]"
   ```
3. Frontend setup:
   ```powershell
   cd frontend
   npm install
   npm run build
   ```
4. Launch:
   ```powershell
   .\run.ps1
   ```
   Open `http://127.0.0.1:8000`.

## Automated Verification Suite
```powershell
cd backend
uv run pytest tests/unit -v                     # Pure math & architecture purity
uv run pytest tests/integration -v -m integration  # Live AAPL, COST, MSFT E2E checks
uv run pytest tests/excel -v -m excel           # Static formula + live Excel COM parity audit
```
