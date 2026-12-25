import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Play } from 'lucide-react';
import { MonteCarloAssumptions, ValuationPackage } from '../types';
import { fmtPct, fmtPrice } from '../utils/format';

interface MonteCarloTabProps {
  pkg: ValuationPackage;
  assumptions: MonteCarloAssumptions;
  running: boolean;
  onChangeAssumptions: (next: MonteCarloAssumptions) => void;
  onRun: (next?: MonteCarloAssumptions) => void;
}

export const MonteCarloTab: React.FC<MonteCarloTabProps> = ({
  pkg,
  assumptions,
  running,
  onChangeAssumptions,
  onRun,
}) => {
  const mc = pkg.monte_carlo;
  const setField = <K extends keyof MonteCarloAssumptions>(k: K, val: MonteCarloAssumptions[K]) => {
    onChangeAssumptions({ ...assumptions, [k]: val });
  };

  const histData = mc.histogram.map((b) => ({
    label: `$${b.bin_mid.toFixed(0)}`,
    binMid: b.bin_mid,
    binStart: b.bin_start,
    binEnd: b.bin_end,
    count: b.count,
    freq: b.frequency,
    above: b.is_above_market,
  }));

  const tornadoData = mc.driver_contributions.map((d) => ({
    driver: d.driver,
    sharePct: d.variance_share * 100,
    correlation: d.correlation,
  }));

  const cards = [
    {
      label: 'P(Implied > Market)',
      val: fmtPct(mc.prob_above_market, 1),
      sub: `+20% Upside: ${fmtPct(mc.prob_upside_20pct, 1)}`,
      accent: mc.prob_above_market >= 0.5 ? 'text-emerald-700' : 'text-rose-700',
    },
    {
      label: 'Median (P50)',
      val: fmtPrice(mc.p50_median),
      sub: `Mean: ${fmtPrice(mc.mean)}`,
    },
    {
      label: '80% Range (P10 – P90)',
      val: `${fmtPrice(mc.p10)} – ${fmtPrice(mc.p90)}`,
      sub: `σ = ${fmtPrice(mc.std_dev)}`,
    },
    {
      label: '5% VaR (P5)',
      val: fmtPrice(mc.var_5pct_price),
      sub: `5% CVaR: ${fmtPrice(mc.cvar_5pct_price)}`,
      accent: 'text-rose-700',
    },
    {
      label: 'Current Market Price',
      val: fmtPrice(mc.current_share_price),
      sub: `${mc.valid_iterations.toLocaleString()} valid draws`,
    },
  ];

  // Nearest histogram label for vertical marker positioning
  const nearestLabel = (price: number) => {
    if (!histData.length) return '';
    return histData.reduce((best, cur) =>
      Math.abs(cur.binMid - price) < Math.abs(best.binMid - price) ? cur : best
    ).label;
  };

  const histMin = histData.length ? histData[0].binStart : 0;
  const histMax = histData.length ? histData[histData.length - 1].binEnd : 0;
  const mktInHistRange =
    histData.length > 0 &&
    mc.current_share_price >= histMin &&
    mc.current_share_price <= histMax;
  const mktOffRight = histData.length > 0 && mc.current_share_price > histMax;
  const mktOffLeft = histData.length > 0 && mc.current_share_price < histMin;

  return (
    <div className="space-y-3">
      {/* KPI Ribbon */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {cards.map((c) => (
          <div key={c.label} className="rounded-lg border border-slate-200 bg-white px-3 py-2.5 shadow-sm">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{c.label}</div>
            <div className={`num mt-0.5 text-base font-bold text-slate-900 ${c.accent || ''}`}>{c.val}</div>
            <div className="mt-0.5 truncate text-[11px] text-slate-500">{c.sub}</div>
          </div>
        ))}
      </div>

      {/* Simulation Controls */}
      <section className="rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-sky-900 px-4 py-2.5 text-white">
          <span className="text-xs font-semibold uppercase tracking-wider">
            Correlated Monte Carlo Parameters (Cholesky Bivariate Normal)
          </span>
          <button
            type="button"
            disabled={running}
            onClick={() => onRun()}
            className="flex items-center gap-1.5 rounded bg-emerald-600 px-3 py-1 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-60"
          >
            <Play className="h-3 w-3" /> {running ? 'Simulating…' : 'Run Simulation'}
          </button>
        </div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-2 p-3 text-xs sm:grid-cols-4 lg:grid-cols-5">
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Valuation Basis</span>
            <select
              value={assumptions.valuation_basis}
              onChange={(e) => {
                const next: MonteCarloAssumptions = {
                  ...assumptions,
                  valuation_basis: e.target.value as MonteCarloAssumptions['valuation_basis'],
                };
                onChangeAssumptions(next);
                onRun(next);
              }}
              className="input-blue rounded px-2 py-1 text-xs font-semibold"
            >
              <option value="blended">Blended (50/50 PGM + Exit)</option>
              <option value="perpetuity_growth">Perpetuity Growth (PGM)</option>
              <option value="exit_multiple">Exit EV/EBITDA Multiple</option>
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Iterations (200–10,000)</span>
            <input
              type="number"
              min={200}
              max={10000}
              step={500}
              value={assumptions.iterations}
              onChange={(e) => {
                const n = parseInt(e.target.value, 10);
                if (!Number.isNaN(n)) setField('iterations', Math.min(10000, Math.max(200, n)));
              }}
              className="input-blue rounded px-2 py-1 text-right text-xs font-semibold"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Rev. Growth σ (%)</span>
            <input
              type="number"
              step={0.25}
              value={Number((assumptions.revenue_growth_std * 100).toFixed(2))}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v)) setField('revenue_growth_std', Math.max(0, v / 100));
              }}
              className="input-blue rounded px-2 py-1 text-right text-xs font-semibold"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">EBIT Margin σ (%)</span>
            <input
              type="number"
              step={0.05}
              value={Number((assumptions.ebit_margin_std * 100).toFixed(2))}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v)) setField('ebit_margin_std', Math.max(0, v / 100));
              }}
              className="input-blue rounded px-2 py-1 text-right text-xs font-semibold"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">WACC σ (%)</span>
            <input
              type="number"
              step={0.1}
              value={Number((assumptions.wacc_std * 100).toFixed(2))}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v)) setField('wacc_std', Math.max(0, v / 100));
              }}
              className="input-blue rounded px-2 py-1 text-right text-xs font-semibold"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Terminal g σ (%)</span>
            <input
              type="number"
              step={0.1}
              value={Number((assumptions.terminal_g_std * 100).toFixed(2))}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v)) setField('terminal_g_std', Math.max(0, v / 100));
              }}
              className="input-blue rounded px-2 py-1 text-right text-xs font-semibold"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Exit Mult σ (x)</span>
            <input
              type="number"
              step={0.5}
              value={Number(assumptions.exit_multiple_std.toFixed(1))}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v)) setField('exit_multiple_std', Math.max(0, v));
              }}
              className="input-blue rounded px-2 py-1 text-right text-xs font-semibold"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Growth/Margin ρ</span>
            <input
              type="number"
              step={0.1}
              min={-0.95}
              max={0.95}
              value={assumptions.growth_margin_corr}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v)) setField('growth_margin_corr', Math.max(-0.95, Math.min(0.95, v)));
              }}
              className="input-blue rounded px-2 py-1 text-right text-xs font-semibold"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">WACC / g ρ</span>
            <input
              type="number"
              step={0.1}
              min={-0.95}
              max={0.95}
              value={assumptions.wacc_g_corr}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v)) setField('wacc_g_corr', Math.max(-0.95, Math.min(0.95, v)));
              }}
              className="input-blue rounded px-2 py-1 text-right text-xs font-semibold"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-slate-600">Random Seed</span>
            <input
              type="number"
              value={assumptions.seed}
              onChange={(e) => {
                const v = parseInt(e.target.value, 10);
                if (!Number.isNaN(v)) setField('seed', v);
              }}
              className="input-blue rounded px-2 py-1 text-right text-xs font-semibold"
            />
          </label>
        </div>
      </section>

      {/* Histogram + Tornado Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <section className="rounded-lg border border-slate-200 bg-white shadow-sm lg:col-span-7">
          <div className="flex items-center justify-between border-b border-slate-200 bg-navy-800 px-4 py-2 text-white">
            <span className="text-xs font-semibold uppercase tracking-wider">
              Simulated Share Price Distribution (25 Bins)
            </span>
            <span className="font-mono text-[11px] text-blue-200">
              P50: {fmtPrice(mc.p50_median)} · Mkt: {fmtPrice(mc.current_share_price)}
            </span>
          </div>
          {(mktOffRight || mktOffLeft) && (
            <div className={`flex items-center px-4 pt-2 ${mktOffRight ? 'justify-end' : 'justify-start'}`}>
              <span className="inline-flex items-center gap-1 rounded border border-rose-300 bg-rose-50 px-2 py-0.5 font-mono text-[11px] font-bold text-rose-700">
                {mktOffLeft && '← '}
                Mkt {fmtPrice(mc.current_share_price)} (off-scale{' '}
                {mktOffRight ? `> P99 ${fmtPrice(histMax)}` : `< P1 ${fmtPrice(histMin)}`})
                {mktOffRight && ' →'}
              </span>
            </div>
          )}
          <div className="h-[265px] p-3">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={histData} margin={{ top: 20, right: 20, left: 6, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#475569' }} interval={2} />
                <YAxis tick={{ fontSize: 10, fill: '#475569' }} />
                <Tooltip
                  content={({ active, payload }) => {
                    if (!active || !payload?.length) return null;
                    const d = payload[0].payload;
                    return (
                      <div className="rounded border border-slate-300 bg-white p-2 text-xs shadow-lg">
                        <div className="font-semibold text-navy-900">
                          {fmtPrice(d.binStart)} – {fmtPrice(d.binEnd)}
                        </div>
                        <div className="num text-[11px]">
                          Count: {d.count} ({(d.freq * 100).toFixed(1)}%)
                        </div>
                      </div>
                    );
                  }}
                />
                <Bar dataKey="count" isAnimationActive={false} radius={[2, 2, 0, 0]}>
                  {histData.map((d, i) => (
                    <Cell key={i} fill={d.above ? '#0D9488' : '#1B365D'} />
                  ))}
                </Bar>
                <ReferenceLine
                  x={nearestLabel(mc.p50_median)}
                  stroke="#2563EB"
                  strokeDasharray="4 4"
                  strokeWidth={2}
                  label={{ value: 'P50', position: 'top', fill: '#2563EB', fontSize: 10, fontWeight: 700 }}
                />
                {mktInHistRange && (
                  <ReferenceLine
                    x={nearestLabel(mc.current_share_price)}
                    stroke="#DC2626"
                    strokeWidth={2}
                    label={{ value: 'Mkt', position: 'top', fill: '#DC2626', fontSize: 10, fontWeight: 700 }}
                  />
                )}
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="flex items-center justify-end gap-4 border-t border-slate-100 px-4 py-2 text-[11px] text-slate-600">
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-sm bg-navy-800" /> Below Market Price
            </span>
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-sm bg-teal-600" /> Above Market Price
            </span>
          </div>
        </section>

        {/* Driver Sensitivity Tornado */}
        <section className="rounded-lg border border-slate-200 bg-white shadow-sm lg:col-span-5">
          <div className="border-b border-slate-200 bg-navy-800 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-white">
            Driver Variance Attribution (Tornado)
          </div>
          <div className="h-[195px] p-3">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={tornadoData} layout="vertical" margin={{ top: 6, right: 20, left: 10, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                <XAxis type="number" tickFormatter={(v) => `${v}%`} tick={{ fontSize: 10, fill: '#475569' }} />
                <YAxis type="category" dataKey="driver" width={140} tick={{ fontSize: 10, fill: '#1E293B', fontWeight: 500 }} />
                <Tooltip formatter={(val: number) => [`${val.toFixed(1)}%`, 'Variance Share']} />
                <Bar dataKey="sharePct" radius={[0, 3, 3, 0]} isAnimationActive={false}>
                  {tornadoData.map((d, i) => (
                    <Cell key={i} fill={d.correlation >= 0 ? '#0D9488' : '#E11D48'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="border-t border-slate-100 px-4 py-2 text-xs">
            <table className="w-full text-[11px]">
              <thead className="text-slate-500">
                <tr>
                  <th className="py-1 text-left">Driver</th>
                  <th className="py-1 text-right">Corr (r)</th>
                  <th className="py-1 text-right">Var. Share</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {mc.driver_contributions.map((d) => (
                  <tr key={d.driver}>
                    <td className="py-1 font-medium text-slate-800">{d.driver}</td>
                    <td className={`num py-1 text-right font-semibold ${d.correlation >= 0 ? 'text-teal-700' : 'text-rose-700'}`}>
                      {d.correlation >= 0 ? '+' : ''}
                      {d.correlation.toFixed(3)}
                    </td>
                    <td className="num py-1 text-right">{fmtPct(d.variance_share, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* Percentile Table */}
      <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 bg-slate-100 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-navy-900">
          Implied Share Price Percentile Breakdown (USD)
        </div>
        <div className="grid grid-cols-4 divide-x divide-slate-200 text-center text-xs sm:grid-cols-9">
          {[
            ['Min', mc.min_val],
            ['P5', mc.p5],
            ['P10', mc.p10],
            ['P25', mc.p25],
            ['P50 (Med)', mc.p50_median],
            ['P75', mc.p75],
            ['P90', mc.p90],
            ['P95', mc.p95],
            ['Max', mc.max_val],
          ].map(([lbl, val]) => (
            <div key={String(lbl)} className={`p-2.5 ${lbl === 'P50 (Med)' ? 'bg-blue-50 font-bold text-navy-900' : ''}`}>
              <div className="text-[10px] font-semibold uppercase text-slate-500">{lbl}</div>
              <div className="num mt-0.5">{fmtPrice(val as number)}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
