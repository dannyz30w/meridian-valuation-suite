import React, { useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { Severity, ValuationPackage } from '../types';
import { fmtPct } from '../utils/format';

interface AuditLogTabProps {
  pkg: ValuationPackage;
}

export const AuditLogTab: React.FC<AuditLogTabProps> = ({ pkg }) => {
  const [filter, setFilter] = useState<'ALL' | Severity>('ALL');
  const [search, setSearch] = useState('');

  const filtered = pkg.audit_log.filter((a) => {
    if (filter !== 'ALL' && a.severity !== filter) return false;
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      a.message.toLowerCase().includes(q) ||
      a.category.toLowerCase().includes(q) ||
      (a.line_item || '').toLowerCase().includes(q)
    );
  });

  const ltm =
    pkg.financials.periods.find((p) => p.is_ltm)?.label ||
    pkg.financials.periods[pkg.financials.periods.length - 1]?.label ||
    'LTM';
  const provRows = [
    ...Object.entries(pkg.financials.income_statement[ltm] || {}).map(([k, v]) => ({ stmt: 'IS', k, v })),
    ...Object.entries(pkg.financials.balance_sheet[ltm] || {}).map(([k, v]) => ({ stmt: 'BS', k, v })),
    ...Object.entries(pkg.financials.cash_flow[ltm] || {}).map(([k, v]) => ({ stmt: 'CF', k, v })),
  ];

  return (
    <div className="space-y-4">
      {/* Data Source Diagnostics */}
      <section className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs shadow-sm">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            SEC Entity Classification
          </div>
          <div className="mt-1 font-bold text-navy-900">CIK {pkg.financials.cik}</div>
          <div className="text-slate-600">
            SIC {pkg.financials.sic || 'N/A'} — {pkg.financials.sic_description || 'N/A'}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs shadow-sm">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Risk-Free Rate (10Y Treasury)
          </div>
          <div className="num mt-1 font-bold text-navy-900">{fmtPct(pkg.market.risk_free_rate, 2)}</div>
          <div className="text-slate-600">
            {pkg.market.risk_free_source} ({pkg.market.risk_free_date || 'latest'})
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs shadow-sm">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Beta & OLS Cross-Check
          </div>
          <div className="num mt-1 font-bold text-navy-900">
            β Used: {pkg.market.beta_used.toFixed(3)}{' '}
            {pkg.market.ols_beta !== null && (
              <span className="font-normal text-slate-500">
                (OLS vs SPY: {pkg.market.ols_beta.toFixed(3)})
              </span>
            )}
          </div>
          <div className="truncate text-slate-600">{pkg.market.beta_source}</div>
        </div>
      </section>

      {/* Audit Entries */}
      <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-navy-800 px-4 py-2.5 text-white">
          <span className="text-xs font-semibold uppercase tracking-wider">
            Warnings, Fallbacks & Accounting Checks ({filtered.length})
          </span>
          <div className="flex items-center gap-2">
            {(['ALL', 'WARNING', 'INFO', 'ERROR'] as const).map((lvl) => (
              <button
                key={lvl}
                type="button"
                onClick={() => setFilter(lvl)}
                className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                  filter === lvl ? 'bg-white text-navy-900' : 'bg-navy-700 text-blue-100 hover:bg-navy-600'
                }`}
              >
                {lvl}
              </button>
            ))}
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter log..."
              className="h-6 w-36 rounded bg-slate-800 px-2 text-[11px] text-white placeholder-slate-400 focus:outline-none"
            />
          </div>
        </div>
        <div className="divide-y divide-slate-100 text-xs">
          {filtered.length === 0 ? (
            <div className="p-4 text-center text-slate-500">No entries match the current filter.</div>
          ) : (
            filtered.map((a, idx) => (
              <div key={idx} className="grid grid-cols-1 gap-1 px-4 py-2.5 md:grid-cols-12 md:items-center">
                <div className="md:col-span-1">
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                      a.severity === 'ERROR'
                        ? 'bg-rose-100 text-rose-800'
                        : a.severity === 'WARNING'
                        ? 'bg-amber-100 text-amber-800'
                        : 'bg-emerald-100 text-emerald-800'
                    }`}
                  >
                    {a.severity}
                  </span>
                </div>
                <div className="font-mono text-[11px] font-semibold text-slate-700 md:col-span-2">
                  {a.category}
                </div>
                <div className="text-slate-600 md:col-span-2">
                  {a.line_item || '—'} {a.period ? `(${a.period})` : ''}
                </div>
                <div className="text-slate-800 md:col-span-7">{a.message}</div>
              </div>
            ))
          )}
        </div>
      </section>

      {/* Full LTM XBRL Provenance Table */}
      <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 bg-slate-100 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-navy-900">
          {ltm === 'LTM' ? 'LTM' : `LTM (${ltm})`} XBRL Tag Provenance Ledger
        </div>
        <div className="max-h-[380px] overflow-auto">
          <table className="w-full text-xs">
            <thead className="sticky top-0 border-b border-slate-200 bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2 text-left">Stmt</th>
                <th className="px-3 py-2 text-left">Line Item</th>
                <th className="px-3 py-2 text-left">Source</th>
                <th className="px-3 py-2 text-left">US-GAAP Tag(s)</th>
                <th className="px-3 py-2 text-left">Filing</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {provRows.map(({ stmt, k, v }) => {
                const tags = Array.from(new Set(v.filings.map((f) => f.tag))).join(', ');
                const first = v.filings[0];
                return (
                  <tr key={`${stmt}-${k}`} className="hover:bg-slate-50">
                    <td className="px-3 py-1.5 font-mono text-[11px] font-semibold text-slate-600">{stmt}</td>
                    <td className="px-3 py-1.5 font-medium text-slate-900">{v.concept_label || k}</td>
                    <td className="px-3 py-1.5 font-mono text-[10px] text-slate-600">{v.source_type}</td>
                    <td className="max-w-[320px] truncate px-3 py-1.5 font-mono text-[10px] text-navy-800">
                      {tags || '—'}
                    </td>
                    <td className="px-3 py-1.5">
                      {first ? (
                        <a
                          href={first.sec_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[11px] font-semibold text-blue-700 hover:underline"
                        >
                          {first.form} ({first.filed}) <ExternalLink className="h-3 w-3" />
                        </a>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
