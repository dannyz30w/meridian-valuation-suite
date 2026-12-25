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
import { ValuationPackage } from '../types';
import { fmtMult, fmtPct, fmtPrice, fmtUsdM } from '../utils/format';

interface OverviewTabProps {
  pkg: ValuationPackage;
}

export const OverviewTab: React.FC<OverviewTabProps> = ({ pkg }) => {
  const { ev_bridge: ev, football_field, market, financials, policy_notes } = pkg;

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
