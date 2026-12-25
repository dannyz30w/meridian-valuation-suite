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
import { AlertTriangle } from 'lucide-react';
import { ScenarioCaseId, ValuationPackage } from '../types';
import { fmtMult, fmtPct, fmtPrice, fmtUsdM } from '../utils/format';

interface OverviewTabProps {
  pkg: ValuationPackage;
  activeCase: ScenarioCaseId;
  onSelectScenario: (caseId: ScenarioCaseId) => void;
}

export const OverviewTab: React.FC<OverviewTabProps> = ({ pkg, activeCase, onSelectScenario }) => {
  const { ev_bridge: ev, football_field, market, financials, policy_notes, capital_efficiency: ce, scenarios } = pkg;

  const chartData = football_field
    .filter((r) => r.low !== null && r.high !== null && r.high >= r.low)
    .map((r) => ({
      name: r.methodology,
      category: r.category,
      base: Math.max(0, r.low ?? 0),
      spread: Math.max(0.01, (r.high ?? 0) - Math.max(0, r.low ?? 0)),
      low: r.low,
      mid: r.mid,
      high: r.high,
      detail: r.detail,
    }));

  const maxHigh = Math.max(
    market.price * 1.25,
    ...chartData.map((d) => (d.high ?? 0) * 1.12)
  );

  const evRows = [
    { label: 'Current Share Price ($)', val: fmtPrice(ev.share_price), bold: false },
    {
      label: 'Diluted Shares Outstanding (M)',
      val: ev.diluted_shares_m.toLocaleString('en-US', { maximumFractionDigits: 1 }),
      bold: false,
    },
    { label: 'Market Capitalization ($M)', val: fmtUsdM(ev.market_cap), bold: true },
    {
      label: `Plus: Total Debt Used (${ev.include_operating_leases ? 'Incl.' : 'Excl.'} Leases)`,
      val: fmtUsdM(ev.total_debt_used),
      bold: false,
    },
    { label: 'Plus: Preferred Stock', val: fmtUsdM(ev.preferred_stock), bold: false },
    { label: 'Plus: Minority Interest', val: fmtUsdM(ev.minority_interest), bold: false },
    { label: 'Less: Cash & ST Investments', val: fmtUsdM(-ev.cash_and_st_investments), bold: false },
    { label: 'Enterprise Value ($M)', val: fmtUsdM(ev.enterprise_value), bold: true, highlight: true },
  ];

  return (
    <div className="space-y-4">
      {financials.sector_warning && (
        <div className="flex items-start gap-2.5 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <span className="font-semibold">Sector Methodology Warning: </span>
            {financials.sector_warning}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Enterprise Value Bridge */}
        <section className="rounded-lg border border-slate-200 bg-white shadow-sm lg:col-span-4">
          <div className="border-b border-slate-200 bg-navy-800 px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-white">
            Enterprise Value Bridge ($M)
          </div>
          <div className="divide-y divide-slate-100 p-2">
            {evRows.map((row) => (
              <div
                key={row.label}
                className={`flex items-center justify-between px-2 py-2 text-xs ${
                  row.highlight
                    ? 'rounded bg-blue-50 font-bold text-navy-900'
                    : row.bold
                    ? 'bg-slate-50 font-semibold text-slate-900'
                    : 'text-slate-700'
                }`}
              >
                <span>{row.label}</span>
                <span className="num">{row.val}</span>
              </div>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2 border-t border-slate-200 bg-slate-50 p-3 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-500">LTM EV/Rev</span>
              <span className="num font-semibold">{fmtMult(ev.ltm_ev_revenue)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">LTM EV/EBITDA</span>
              <span className="num font-semibold">{fmtMult(ev.ltm_ev_ebitda)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">LTM EV/EBIT</span>
              <span className="num font-semibold">{fmtMult(ev.ltm_ev_ebit)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">LTM P/E</span>
              <span className="num font-semibold">{fmtMult(ev.ltm_pe)}</span>
            </div>
          </div>
        </section>

        {/* Football Field Chart */}
        <section className="rounded-lg border border-slate-200 bg-white shadow-sm lg:col-span-8">
          <div className="flex items-center justify-between border-b border-slate-200 bg-navy-800 px-4 py-2.5 text-white">
            <span className="text-xs font-semibold uppercase tracking-wider">
              Valuation Football Field — Implied Share Price (USD)
            </span>
            <span className="font-mono text-[11px] text-blue-200">
              Current Price: {fmtPrice(market.price)}
            </span>
          </div>
          <div className="h-[310px] w-full p-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={chartData}
                layout="vertical"
                margin={{ top: 24, right: 32, left: 20, bottom: 10 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                <XAxis
                  type="number"
                  domain={[0, Math.ceil(maxHigh / 10) * 10]}
                  tickFormatter={(v) => `$${v}`}
                  tick={{ fontSize: 11, fill: '#475569' }}
                />
                <YAxis
                  type="category"
                  dataKey="name"
                  width={175}
                  tick={{ fontSize: 11, fill: '#1E293B', fontWeight: 500 }}
                />
                <Tooltip
                  cursor={{ fill: '#F1F5F9' }}
                  content={({ active, payload }) => {
                    if (!active || !payload?.length) return null;
                    const d = payload[0].payload;
                    return (
                      <div className="rounded border border-slate-300 bg-white p-2.5 text-xs shadow-lg">
                        <div className="font-semibold text-navy-900">{d.name}</div>
                        <div className="mb-1 text-[10px] text-slate-500">{d.detail}</div>
                        <div className="num space-y-0.5 text-[11px]">
                          <div>Low: {fmtPrice(d.low)}</div>
                          <div className="font-bold text-blue-700">Mid: {fmtPrice(d.mid)}</div>
                          <div>High: {fmtPrice(d.high)}</div>
                        </div>
                      </div>
                    );
                  }}
                />
                <Bar dataKey="base" stackId="ff" fill="transparent" isAnimationActive={false} />
                <Bar dataKey="spread" stackId="ff" radius={[3, 3, 3, 3]} isAnimationActive={false}>
                  {chartData.map((entry, idx) => (
                    <Cell
                      key={idx}
                      fill={
                        entry.category === 'DCF'
                          ? '#1B365D'
                          : entry.category === 'LBO'
                          ? '#7C3AED'
                          : '#0D9488'
                      }
                    />
                  ))}
                </Bar>
                <ReferenceLine
                  x={market.price}
                  stroke="#DC2626"
                  strokeDasharray="4 4"
                  strokeWidth={2}
                  label={{
                    value: `Mkt ${fmtPrice(market.price)}`,
                    position: 'top',
                    fill: '#DC2626',
                    fontSize: 10,
                    fontWeight: 700,
                  }}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="flex items-center justify-end gap-4 border-t border-slate-100 px-4 py-2 text-[11px] text-slate-600">
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-sm bg-navy-800" /> DCF Methodologies
            </span>
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-sm bg-teal-600" /> Comps Peer Range (25th–75th)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-sm bg-violet-600" /> LBO Ability-to-Pay (15–25% IRR)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-0.5 w-4 bg-red-600" /> Current Market Price
            </span>
          </div>
        </section>
      </div>

      {/* Capital Efficiency & Cash Conversion Strip */}
      <section className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-navy-900">
            Capital Efficiency &amp; Cash Conversion
          </span>
          <span className="text-[10px] text-slate-500">
            LTM SEC-Audited &amp; Projected Yr 1 UFCF
          </span>
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <div className="rounded border border-slate-200 bg-slate-50/70 px-3 py-2">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">ROIC (LTM)</div>
            <div className="num mt-0.5 text-base font-bold text-slate-900">
              {ce.roic === null ? 'NM' : fmtPct(ce.roic, 1)}
            </div>
            <div className="mt-0.5 truncate text-[11px] text-slate-500">
              NOPAT {fmtUsdM(ce.ltm_nopat)} / IC {fmtUsdM(ce.invested_capital)}
            </div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50/70 px-3 py-2">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">ROIC − WACC Spread</div>
            <div
              className={`num mt-0.5 text-base font-bold ${
                ce.roic_wacc_spread === null
                  ? 'text-slate-400'
                  : ce.roic_wacc_spread >= 0
                  ? 'text-emerald-700'
                  : 'text-rose-700'
              }`}
            >
              {ce.roic_wacc_spread === null
                ? 'NM'
                : `${ce.roic_wacc_spread >= 0 ? '+' : ''}${fmtPct(ce.roic_wacc_spread, 1)}`}
            </div>
            <div className="mt-0.5 truncate text-[11px] text-slate-500">
              vs. {fmtPct(ce.wacc, 2)} WACC (EVA spread)
            </div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50/70 px-3 py-2">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">UFCF / EBITDA (Yr 1)</div>
            <div className="num mt-0.5 text-base font-bold text-slate-900">
              {ce.ufcf_to_ebitda === null ? 'NM' : fmtPct(ce.ufcf_to_ebitda, 1)}
            </div>
            <div className="mt-0.5 truncate text-[11px] text-slate-500">
              Y1 UFCF {fmtUsdM(ce.y1_ufcf)} / EBITDA {fmtUsdM(ce.y1_ebitda)}
            </div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50/70 px-3 py-2">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">FCF / Net Income (LTM)</div>
            <div className="num mt-0.5 text-base font-bold text-slate-900">
              {ce.fcf_to_net_income === null ? 'NM' : fmtPct(ce.fcf_to_net_income, 1)}
            </div>
            <div className="mt-0.5 truncate text-[11px] text-slate-500">
              LTM FCF {fmtUsdM(ce.ltm_levered_fcf)} / NI {fmtUsdM(ce.ltm_net_income)}
            </div>
          </div>
        </div>
        {ce.ic_note && (
          <div className="mt-2 text-[11px] italic text-slate-500">{ce.ic_note}</div>
        )}
      </section>

      {/* Bear / Base / Bull Interactive Scenario Switcher */}
      {scenarios.length > 0 && (
        <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-100 px-4 py-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-navy-900">
              Operating Scenario Comparison — Bear / Base / Bull
            </span>
            <div className="flex items-center gap-1 rounded bg-white p-0.5 shadow-sm ring-1 ring-slate-200">
              {scenarios.map((s) => {
                const isAct = activeCase === s.case;
                return (
                  <button
                    key={s.case}
                    type="button"
                    onClick={() => onSelectScenario(s.case)}
                    className={`rounded px-2.5 py-0.5 text-[11px] font-semibold transition ${
                      isAct
                        ? s.case === 'bear'
                          ? 'bg-rose-700 text-white'
                          : s.case === 'bull'
                          ? 'bg-emerald-700 text-white'
                          : 'bg-navy-800 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    {s.case.charAt(0).toUpperCase() + s.case.slice(1)}
                  </button>
                );
              })}
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-4 py-2 text-left font-semibold">Case</th>
                  <th className="px-3 py-2 text-right font-semibold">WACC</th>
                  <th className="px-3 py-2 text-right font-semibold">Yr 5 Rev ($M)</th>
                  <th className="px-3 py-2 text-right font-semibold">Yr 5 EBITDA ($M)</th>
                  <th className="px-3 py-2 text-right font-semibold">DCF PGM</th>
                  <th className="px-3 py-2 text-right font-semibold">DCF Exit</th>
                  <th className="px-3 py-2 text-right font-semibold">Blended Implied</th>
                  <th className="px-4 py-2 text-right font-semibold">vs. Market</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {scenarios.map((s) => {
                  const isAct = activeCase === s.case;
                  return (
                    <tr
                      key={s.case}
                      onClick={() => onSelectScenario(s.case)}
                      className={`cursor-pointer transition ${
                        isAct ? 'bg-blue-50/80 font-semibold text-navy-900' : 'hover:bg-slate-50'
                      }`}
                    >
                      <td className="px-4 py-2">
                        <span className="font-semibold">{s.label}</span>
                        {isAct && (
                          <span className="ml-2 rounded bg-navy-800 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-white">
                            Active
                          </span>
                        )}
                      </td>
                      <td className="num px-3 py-2 text-right">{fmtPct(s.wacc, 2)}</td>
                      <td className="num px-3 py-2 text-right">{fmtUsdM(s.yr5_revenue)}</td>
                      <td className="num px-3 py-2 text-right">{fmtUsdM(s.yr5_ebitda)}</td>
                      <td className="num px-3 py-2 text-right">{fmtPrice(s.pgm_share_price)}</td>
                      <td className="num px-3 py-2 text-right">{fmtPrice(s.exit_share_price)}</td>
                      <td className="num px-3 py-2 text-right font-bold text-navy-900">
                        {fmtPrice(s.blended_share_price)}
                      </td>
                      <td
                        className={`num px-4 py-2 text-right font-semibold ${
                          s.upside_downside_pct >= 0 ? 'text-emerald-700' : 'text-rose-700'
                        }`}
                      >
                        {s.upside_downside_pct >= 0 ? '+' : ''}
                        {fmtPct(s.upside_downside_pct, 1)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Valuation Summary Table */}
      <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 bg-slate-100 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-slate-700">
          Implied Valuation Summary Matrix (Per Share, USD)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
              <tr>
                <th className="px-4 py-2 text-left font-semibold">Methodology</th>
                <th className="px-4 py-2 text-left font-semibold">Category</th>
                <th className="px-4 py-2 text-right font-semibold">Low</th>
                <th className="px-4 py-2 text-right font-semibold">Mid / Base</th>
                <th className="px-4 py-2 text-right font-semibold">High</th>
                <th className="px-4 py-2 text-right font-semibold">Mid Upside</th>
                <th className="px-4 py-2 text-left font-semibold">Basis</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {football_field.map((row) => {
                const up = row.mid !== null ? row.mid / market.price - 1 : null;
                return (
                  <tr key={row.methodology} className="hover:bg-slate-50">
                    <td className="px-4 py-2 font-semibold text-slate-900">{row.methodology}</td>
                    <td className="px-4 py-2">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                          row.category === 'DCF'
                            ? 'bg-blue-100 text-navy-800'
                            : row.category === 'LBO'
                            ? 'bg-violet-100 text-violet-800'
                            : 'bg-teal-100 text-teal-800'
                        }`}
                      >
                        {row.category}
                      </span>
                    </td>
                    <td className="num px-4 py-2 text-right">{fmtPrice(row.low)}</td>
                    <td className="num px-4 py-2 text-right font-bold text-navy-900">
                      {fmtPrice(row.mid)}
                    </td>
                    <td className="num px-4 py-2 text-right">{fmtPrice(row.high)}</td>
                    <td
                      className={`num px-4 py-2 text-right font-semibold ${
                        up === null
                          ? 'text-slate-400'
                          : up >= 0
                          ? 'text-emerald-700'
                          : 'text-rose-700'
                      }`}
                    >
                      {up === null ? 'NM' : `${up >= 0 ? '+' : ''}${fmtPct(up, 1)}`}
                    </td>
                    <td className="px-4 py-2 text-slate-500">{row.detail}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Institutional Policy Notes */}
      <section className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-600">
        <div className="mb-1 font-semibold uppercase tracking-wider text-slate-700">
          Institutional Modeling Conventions
        </div>
        <ul className="list-disc space-y-0.5 pl-4">
          {policy_notes.map((n, i) => (
            <li key={i}>{n}</li>
          ))}
        </ul>
      </section>
    </div>
  );
};
