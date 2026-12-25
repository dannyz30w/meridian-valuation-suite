import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertTriangle, CheckCircle2, RotateCcw } from 'lucide-react';
import { LBOAssumptions, SensitivityGrid, ValuationPackage } from '../types';
import { fmtCompactB, fmtMult, fmtPct, fmtPrice, fmtUsdM } from '../utils/format';

interface LboTabProps {
  pkg: ValuationPackage;
  assumptions: LBOAssumptions;
  onUpdateAssumptions: (next: LBOAssumptions) => void;
  onResetDefaults: () => void;
  error: string | null;
}

const NumInput: React.FC<{
  value: number;
  onChange: (v: number) => void;
  step?: number;
  pct?: boolean;
  decimals?: number;
}> = ({ value, onChange, step = 0.25, pct = false, decimals = 2 }) => (
  <input
    type="number"
    step={step}
    value={Number((pct ? value * 100 : value).toFixed(decimals))}
    onChange={(e) => {
      const parsed = parseFloat(e.target.value);
      if (!Number.isNaN(parsed)) onChange(pct ? parsed / 100 : parsed);
    }}
    className="input-blue w-20 rounded px-1.5 py-0.5 text-right text-xs font-semibold"
  />
);

const LboHeatmap: React.FC<{
  grid: SensitivityGrid;
  isIrr: boolean;
}> = ({ grid, isIrr }) => {
  const cellBg = (val: number | null, isCenter: boolean) => {
    if (isCenter) return 'bg-violet-100 ring-2 ring-inset ring-violet-700 font-bold text-slate-900';
    if (val === null) return 'bg-slate-100 text-slate-400';
    if (isIrr) {
      if (val >= 0.25) return 'bg-emerald-200/80 text-emerald-950';
      if (val >= 0.20) return 'bg-emerald-100 text-emerald-900';
      if (val >= 0.15) return 'bg-amber-50 text-amber-900';
      if (val >= 0.10) return 'bg-rose-50 text-rose-900';
      return 'bg-rose-200/70 text-rose-950';
    }
    if (val >= 3.0) return 'bg-emerald-200/80 text-emerald-950';
    if (val >= 2.5) return 'bg-emerald-100 text-emerald-900';
    if (val >= 2.0) return 'bg-amber-50 text-amber-900';
    return 'bg-rose-100 text-rose-900';
  };

  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
      <div className="border-b border-slate-200 bg-slate-100 px-3 py-2 text-xs font-semibold text-navy-900">
        {grid.title}
      </div>
      <div className="overflow-x-auto p-2">
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr>
              <th className="border border-slate-200 bg-slate-100 px-2 py-1.5 text-[10px] font-semibold uppercase text-slate-600">
                Prem \ Exit Mult
              </th>
              {grid.col_values.map((cv, ci) => (
                <th
                  key={ci}
                  className={`num border border-slate-200 px-2 py-1.5 text-center font-semibold ${
                    ci === grid.center_col ? 'bg-violet-50 text-violet-800' : 'bg-slate-100 text-slate-700'
                  }`}
                >
                  {cv.toFixed(1)}x
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.row_values.map((rv, ri) => (
              <tr key={ri}>
                <td
                  className={`num border border-slate-200 px-2 py-1.5 text-center font-semibold ${
                    ri === grid.center_row ? 'bg-violet-50 text-violet-800' : 'bg-slate-100 text-slate-700'
                  }`}
                >
                  {fmtPct(rv, 0)}
                </td>
                {grid.values[ri].map((val, ci) => {
                  const isCenter = ri === grid.center_row && ci === grid.center_col;
                  return (
                    <td
                      key={ci}
                      className={`num border border-slate-200 px-2 py-1.5 text-right ${cellBg(val, isCenter)}`}
                    >
                      {val === null ? 'NM' : isIrr ? fmtPct(val, 1) : `${val.toFixed(2)}x`}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const LboTab: React.FC<LboTabProps> = ({
  pkg,
  assumptions,
  onUpdateAssumptions,
  onResetDefaults,
  error,
}) => {
  const { lbo } = pkg;
  const su = lbo.sources_and_uses;
  const vc = lbo.value_creation;
  const atp = lbo.ability_to_pay;
  const y5 = lbo.schedule[lbo.schedule.length - 1];

  const setField = <K extends keyof LBOAssumptions>(k: K, val: LBOAssumptions[K]) => {
    onUpdateAssumptions({ ...assumptions, [k]: val });
  };

  const vcChartData = [
    { name: 'EBITDA Growth', value: vc.ebitda_growth_contribution, fill: '#1B365D' },
    { name: 'Multiple Exp.', value: vc.multiple_expansion_contribution, fill: '#0D9488' },
    { name: 'De-lev. (Net Fees)', value: vc.deleveraging_contribution, fill: '#7C3AED' },
    { name: 'Total Gain', value: vc.total_equity_gain, fill: '#059669' },
  ];

  const kpis = [
    {
      label: '5-Year Sponsor IRR',
      val: lbo.irr !== null ? fmtPct(lbo.irr, 1) : 'NM',
      sub: 'PE hurdle: ~20.0%',
      accent: lbo.irr !== null && lbo.irr >= 0.2 ? 'text-emerald-700' : lbo.irr !== null && lbo.irr >= 0.15 ? 'text-amber-700' : 'text-rose-700',
    },
    {
      label: 'Multiple of Money (MoM)',
      val: lbo.mom !== null ? `${lbo.mom.toFixed(2)}x` : 'NM',
      sub: `Exit Eq ${fmtCompactB(lbo.exit_sponsor_equity)}`,
    },
    {
      label: 'Entry EV / EBITDA',
      val: fmtMult(su.implied_entry_ev_ebitda),
      sub: `Offer ${fmtPrice(su.offer_share_price)}`,
    },
    {
      label: 'Sponsor Equity Check',
      val: fmtCompactB(su.sponsor_equity),
      sub: `${fmtPct(su.equity_pct_of_cap, 1)} Equity / ${fmtPct(su.debt_pct_of_cap, 1)} Debt`,
    },
    {
      label: 'Yr 5 Debt / EBITDA',
      val: fmtMult(y5?.total_leverage),
      sub: `Exit Debt ${fmtCompactB(lbo.exit_total_debt)}`,
    },
    {
      label: 'Ability-to-Pay (20% IRR)',
      val: fmtPrice(atp.irr_20_price),
      sub: `15%: ${fmtPrice(atp.irr_15_price)} · 25%: ${fmtPrice(atp.irr_25_price)}`,
      accent: 'text-violet-800',
    },
  ];

  return (
    <div className="space-y-4">
      {error && (
        <div className="rounded border border-rose-300 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800">
          {error}
        </div>
      )}
      {lbo.feasibility_note && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <span>{lbo.feasibility_note}</span>
        </div>
      )}

      {/* Headline PE Returns Strip */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        {kpis.map((k) => (
          <div key={k.label} className="rounded-lg border border-slate-200 bg-white px-3 py-2.5 shadow-sm">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{k.label}</div>
            <div className={`num mt-0.5 text-base font-bold text-slate-900 ${k.accent || ''}`}>{k.val}</div>
            <div className="mt-0.5 truncate text-[11px] text-slate-500">{k.sub}</div>
          </div>
        ))}
      </div>

      {/* Assumptions Panel */}
      <section className="rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-200 bg-violet-900 px-4 py-2.5 text-white">
          <span className="text-xs font-semibold uppercase tracking-wider">
            LBO Transaction & Debt Assumptions (Blue = Editable · Non-Circular BOP Interest)
          </span>
          <button
            type="button"
            onClick={onResetDefaults}
            className="flex items-center gap-1 rounded bg-violet-800 px-2 py-0.5 text-[11px] font-medium text-violet-100 hover:bg-violet-700"
          >
            <RotateCcw className="h-3 w-3" /> Reset Defaults
          </button>
        </div>
        <div className="grid grid-cols-2 gap-x-5 gap-y-2.5 p-4 text-xs sm:grid-cols-4 lg:grid-cols-6">
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Offer Premium %</span>
            <NumInput value={assumptions.offer_premium_pct} pct step={2.5} decimals={1} onChange={(v) => setField('offer_premium_pct', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Exit EV/EBITDA (x)</span>
            <NumInput value={assumptions.exit_ebitda_multiple} step={0.5} decimals={1} onChange={(v) => setField('exit_ebitda_multiple', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Senior Debt (x)</span>
            <NumInput value={assumptions.senior_debt_ebitda} step={0.25} decimals={2} onChange={(v) => setField('senior_debt_ebitda', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Sub / Mezz Debt (x)</span>
            <NumInput value={assumptions.sub_debt_ebitda} step={0.25} decimals={2} onChange={(v) => setField('sub_debt_ebitda', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Senior Rate %</span>
            <NumInput value={assumptions.senior_interest_rate} pct step={0.25} onChange={(v) => setField('senior_interest_rate', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Sub. Rate %</span>
            <NumInput value={assumptions.sub_interest_rate} pct step={0.25} onChange={(v) => setField('sub_interest_rate', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Mandatory Amort %</span>
            <NumInput value={assumptions.mandatory_amort_pct} pct step={1.0} decimals={1} onChange={(v) => setField('mandatory_amort_pct', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Tx Fee % of EV</span>
            <NumInput value={assumptions.tx_fee_pct} pct step={0.25} onChange={(v) => setField('tx_fee_pct', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Fin Fee % of Debt</span>
            <NumInput value={assumptions.fin_fee_pct} pct step={0.25} onChange={(v) => setField('fin_fee_pct', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Min Cash % Rev</span>
            <NumInput value={assumptions.min_cash_pct_rev} pct step={0.5} decimals={1} onChange={(v) => setField('min_cash_pct_rev', v)} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Tax Rate %</span>
            <NumInput value={assumptions.tax_rate} pct step={0.5} decimals={1} onChange={(v) => setField('tax_rate', v)} />
          </label>
          <label className="flex items-center gap-2 pt-4">
            <input
              type="checkbox"
              checked={assumptions.cash_sweep_enabled}
              onChange={(e) => setField('cash_sweep_enabled', e.target.checked)}
              className="h-4 w-4 rounded accent-violet-700"
            />
            <span className="font-medium text-slate-700">Cash Sweep ON</span>
          </label>
        </div>
      </section>

      {/* Sources & Uses + Value Creation Bridge */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <section className="rounded-lg border border-slate-200 bg-white shadow-sm lg:col-span-6">
          <div className="flex items-center justify-between border-b border-slate-200 bg-navy-800 px-4 py-2 text-white">
            <span className="text-xs font-semibold uppercase tracking-wider">Sources & Uses of Funds ($M)</span>
            <span className="flex items-center gap-1 rounded bg-emerald-600/90 px-2 py-0.5 text-[10px] font-semibold">
              <CheckCircle2 className="h-3 w-3" /> Check: {fmtUsdM(su.sources_minus_uses)}
            </span>
          </div>
          <div className="grid grid-cols-2 divide-x divide-slate-200 text-xs">
            <div className="p-3">
              <div className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">Sources</div>
              <div className="space-y-1.5">
                <div className="flex justify-between"><span>Target Cash Applied</span><span className="num">{fmtUsdM(su.target_cash_applied)}</span></div>
                <div className="flex justify-between"><span>Senior Term Loan</span><span className="num">{fmtUsdM(su.senior_debt_raised)}</span></div>
                <div className="flex justify-between"><span>Sub. / Mezz Debt</span><span className="num">{fmtUsdM(su.sub_debt_raised)}</span></div>
                <div className="flex justify-between font-semibold"><span>Sponsor Equity</span><span className="num">{fmtUsdM(su.sponsor_equity)}</span></div>
                <div className="flex justify-between border-t-2 border-navy-800 pt-1.5 font-bold text-navy-900">
                  <span>Total Sources</span><span className="num">{fmtUsdM(su.total_sources)}</span>
                </div>
              </div>
            </div>
            <div className="p-3">
              <div className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">Uses</div>
              <div className="space-y-1.5">
                <div className="flex justify-between"><span>Purchase Equity</span><span className="num">{fmtUsdM(su.purchase_equity_value)}</span></div>
                <div className="flex justify-between"><span>Refi Debt/Pref/MI</span><span className="num">{fmtUsdM(su.refinance_debt_pref_mi)}</span></div>
                <div className="flex justify-between"><span>Min. Balance Sheet Cash</span><span className="num">{fmtUsdM(su.min_cash_required)}</span></div>
                <div className="flex justify-between"><span>Tx & Financing Fees</span><span className="num">{fmtUsdM(su.transaction_fees + su.financing_fees)}</span></div>
                <div className="flex justify-between border-t-2 border-navy-800 pt-1.5 font-bold text-navy-900">
                  <span>Total Uses</span><span className="num">{fmtUsdM(su.total_uses)}</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="rounded-lg border border-slate-200 bg-white shadow-sm lg:col-span-6">
          <div className="flex items-center justify-between border-b border-slate-200 bg-navy-800 px-4 py-2 text-white">
            <span className="text-xs font-semibold uppercase tracking-wider">Equity Value Creation Bridge ($M)</span>
            <span className="font-mono text-[10px] text-blue-200">
              Diff: {fmtUsdM(vc.bridge_reconciliation_diff)}
            </span>
          </div>
          <div className="h-[190px] p-3">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={vcChartData} margin={{ top: 8, right: 16, left: 10, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#334155' }} />
                <YAxis tickFormatter={(v) => `$${(v / 1000).toFixed(0)}B`} tick={{ fontSize: 10, fill: '#475569' }} />
                <Tooltip formatter={(val: number) => [fmtUsdM(val), 'Contribution']} />
                <Bar dataKey="value" radius={[3, 3, 0, 0]} isAnimationActive={false}>
                  {vcChartData.map((d, i) => (
                    <Cell key={i} fill={d.value < 0 ? '#E11D48' : d.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* 5-Year Operating & Cash Sweep Debt Schedule */}
      <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 bg-navy-800 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-white">
          5-Year Debt Paydown & Cash Sweep Schedule ($M)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="border-b border-slate-200 bg-slate-100 text-slate-700">
              <tr>
                <th className="px-3 py-2 text-left font-semibold">Line Item ($M)</th>
                {lbo.schedule.map((y) => (
                  <th key={y.year_index} className="px-3 py-2 text-right font-semibold">{y.label}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {[
                { lbl: 'EBITDA', fn: (y: typeof y5) => fmtUsdM(y.ebitda), bold: true },
                { lbl: 'Interest Expense (BOP)', fn: (y: typeof y5) => fmtUsdM(y.interest_expense) },
                { lbl: 'Cash Taxes', fn: (y: typeof y5) => fmtUsdM(y.cash_taxes) },
                { lbl: 'Net Income', fn: (y: typeof y5) => fmtUsdM(y.net_income) },
                { lbl: 'CFADS (Cash Avail. for Debt Svc)', fn: (y: typeof y5) => fmtUsdM(y.cfads), bold: true },
                { lbl: 'Mandatory Senior Amortization', fn: (y: typeof y5) => fmtUsdM(y.mandatory_amort) },
                { lbl: 'Optional Senior Cash Sweep', fn: (y: typeof y5) => fmtUsdM(y.optional_prepayment) },
                { lbl: 'Revolver Draw / (Paydown)', fn: (y: typeof y5) => fmtUsdM(y.revolver_draw_paydown) },
                { lbl: 'Ending Senior Term Loan', fn: (y: typeof y5) => fmtUsdM(y.eop_senior_debt) },
                { lbl: 'Ending Subordinated Debt', fn: (y: typeof y5) => fmtUsdM(y.eop_sub_debt) },
                { lbl: 'Ending Total Debt', fn: (y: typeof y5) => fmtUsdM(y.eop_total_debt), bold: true },
                { lbl: 'Ending Cash Balance', fn: (y: typeof y5) => fmtUsdM(y.eop_cash) },
                { lbl: 'Total Debt / EBITDA', fn: (y: typeof y5) => fmtMult(y.total_leverage) },
                { lbl: 'EBITDA / Interest Coverage', fn: (y: typeof y5) => fmtMult(y.interest_coverage) },
              ].map((row) => (
                <tr key={row.lbl} className={row.bold ? 'bg-slate-50 font-semibold text-navy-900' : 'hover:bg-slate-50/70'}>
                  <td className="px-3 py-1.5">{row.lbl}</td>
                  {lbo.schedule.map((y) => (
                    <td key={y.year_index} className="num px-3 py-1.5 text-right">{row.fn(y)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Dual 5x5 Sensitivity Heatmaps */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <LboHeatmap grid={lbo.sensitivity_irr} isIrr={true} />
        <LboHeatmap grid={lbo.sensitivity_mom} isIrr={false} />
      </div>
    </div>
  );
};
