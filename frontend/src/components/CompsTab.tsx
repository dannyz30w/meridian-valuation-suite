import React, { useState } from 'react';
import { AlertTriangle, Plus, X } from 'lucide-react';
import { ValuationPackage } from '../types';
import { CompsMode } from '../utils/urlScenario';
import { fmtMult, fmtPct, fmtPrice, fmtUsdM } from '../utils/format';

interface CompsTabProps {
  pkg: ValuationPackage;
  compsMode: CompsMode;
  onChangeCompsMode: (mode: CompsMode) => void;
  updatingPeers: boolean;
  onUpdatePeers: (peers: string[]) => void;
}

export const CompsTab: React.FC<CompsTabProps> = ({
  pkg,
  compsMode,
  onChangeCompsMode,
  updatingPeers,
  onUpdatePeers,
}) => {
  const { comps } = pkg;
  const [newPeer, setNewPeer] = useState('');
  const showNtm = compsMode === 'ntm' && Boolean(comps.ntm);

  const addPeer = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = newPeer.trim().toUpperCase();
    if (!cleaned || cleaned === pkg.ticker || comps.peer_tickers.includes(cleaned)) return;
    setNewPeer('');
    onUpdatePeers([...comps.peer_tickers, cleaned]);
  };

  const removePeer = (t: string) => {
    onUpdatePeers(comps.peer_tickers.filter((p) => p !== t));
  };

  const statsRows = [
    { label: '25th Percentile', getter: (s: typeof comps.summary_stats.ev_revenue) => s.p25 },
    { label: 'Median', getter: (s: typeof comps.summary_stats.ev_revenue) => s.median, bold: true },
    { label: 'Mean', getter: (s: typeof comps.summary_stats.ev_revenue) => s.mean },
    { label: '75th Percentile', getter: (s: typeof comps.summary_stats.ev_revenue) => s.p75 },
  ];

  return (
    <div className="space-y-4">
      {/* Peer Controls + LTM / NTM Toggle */}
      <section className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center rounded bg-slate-100 p-0.5 ring-1 ring-slate-200">
            <button
              type="button"
              onClick={() => onChangeCompsMode('ltm')}
              className={`rounded px-2.5 py-1 text-[11px] font-semibold transition ${
                compsMode === 'ltm'
                  ? 'bg-navy-800 text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Trailing LTM (SEC Audited)
            </button>
            <button
              type="button"
              onClick={() => onChangeCompsMode('ntm')}
              className={`rounded px-2.5 py-1 text-[11px] font-semibold transition ${
                compsMode === 'ntm'
                  ? 'bg-sky-700 text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Forward NTM (Consensus)
            </button>
          </div>
          <span className="text-xs font-semibold text-slate-700">Peers:</span>
          {comps.peer_tickers.map((t) => (
            <span
              key={t}
              className="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-slate-100 px-2.5 py-0.5 font-mono text-xs font-semibold text-slate-800"
            >
              {t}
              <button
                type="button"
                disabled={updatingPeers}
                onClick={() => removePeer(t)}
                className="text-slate-500 hover:text-rose-600"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
        <form onSubmit={addPeer} className="flex items-center gap-1.5">
          <input
            type="text"
            value={newPeer}
            onChange={(e) => setNewPeer(e.target.value.toUpperCase())}
            placeholder="Add ticker..."
            className="h-8 w-28 rounded border border-slate-300 px-2 font-mono text-xs uppercase focus:border-blue-600 focus:outline-none"
          />
          <button
            type="submit"
            disabled={updatingPeers}
            className="flex h-8 items-center gap-1 rounded bg-navy-800 px-3 text-xs font-semibold text-white hover:bg-navy-700 disabled:opacity-60"
          >
            <Plus className="h-3.5 w-3.5" /> {updatingPeers ? 'Updating…' : 'Add Peer'}
          </button>
        </form>
      </section>

      {showNtm && comps.ntm && (
        <div className="flex items-start gap-2 rounded-lg border border-sky-300 bg-sky-50 px-3 py-2.5 text-xs text-sky-950">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-sky-700" />
          <div>
            <span className="font-semibold">Consensus Estimates Disclosure: </span>
            {comps.ntm.disclaimer}{' '}
            <span className="font-mono text-[11px] text-sky-800">
              ({comps.ntm.coverage_count}/{comps.peer_tickers.length} peers covered)
            </span>
          </div>
        </div>
      )}

      {comps.peer_warning && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2.5 text-xs text-amber-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <span className="font-semibold">Generic Peer Fallback Warning: </span>
            {comps.peer_warning}
          </div>
        </div>
      )}

      {Object.keys(comps.failed_peers).length > 0 && (
        <div className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          Skipped peers (missing SEC data or quote):{' '}
          {Object.entries(comps.failed_peers)
            .map(([k, v]) => `${k} (${v})`)
            .join('; ')}
        </div>
      )}

      {showNtm && comps.ntm ? (
        <>
          {/* Forward NTM Multiples Table */}
          <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 bg-sky-900 px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-white">
              Forward (NTM) Consensus Trading Multiples ($M — Yahoo Finance Estimates)
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="border-b border-slate-200 bg-slate-100 text-slate-700">
                  <tr>
                    <th className="px-3 py-2 text-left font-semibold">Ticker</th>
                    <th className="px-3 py-2 text-left font-semibold">Company</th>
                    <th className="px-3 py-2 text-right font-semibold">Price</th>
                    <th className="px-3 py-2 text-right font-semibold">EV</th>
                    <th className="px-3 py-2 text-right font-semibold">NTM Rev</th>
                    <th className="px-3 py-2 text-right font-semibold">NTM EBITDA*</th>
                    <th className="px-3 py-2 text-right font-semibold">Fwd EPS</th>
                    <th className="px-3 py-2 text-right font-semibold">NTM EV/Rev</th>
                    <th className="px-3 py-2 text-right font-semibold">NTM EV/EBITDA</th>
                    <th className="px-3 py-2 text-right font-semibold">NTM P/E</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {comps.ntm.companies.map((c) => (
                    <tr
                      key={c.ticker}
                      className={c.is_target ? 'bg-sky-50/80 font-semibold text-navy-900' : 'hover:bg-slate-50'}
                    >
                      <td className="num px-3 py-2 font-bold">{c.ticker}</td>
                      <td className="px-3 py-2">
                        <div className="flex max-w-[230px] items-center gap-1.5">
                          <span className="truncate">{c.company_name}</span>
                          {c.is_target && (
                            <span className="shrink-0 rounded bg-sky-800 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-white">
                              Target
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="num px-3 py-2 text-right">{fmtPrice(c.share_price)}</td>
                      <td className="num px-3 py-2 text-right">{fmtUsdM(c.enterprise_value)}</td>
                      <td className="num px-3 py-2 text-right">{fmtUsdM(c.ntm_revenue)}</td>
                      <td className="num px-3 py-2 text-right">{fmtUsdM(c.ntm_ebitda)}</td>
                      <td className="num px-3 py-2 text-right">{fmtPrice(c.forward_eps)}</td>
                      <td className="num px-3 py-2 text-right">{fmtMult(c.ntm_ev_revenue)}</td>
                      <td className="num px-3 py-2 text-right">{fmtMult(c.ntm_ev_ebitda)}</td>
                      <td className="num px-3 py-2 text-right">{fmtMult(c.ntm_pe)}</td>
                    </tr>
                  ))}
                  {statsRows.map((sr) => (
                    <tr
                      key={sr.label}
                      className={sr.bold ? 'border-t-2 border-sky-900 bg-slate-100 font-bold' : 'bg-slate-50/70'}
                    >
                      <td colSpan={7} className="px-3 py-1.5 text-right text-slate-700">
                        Peer {sr.label} (Excl. {pkg.ticker})
                      </td>
                      <td className="num px-3 py-1.5 text-right">{fmtMult(sr.getter(comps.ntm!.summary_stats.ev_revenue))}</td>
                      <td className="num px-3 py-1.5 text-right">{fmtMult(sr.getter(comps.ntm!.summary_stats.ev_ebitda))}</td>
                      <td className="num px-3 py-1.5 text-right">{fmtMult(sr.getter(comps.ntm!.summary_stats.pe))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="border-t border-slate-100 px-3 py-1.5 text-[10px] italic text-slate-500">
              *Implied NTM EBITDA applies each company&apos;s SEC-audited LTM EBITDA margin to consensus NTM Revenue.
            </div>
          </section>

          {/* NTM Implied Valuation Table */}
          <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 bg-slate-100 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-navy-900">
              Implied {pkg.ticker} Share Price from Forward NTM Peer Multiples
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-4 py-2 text-left font-semibold">Multiple</th>
                    <th className="px-4 py-2 text-right font-semibold">{pkg.ticker} NTM Metric ($M)</th>
                    <th className="px-4 py-2 text-right font-semibold">25th Mult</th>
                    <th className="px-4 py-2 text-right font-semibold">Median Mult</th>
                    <th className="px-4 py-2 text-right font-semibold">75th Mult</th>
                    <th className="px-4 py-2 text-right font-semibold">Implied Low</th>
                    <th className="px-4 py-2 text-right font-semibold">Implied Mid</th>
                    <th className="px-4 py-2 text-right font-semibold">Implied High</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {comps.ntm.implied_ranges.map((rng) => (
                    <tr key={rng.metric} className="hover:bg-slate-50">
                      <td className="px-4 py-2 font-semibold">{rng.label}</td>
                      <td className="num px-4 py-2 text-right">{fmtUsdM(rng.target_metric_value)}</td>
                      <td className="num px-4 py-2 text-right">{fmtMult(rng.low_multiple)}</td>
                      <td className="num px-4 py-2 text-right font-semibold">{fmtMult(rng.mid_multiple)}</td>
                      <td className="num px-4 py-2 text-right">{fmtMult(rng.high_multiple)}</td>
                      <td className="num px-4 py-2 text-right">{fmtPrice(rng.low_share_price)}</td>
                      <td className="num px-4 py-2 text-right font-bold text-navy-900">{fmtPrice(rng.mid_share_price)}</td>
                      <td className="num px-4 py-2 text-right">{fmtPrice(rng.high_share_price)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : (
        <>
          {/* Multiples Table (Trailing LTM SEC-Audited) */}
          <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 bg-navy-800 px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-white">
              Comparable Company Trading Multiples ($M, LTM)
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="border-b border-slate-200 bg-slate-100 text-slate-700">
                  <tr>
                    <th className="px-3 py-2 text-left font-semibold">Ticker</th>
                    <th className="px-3 py-2 text-left font-semibold">Company</th>
                    <th className="px-3 py-2 text-right font-semibold">Price</th>
                    <th className="px-3 py-2 text-right font-semibold">Mkt Cap</th>
                    <th className="px-3 py-2 text-right font-semibold">EV</th>
                    <th className="px-3 py-2 text-right font-semibold">LTM Rev</th>
                    <th className="px-3 py-2 text-right font-semibold">EBITDA Margin</th>
                    <th className="px-3 py-2 text-right font-semibold">EV/Rev</th>
                    <th className="px-3 py-2 text-right font-semibold">EV/EBITDA</th>
                    <th className="px-3 py-2 text-right font-semibold">EV/EBIT</th>
                    <th className="px-3 py-2 text-right font-semibold">P/E</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {comps.companies.map((c) => (
                    <tr key={c.ticker} className={c.is_target ? 'bg-blue-50/70 font-semibold text-navy-900' : 'hover:bg-slate-50'}>
                      <td className="num px-3 py-2 font-bold">{c.ticker}</td>
                      <td className="px-3 py-2">
                        <div className="flex max-w-[230px] items-center gap-1.5">
                          <span className="truncate">{c.company_name}</span>
                          {c.is_target && (
                            <span className="shrink-0 rounded bg-navy-800 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-white">
                              Target
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="num px-3 py-2 text-right">{fmtPrice(c.share_price)}</td>
                      <td className="num px-3 py-2 text-right">{fmtUsdM(c.market_cap)}</td>
                      <td className="num px-3 py-2 text-right">{fmtUsdM(c.enterprise_value)}</td>
                      <td className="num px-3 py-2 text-right">{fmtUsdM(c.ltm_revenue)}</td>
                      <td className="num px-3 py-2 text-right">{fmtPct(c.ebitda_margin, 1)}</td>
                      <td className="num px-3 py-2 text-right">{fmtMult(c.ev_revenue)}</td>
                      <td className="num px-3 py-2 text-right">{fmtMult(c.ev_ebitda)}</td>
                      <td className="num px-3 py-2 text-right">{fmtMult(c.ev_ebit)}</td>
                      <td className="num px-3 py-2 text-right">{fmtMult(c.pe)}</td>
                    </tr>
                  ))}
                  {statsRows.map((sr) => (
                    <tr
                      key={sr.label}
                      className={sr.bold ? 'border-t-2 border-navy-800 bg-slate-100 font-bold' : 'bg-slate-50/70'}
                    >
                      <td colSpan={7} className="px-3 py-1.5 text-right text-slate-700">
                        Peer {sr.label} (Excl. {pkg.ticker})
                      </td>
                      <td className="num px-3 py-1.5 text-right">{fmtMult(sr.getter(comps.summary_stats.ev_revenue))}</td>
                      <td className="num px-3 py-1.5 text-right">{fmtMult(sr.getter(comps.summary_stats.ev_ebitda))}</td>
                      <td className="num px-3 py-1.5 text-right">{fmtMult(sr.getter(comps.summary_stats.ev_ebit))}</td>
                      <td className="num px-3 py-1.5 text-right">{fmtMult(sr.getter(comps.summary_stats.pe))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Implied Valuation Table */}
          <section className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 bg-slate-100 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-navy-900">
              Implied {pkg.ticker} Share Price from Peer Multiples
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-4 py-2 text-left font-semibold">Multiple</th>
                    <th className="px-4 py-2 text-right font-semibold">{pkg.ticker} LTM Metric</th>
                    <th className="px-4 py-2 text-right font-semibold">25th Mult</th>
                    <th className="px-4 py-2 text-right font-semibold">Median Mult</th>
                    <th className="px-4 py-2 text-right font-semibold">75th Mult</th>
                    <th className="px-4 py-2 text-right font-semibold">Implied Low</th>
                    <th className="px-4 py-2 text-right font-semibold">Implied Mid</th>
                    <th className="px-4 py-2 text-right font-semibold">Implied High</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {comps.implied_ranges.map((rng) => (
                    <tr key={rng.metric} className="hover:bg-slate-50">
                      <td className="px-4 py-2 font-semibold">{rng.label}</td>
                      <td className="num px-4 py-2 text-right">{fmtUsdM(rng.target_metric_value)}</td>
                      <td className="num px-4 py-2 text-right">{fmtMult(rng.low_multiple)}</td>
                      <td className="num px-4 py-2 text-right font-semibold">{fmtMult(rng.mid_multiple)}</td>
                      <td className="num px-4 py-2 text-right">{fmtMult(rng.high_multiple)}</td>
                      <td className="num px-4 py-2 text-right">{fmtPrice(rng.low_share_price)}</td>
                      <td className="num px-4 py-2 text-right font-bold text-navy-900">{fmtPrice(rng.mid_share_price)}</td>
                      <td className="num px-4 py-2 text-right">{fmtPrice(rng.high_share_price)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
};
