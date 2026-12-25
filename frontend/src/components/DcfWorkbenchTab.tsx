import React from 'react';
import { RotateCcw } from 'lucide-react';
import { DCFAssumptions, ScenarioCaseId, SensitivityGrid, ValuationPackage } from '../types';
import { fmtMult, fmtPct, fmtPrice, fmtUsdM } from '../utils/format';

interface DcfWorkbenchTabProps {
  pkg: ValuationPackage;
  assumptions: DCFAssumptions;
  activeCase: ScenarioCaseId;
  onSelectScenario: (caseId: ScenarioCaseId) => void;
  onUpdateAssumptions: (next: DCFAssumptions) => void;
  onResetDefaults: () => void;
  recalcError: string | null;
}

const PctInput: React.FC<{
  value: number;
  onChange: (val: number) => void;
  step?: number;
  decimals?: number;
}> = ({ value, onChange, step = 0.25, decimals = 2 }) => (
  <input
    type="number"
    step={step}
    value={Number((value * 100).toFixed(decimals))}
    onChange={(e) => {
      const parsed = parseFloat(e.target.value);
      if (!Number.isNaN(parsed)) onChange(parsed / 100);
    }}
    className="input-blue w-20 rounded px-1.5 py-0.5 text-right text-xs font-semibold"
  />
);

const HeatmapTable: React.FC<{
  grid: SensitivityGrid;
  currentPrice: number;
  isMultipleCol: boolean;
}> = ({ grid, currentPrice, isMultipleCol }) => {
  const cellBg = (val: number | null, isCenter: boolean) => {
    if (isCenter) return 'bg-blue-100 ring-2 ring-inset ring-blue-700 font-bold text-navy-900';
    if (val === null) return 'bg-slate-100 text-slate-400';
    const diff = val / currentPrice - 1;
    if (diff >= 0.2) return 'bg-emerald-200/80 text-emerald-950';
    if (diff >= 0.05) return 'bg-emerald-100 text-emerald-900';
    if (diff > -0.05) return 'bg-slate-50 text-slate-900';
    if (diff > -0.2) return 'bg-rose-100 text-rose-900';
    return 'bg-rose-200/80 text-rose-950';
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
                {grid.row_label} \ {isMultipleCol ? 'Exit Mult' : 'g'}
              </th>
              {grid.col_values.map((cv, ci) => (
                <th
                  key={ci}
                  className={`num border border-slate-200 px-2 py-1.5 text-center font-semibold ${
                    ci === grid.center_col ? 'bg-blue-50 text-blue-800' : 'bg-slate-100 text-slate-700'
                  }`}
                >
                  {isMultipleCol ? `${cv.toFixed(1)}x` : fmtPct(cv, 2)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.row_values.map((rv, ri) => (
              <tr key={ri}>
                <td
                  className={`num border border-slate-200 px-2 py-1.5 text-center font-semibold ${
                    ri === grid.center_row ? 'bg-blue-50 text-blue-800' : 'bg-slate-100 text-slate-700'
                  }`}
                >
                  {fmtPct(rv, 2)}
                </td>
                {grid.values[ri].map((val, ci) => {
                  const isCenter = ri === grid.center_row && ci === grid.center_col;
                  return (
                    <td
                      key={ci}
                      className={`num border border-slate-200 px-2 py-1.5 text-right ${cellBg(val, isCenter)}`}
                    >
                      {val === null ? 'NM' : fmtPrice(val)}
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

export const DcfWorkbenchTab: React.FC<DcfWorkbenchTabProps> = ({
  pkg,
  assumptions,
  activeCase,
  onSelectScenario,
  onUpdateAssumptions,
  onResetDefaults,
  recalcError,
}) => {
  const { dcf, market } = pkg;
  const w = dcf.wacc;
  const pgm = dcf.perpetuity_growth_result;
  const exit = dcf.exit_multiple_result;

  const setField = <K extends keyof DCFAssumptions>(k: K, val: DCFAssumptions[K]) => {
    onUpdateAssumptions({ ...assumptions, [k]: val });
  };

  return (
    <div className="space-y-4">
      {recalcError && (
        <div className="rounded border border-rose-300 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800">
          {recalcError}
        </div>
      )}

      {/* Top Row: Editable Assumptions + WACC Build */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <section className="rounded-lg border border-slate-200 bg-white shadow-sm lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-navy-800 px-4 py-2.5 text-white">
            <span className="text-xs font-semibold uppercase tracking-wider">
              DCF Operating &amp; Terminal Assumptions (Blue = Editable)
            </span>
            <div className="flex items-center gap-2">
              <div className="flex items-center gap-0.5 rounded bg-navy-900/70 p-0.5">
                {(['bear', 'base', 'bull'] as ScenarioCaseId[]).map((cid) => (
                  <button
                    key={cid}
                    type="button"
                    onClick={() => onSelectScenario(cid)}
                    className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase transition ${
                      activeCase === cid
                        ? cid === 'bear'
                          ? 'bg-rose-600 text-white'
                          : cid === 'bull'
                          ? 'bg-emerald-600 text-white'
                          : 'bg-blue-600 text-white'
                        : 'text-blue-200 hover:bg-navy-700'
                    }`}
                  >
                    {cid}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={onResetDefaults}
                className="flex items-center gap-1 rounded bg-navy-700 px-2 py-0.5 text-[11px] font-medium text-blue-100 hover:bg-navy-600"
              >
                <RotateCcw className="h-3 w-3" /> Reset Defaults
              </button>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-x-6 gap-y-2.5 p-4 text-xs sm:grid-cols-3">
            <label className="flex flex-col gap-1">
              <span className="text-slate-600">Effective Tax Rate %</span>
              <PctInput value={assumptions.tax_rate} onChange={(v) => setField('tax_rate', v)} />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-slate-600">D&A % of Revenue</span>
              <PctInput value={assumptions.da_pct_rev} onChange={(v) => setField('da_pct_rev', v)} />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-slate-600">CapEx % of Revenue</span>
              <PctInput value={assumptions.capex_pct_rev} onChange={(v) => setField('capex_pct_rev', v)} />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-slate-600">Operating NWC % Rev</span>
              <PctInput value={assumptions.nwc_pct_rev} onChange={(v) => setField('nwc_pct_rev', v)} />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-slate-600">Terminal Growth (g) %</span>
              <PctInput
                value={assumptions.terminal_growth_rate}
                onChange={(v) => setField('terminal_growth_rate', v)}
                step={0.1}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-slate-600">Exit EV/EBITDA Mult (x)</span>
              <input
                type="number"
                step={0.5}
                value={Number(assumptions.exit_ebitda_multiple.toFixed(1))}
                onChange={(e) => {
                  const p = parseFloat(e.target.value);
                  if (!Number.isNaN(p) && p > 0) setField('exit_ebitda_multiple', p);
                }}
                className="input-blue w-20 rounded px-1.5 py-0.5 text-right text-xs font-semibold"
              />
            </label>
          </div>
          <div className="border-t border-slate-100 px-4 py-2 text-[11px] text-slate-500">
            Revenue Growth & EBIT Margin for Years 1–5 are editable directly in the projection table below.
            Default Operating NWC % is anchored to LTM to prevent artificial Year 1 swings; default Exit Multiple is seeded from Comps Peer Median LTM EV/EBITDA.
          </div>
        </section>

        {/* WACC Build */}
        <section className="rounded-lg border border-slate-200 bg-white shadow-sm lg:col-span-5">
          <div className="border-b border-slate-200 bg-navy-800 px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-white">
            WACC Build (CAPM + Market-Value Weights)
          </div>
          <div className="space-y-1.5 p-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Risk-Free Rate (10Y Treasury)</span>
              <PctInput value={assumptions.risk_free_rate} onChange={(v) => setField('risk_free_rate', v)} step={0.1} />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Equity Risk Premium (ERP)</span>
              <PctInput value={assumptions.equity_risk_premium} onChange={(v) => setField('equity_risk_premium', v)} step={0.25} />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Levered Beta (β)</span>
              <input
                type="number"
                step={0.05}
                value={Number(assumptions.beta.toFixed(3))}
                onChange={(e) => {
                  const p = parseFloat(e.target.value);
                  if (!Number.isNaN(p) && p > 0) setField('beta', p);
                }}
                className="input-blue w-20 rounded px-1.5 py-0.5 text-right text-xs font-semibold"
              />
            </div>
            <div className="flex items-center justify-between border-y border-slate-200 bg-slate-50 px-2 py-1 font-semibold">
              <span>Cost of Equity (Ke)</span>
              <span className="num">{fmtPct(w.cost_of_equity, 2)}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Pre-Tax Cost of Debt (Kd)</span>
              <PctInput value={assumptions.pretax_cost_of_debt} onChange={(v) => setField('pretax_cost_of_debt', v)} step={0.25} />
            </div>
            <div className="flex items-center justify-between text-slate-700">
              <span>After-Tax Kd · Weights (E / D)</span>
              <span className="num">
                {fmtPct(w.after_tax_cost_of_debt, 2)} · {fmtPct(w.equity_weight, 1)} / {fmtPct(w.debt_weight, 1)}
              </span>
            </div>
            <div className="flex items-center justify-between rounded bg-blue-50 px-2.5 py-1.5 text-sm font-bold text-navy-900">
              <span>WACC</span>
              <span className="num">{fmtPct(w.wacc, 2)}</span>
            </div>
          </div>
        </section>
      </div>

      {/* 5-Year UFCF Projection Table */}
      <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 bg-navy-800 px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-white">
          5-Year Unlevered Free Cash Flow (UFCF) Projection ($M)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="border-b border-slate-200 bg-slate-100 text-slate-700">
              <tr>
                <th className="px-3 py-2 text-left font-semibold">Line Item ($M)</th>
                <th className="px-3 py-2 text-right font-semibold">
                  Base{' '}
                  {pkg.financials.periods.find((p) => p.is_ltm)?.label ||
                    pkg.financials.periods[pkg.financials.periods.length - 1]?.label ||
                    'LTM'}
                </th>
                {dcf.projections.map((p) => (
                  <th key={p.year_index} className="px-3 py-2 text-right font-semibold">
                    {p.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {/* Editable Revenue Growth Row */}
              <tr className="bg-blue-50/40">
                <td className="px-3 py-1.5 italic text-slate-700">Revenue Growth % (Input)</td>
                <td className="px-3 py-1.5 text-right text-slate-400">—</td>
                {assumptions.revenue_growth.map((rg, idx) => (
                  <td key={idx} className="px-2 py-1 text-right">
                    <PctInput
                      value={rg}
                      step={0.5}
                      decimals={1}
                      onChange={(v) => {
                        const next = [...assumptions.revenue_growth];
                        next[idx] = v;
                        setField('revenue_growth', next);
                      }}
                    />
                  </td>
                ))}
              </tr>
              <tr className="bg-slate-50 font-semibold">
                <td className="px-3 py-1.5">Revenue</td>
                <td className="num px-3 py-1.5 text-right">{fmtUsdM(dcf.base_ltm_revenue)}</td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-1.5 text-right">{fmtUsdM(p.revenue)}</td>
                ))}
              </tr>
              {/* Editable EBIT Margin Row */}
              <tr className="bg-blue-50/40">
                <td className="px-3 py-1.5 italic text-slate-700">EBIT Margin % (Input)</td>
                <td className="num px-3 py-1.5 text-right text-slate-600">
                  {fmtPct(dcf.base_ltm_ebit / dcf.base_ltm_revenue, 1)}
                </td>
                {assumptions.ebit_margin.map((em, idx) => (
                  <td key={idx} className="px-2 py-1 text-right">
                    <PctInput
                      value={em}
                      step={0.5}
                      decimals={1}
                      onChange={(v) => {
                        const next = [...assumptions.ebit_margin];
                        next[idx] = v;
                        setField('ebit_margin', next);
                      }}
                    />
                  </td>
                ))}
              </tr>
              <tr>
                <td className="px-3 py-1.5 font-semibold">EBIT</td>
                <td className="num px-3 py-1.5 text-right">{fmtUsdM(dcf.base_ltm_ebit)}</td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-1.5 text-right font-medium">{fmtUsdM(p.ebit)}</td>
                ))}
              </tr>
              <tr>
                <td className="px-3 py-1.5 pl-6 text-slate-600">Less: Taxes on EBIT</td>
                <td className="px-3 py-1.5 text-right text-slate-400">—</td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-1.5 text-right">{fmtUsdM(p.taxes)}</td>
                ))}
              </tr>
              <tr className="bg-slate-50 font-semibold">
                <td className="px-3 py-1.5">NOPAT</td>
                <td className="px-3 py-1.5 text-right text-slate-400">—</td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-1.5 text-right">{fmtUsdM(p.nopat)}</td>
                ))}
              </tr>
              <tr>
                <td className="px-3 py-1.5 pl-6 text-slate-600">Plus: D&A</td>
                <td className="px-3 py-1.5 text-right text-slate-400">—</td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-1.5 text-right">{fmtUsdM(p.da)}</td>
                ))}
              </tr>
              <tr>
                <td className="px-3 py-1.5 pl-6 text-slate-600">Less: CapEx</td>
                <td className="px-3 py-1.5 text-right text-slate-400">—</td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-1.5 text-right">{fmtUsdM(p.capex)}</td>
                ))}
              </tr>
              <tr>
                <td className="px-3 py-1.5 pl-6 text-slate-600">Less: Change in Operating NWC</td>
                <td className="num px-3 py-1.5 text-right text-[11px] text-slate-500">
                  Bal: {fmtUsdM(dcf.base_ltm_nwc)}
                </td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-1.5 text-right">{fmtUsdM(p.change_in_nwc)}</td>
                ))}
              </tr>
              <tr className="border-y-2 border-navy-800 bg-blue-50/70 font-bold text-navy-900">
                <td className="px-3 py-2">Unlevered Free Cash Flow (UFCF)</td>
                <td className="px-3 py-2 text-right text-slate-400">—</td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-2 text-right">{fmtUsdM(p.ufcf)}</td>
                ))}
              </tr>
              <tr>
                <td className="px-3 py-1.5 italic text-slate-500">Discount Period / Factor</td>
                <td className="px-3 py-1.5 text-right text-slate-400">—</td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-1.5 text-right text-[11px] text-slate-500">
                    t={p.discount_period.toFixed(1)} · {p.discount_factor.toFixed(3)}
                  </td>
                ))}
              </tr>
              <tr className="bg-slate-100 font-bold">
                <td className="px-3 py-1.5">PV of UFCF (Sum: {fmtUsdM(dcf.sum_pv_ufcf)})</td>
                <td className="px-3 py-1.5 text-right text-slate-400">—</td>
                {dcf.projections.map((p) => (
                  <td key={p.year_index} className="num px-3 py-1.5 text-right">{fmtUsdM(p.pv_ufcf)}</td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* Side-by-side Terminal Value Bridges */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {[
          {
            res: pgm,
            crossLabel: 'Implied Exit EV/EBITDA',
            crossVal: fmtMult(pgm.implied_exit_ebitda_multiple),
          },
          {
            res: exit,
            crossLabel: 'Implied Perpetuity Growth (g)',
            crossVal: fmtPct(exit.implied_perpetuity_growth, 2),
          },
        ].map(({ res, crossLabel, crossVal }) => (
          <section key={res.method} className="rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 bg-slate-100 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-navy-900">
              {res.label}
            </div>
            <div className="divide-y divide-slate-100 p-3 text-xs">
              <div className="flex justify-between py-1">
                <span>Terminal Value (Undiscounted)</span>
                <span className="num">{fmtUsdM(res.terminal_value)}</span>
              </div>
              <div className="flex justify-between py-1">
                <span>
                  PV of Terminal Value ({fmtPct(res.tv_pct_of_ev, 1)} of EV ·{' '}
                  {res.method === 'perpetuity_growth'
                    ? assumptions.mid_year_convention
                      ? 't=4.5 Mid-Yr'
                      : 't=5.0 EOY'
                    : 't=5.0 Exit'}
                  )
                </span>
                <span className="num">{fmtUsdM(res.pv_terminal_value)}</span>
              </div>
              <div className="flex justify-between py-1">
                <span>PV of Explicit 5Y UFCFs</span>
                <span className="num">{fmtUsdM(res.pv_explicit_ufcf)}</span>
              </div>
              <div className="flex justify-between bg-slate-50 px-1 py-1 font-semibold">
                <span>Implied Enterprise Value</span>
                <span className="num">{fmtUsdM(res.implied_enterprise_value)}</span>
              </div>
              <div className="flex justify-between py-1 text-slate-600">
                <span>Less: Debt, Pref & Minority Interest</span>
                <span className="num">
                  {fmtUsdM(-(res.less_total_debt + res.less_preferred + res.less_minority_interest))}
                </span>
              </div>
              <div className="flex justify-between py-1 text-slate-600">
                <span>Plus: Cash & ST Investments</span>
                <span className="num">{fmtUsdM(res.plus_cash_and_st_inv)}</span>
              </div>
              <div className="flex justify-between bg-slate-50 px-1 py-1 font-semibold">
                <span>Implied Equity Value</span>
                <span className="num">{fmtUsdM(res.implied_equity_value)}</span>
              </div>
              <div className="flex items-center justify-between rounded bg-blue-50 px-2 py-2 text-sm font-bold text-navy-900">
                <span>Implied Share Price</span>
                <span className="num">
                  {fmtPrice(res.implied_share_price)}{' '}
                  <span
                    className={`ml-1 text-xs ${
                      res.upside_downside_pct >= 0 ? 'text-emerald-700' : 'text-rose-700'
                    }`}
                  >
                    ({res.upside_downside_pct >= 0 ? '+' : ''}
                    {fmtPct(res.upside_downside_pct, 1)})
                  </span>
                </span>
              </div>
              <div className="flex justify-between pt-2 text-[11px] font-medium text-blue-800">
                <span>Cross-Check: {crossLabel}</span>
                <span className="num font-bold">{crossVal}</span>
              </div>
            </div>
          </section>
        ))}
      </div>

      {/* 5x5 Sensitivity Heatmaps */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <HeatmapTable grid={dcf.sensitivity_wacc_vs_g} currentPrice={market.price} isMultipleCol={false} />
        <HeatmapTable grid={dcf.sensitivity_wacc_vs_multiple} currentPrice={market.price} isMultipleCol={true} />
      </div>
    </div>
  );
};
