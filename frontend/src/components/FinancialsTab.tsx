import React, { useState } from 'react';
import { CellValue, ValuationPackage } from '../types';
import { fmtSharesM, fmtUsdM } from '../utils/format';

interface FinancialsTabProps {
  pkg: ValuationPackage;
  onInspectCell: (statement: string, period: string, data: CellValue) => void;
}

type StmtKey = 'is' | 'bs' | 'cf';

const ROWS: Record<StmtKey, { field: string; label: string; bold?: boolean; indent?: boolean; shares?: boolean }[]> = {
  is: [
    { field: 'revenue', label: 'Total Revenue', bold: true },
    { field: 'cogs', label: 'Cost of Revenue (COGS)', indent: true },
    { field: 'gross_profit', label: 'Gross Profit', bold: true },
    { field: 'rd_expense', label: 'Research & Development', indent: true },
    { field: 'sga_expense', label: 'Selling, General & Admin', indent: true },
    { field: 'other_opex', label: 'Other Operating Expense / (Inc.)', indent: true },
    { field: 'ebit', label: 'Operating Income (EBIT)', bold: true },
    { field: 'interest_expense', label: 'Interest Expense', indent: true },
    { field: 'pretax_income', label: 'Income Before Taxes (EBT)' },
    { field: 'tax_expense', label: 'Income Tax Expense', indent: true },
    { field: 'net_income', label: 'Net Income', bold: true },
    { field: 'diluted_shares', label: 'Diluted Shares (M)', shares: true },
    { field: 'da_memo', label: 'Memo: D&A (from Cash Flow)', indent: true },
    { field: 'ebitda_memo', label: 'Memo: EBITDA (GAAP EBIT + D&A)', bold: true },
    { field: 'sbc_memo', label: 'Memo: Stock-Based Comp (not added back)', indent: true },
  ],
  bs: [
    { field: 'cash_and_equivalents', label: 'Cash & Cash Equivalents', indent: true },
    { field: 'short_term_investments', label: 'ST Marketable Securities', indent: true },
    { field: 'total_cash_and_st_investments', label: 'Total Cash & ST Investments', bold: true },
    { field: 'accounts_receivable', label: 'Accounts Receivable, Net', indent: true },
    { field: 'inventory', label: 'Inventories', indent: true },
    { field: 'other_current_assets', label: 'Other Current Assets', indent: true },
    { field: 'total_current_assets', label: 'Total Current Assets', bold: true },
    { field: 'ppe_net', label: 'PP&E, Net', indent: true },
    { field: 'goodwill_and_intangibles', label: 'Goodwill & Intangibles', indent: true },
    { field: 'other_noncurrent_assets', label: 'Other Non-Current Assets', indent: true },
    { field: 'total_assets', label: 'Total Assets', bold: true },
    { field: 'accounts_payable', label: 'Accounts Payable', indent: true },
    { field: 'accrued_liabilities', label: 'Accrued Liabilities', indent: true },
    { field: 'short_term_debt', label: 'Short-Term & Current Debt', indent: true },
    { field: 'other_current_liabilities', label: 'Other Current Liabilities', indent: true },
    { field: 'total_current_liabilities', label: 'Total Current Liabilities', bold: true },
    { field: 'long_term_debt', label: 'Long-Term Debt (Noncurrent)', indent: true },
    { field: 'other_noncurrent_liabilities', label: 'Other Non-Current Liabilities', indent: true },
    { field: 'total_liabilities', label: 'Total Liabilities', bold: true },
    { field: 'preferred_stock', label: 'Preferred Stock', indent: true },
    { field: 'minority_interest', label: 'Minority Interest', indent: true },
    { field: 'stockholders_equity', label: "Stockholders' Equity", bold: true },
    { field: 'total_liabilities_and_equity', label: 'Total Liabilities & Equity', bold: true },
    { field: 'balance_check_diff', label: 'Balance Check (A − L&E)' },
    { field: 'operating_lease_current', label: 'Memo: Op. Lease Liab. (Current)', indent: true },
    { field: 'operating_lease_noncurrent', label: 'Memo: Op. Lease Liab. (Noncurrent)', indent: true },
    { field: 'total_debt_excl_leases', label: 'Memo: Total Debt (Excl. Leases)', bold: true },
    { field: 'total_debt_incl_leases', label: 'Memo: Total Debt (Incl. Leases)' },
    { field: 'operating_nwc', label: 'Memo: Operating NWC', bold: true },
  ],
  cf: [
    { field: 'net_income', label: 'Net Income', indent: true },
    { field: 'da', label: 'Depreciation & Amortization', indent: true },
    { field: 'sbc', label: 'Stock-Based Compensation', indent: true },
    { field: 'other_operating_cf', label: 'Working Capital & Other Non-Cash', indent: true },
    { field: 'cfo', label: 'Cash Flow from Operations (CFO)', bold: true },
    { field: 'capex', label: 'Capital Expenditures (Magnitude)', indent: true },
    { field: 'levered_fcf', label: 'Levered FCF (CFO − CapEx)', bold: true },
    { field: 'acquisitions_and_other_investing', label: 'Acquisitions & Other Investing', indent: true },
    { field: 'cfi', label: 'Cash Flow from Investing (CFI)', bold: true },
    { field: 'debt_issuance_repayment', label: 'Net Debt Issuance / (Repayment)', indent: true },
    { field: 'share_repurchases', label: 'Share Repurchases', indent: true },
    { field: 'dividends_paid', label: 'Dividends Paid', indent: true },
    { field: 'cff', label: 'Cash Flow from Financing (CFF)', bold: true },
  ],
};

const DOT_COLOR: Record<string, string> = {
  SEC_XBRL: 'bg-emerald-500',
  SEC_COMPOSITE: 'bg-blue-500',
  LTM_COMPUTED: 'bg-indigo-500',
  DERIVED: 'bg-slate-400',
  FALLBACK: 'bg-amber-500',
  MISSING: 'bg-rose-400',
};

export const FinancialsTab: React.FC<FinancialsTabProps> = ({ pkg, onInspectCell }) => {
  const [stmt, setStmt] = useState<StmtKey>('is');
  const fin = pkg.financials;
  const map =
    stmt === 'is' ? fin.income_statement : stmt === 'bs' ? fin.balance_sheet : fin.cash_flow;
  const stmtLabel =
    stmt === 'is' ? 'Income Statement' : stmt === 'bs' ? 'Balance Sheet' : 'Cash Flow Statement';

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex rounded-lg border border-slate-300 bg-white p-0.5 shadow-sm">
          {([
            ['is', 'Income Statement'],
            ['bs', 'Balance Sheet'],
            ['cf', 'Cash Flow'],
          ] as [StmtKey, string][]).map(([k, lbl]) => (
            <button
              key={k}
              type="button"
              onClick={() => setStmt(k)}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                stmt === k ? 'bg-navy-800 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-600">
          <span className="font-medium">Click any cell to trace SEC filing:</span>
          {[
            ['SEC_XBRL', 'SEC XBRL'],
            ['LTM_COMPUTED', 'LTM Stitched'],
            ['SEC_COMPOSITE', 'Composite'],
            ['FALLBACK', 'Fallback'],
          ].map(([k, lbl]) => (
            <span key={k} className="flex items-center gap-1">
              <span className={`inline-block h-2 w-2 rounded-full ${DOT_COLOR[k]}`} />
              {lbl}
            </span>
          ))}
        </div>
      </div>

      <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="border-b border-slate-200 bg-navy-800 text-white">
              <tr>
                <th className="px-4 py-2.5 text-left font-semibold">Line Item ($ Millions)</th>
                {fin.periods.map((p) => (
                  <th key={p.label} className="px-3 py-2 text-right font-semibold">
                    <div>{p.label}</div>
                    <div className="font-mono text-[10px] font-normal text-blue-200">{p.period_end}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {ROWS[stmt].map((row) => (
                <tr key={row.field} className={row.bold ? 'bg-slate-50 font-semibold' : 'hover:bg-slate-50/70'}>
                  <td className={`px-4 py-1.5 ${row.indent ? 'pl-7 text-slate-600' : 'text-slate-900'}`}>
                    {row.label}
                  </td>
                  {fin.periods.map((p) => {
                    const cv = map[p.label]?.[row.field];
                    if (!cv) {
                      return (
                        <td key={p.label} className="num px-3 py-1.5 text-right text-slate-400">
                          —
                        </td>
                      );
                    }
                    const disp = row.shares ? fmtSharesM(cv.value) : fmtUsdM(cv.value, false);
                    return (
                      <td key={p.label} className="px-1 py-0.5 text-right">
                        <button
                          type="button"
                          onClick={() => onInspectCell(stmtLabel, p.label, cv)}
                          title={`${cv.source_type} — Click to inspect SEC filing`}
                          className="group inline-flex w-full items-center justify-end gap-1.5 rounded px-2 py-1 hover:bg-blue-50 hover:text-blue-800"
                        >
                          <span className="num">{disp}</span>
                          <span
                            className={`h-1.5 w-1.5 shrink-0 rounded-full opacity-75 group-hover:opacity-100 ${
                              DOT_COLOR[cv.source_type] || 'bg-slate-300'
                            }`}
                          />
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
