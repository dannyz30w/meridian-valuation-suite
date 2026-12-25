import React from 'react';
import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react';
import { ValuationPackage } from '../types';
import { fmtCompactB, fmtPct, fmtPrice } from '../utils/format';

interface KpiRibbonProps {
  pkg: ValuationPackage;
  onOpenAudit: () => void;
}

export const KpiRibbon: React.FC<KpiRibbonProps> = ({ pkg, onOpenAudit }) => {
  const { ev_bridge: ev, dcf, market, audit_log } = pkg;
  const warnings = audit_log.filter((a) => a.severity === 'WARNING').length;
  const errors = audit_log.filter((a) => a.severity === 'ERROR').length;
  const avgDcfPrice =
    (dcf.perpetuity_growth_result.implied_share_price + dcf.exit_multiple_result.implied_share_price) / 2;
  const avgUpside = avgDcfPrice / market.price - 1;

  const cards = [
    {
      label: 'Share Price',
      value: fmtPrice(market.price),
      sub: `Live · ${market.currency}`,
    },
    {
      label: 'Market Cap',
      value: fmtCompactB(ev.market_cap),
      sub: `${ev.diluted_shares_m.toLocaleString('en-US', { maximumFractionDigits: 1 })}M dil. sh.`,
    },
    {
      label: 'Enterprise Value',
      value: fmtCompactB(ev.enterprise_value),
      sub: `Net Debt ${fmtCompactB(ev.net_debt)}`,
    },
    {
      label: 'WACC',
      value: fmtPct(dcf.wacc.wacc, 2),
      sub: `Rf ${fmtPct(dcf.wacc.risk_free_rate, 2)} · β ${dcf.wacc.beta.toFixed(2)}`,
    },
    {
      label: 'DCF Implied (PGM / Exit)',
      value: `${fmtPrice(dcf.perpetuity_growth_result.implied_share_price)} / ${fmtPrice(
        dcf.exit_multiple_result.implied_share_price
      )}`,
      sub: `${avgUpside >= 0 ? '+' : ''}${fmtPct(avgUpside, 1)} vs. mkt (avg)`,
      accent: avgUpside >= 0 ? 'text-emerald-700' : 'text-rose-700',
    },
  ];

  return (
    <div className="border-b border-slate-200 bg-white">
      <div className="mx-auto grid max-w-[1440px] grid-cols-2 gap-3 px-4 py-3 md:grid-cols-6">
        {cards.map((c) => (
          <div key={c.label} className="rounded border border-slate-200 bg-slate-50/60 px-3 py-2">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{c.label}</div>
            <div className={`num mt-0.5 text-sm font-bold text-slate-900 ${c.accent || ''}`}>{c.value}</div>
            <div className="mt-0.5 truncate text-[11px] text-slate-500">{c.sub}</div>
          </div>
        ))}

        {/* Audit Health Card */}
        <button
          type="button"
          onClick={onOpenAudit}
          className={`flex flex-col justify-between rounded border px-3 py-2 text-left transition hover:shadow-sm ${
            errors > 0
              ? 'border-rose-300 bg-rose-50'
              : warnings > 0
              ? 'border-amber-300 bg-amber-50'
              : 'border-emerald-300 bg-emerald-50'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-600">Audit Health</span>
            {errors > 0 ? (
              <ShieldAlert className="h-3.5 w-3.5 text-rose-600" />
            ) : warnings > 0 ? (
              <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
            ) : (
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            )}
          </div>
          <div
            className={`num mt-0.5 text-sm font-bold ${
              errors > 0 ? 'text-rose-800' : warnings > 0 ? 'text-amber-800' : 'text-emerald-800'
            }`}
          >
            {errors} Err · {warnings} Warn
          </div>
          <div className="mt-0.5 text-[11px] font-medium text-slate-600 underline decoration-dotted">
            Inspect Audit Log →
          </div>
        </button>
      </div>
    </div>
  );
};
