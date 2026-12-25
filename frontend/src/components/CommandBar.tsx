import React, { useEffect, useState } from 'react';
import { Download, Link2, RefreshCw, Search, Building2 } from 'lucide-react';

interface CommandBarProps {
  activeTicker: string;
  companyName?: string;
  loading: boolean;
  exporting: boolean;
  includeLeases: boolean;
  midYear: boolean;
  onSelectTicker: (ticker: string, forceRefresh?: boolean) => void;
  onToggleLeases: (val: boolean) => void;
  onToggleMidYear: (val: boolean) => void;
  onCopyScenarioLink: () => void;
  onExport: () => void;
}

const QUICK_TICKERS = ['AAPL', 'COST', 'MSFT'];

export const CommandBar: React.FC<CommandBarProps> = ({
  activeTicker,
  companyName,
  loading,
  exporting,
  includeLeases,
  midYear,
  onSelectTicker,
  onToggleLeases,
  onToggleMidYear,
  onCopyScenarioLink,
  onExport,
}) => {
  const [query, setQuery] = useState(activeTicker);

  useEffect(() => {
    setQuery(activeTicker);
  }, [activeTicker]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = query.trim().toUpperCase();
    if (cleaned) onSelectTicker(cleaned, false);
  };

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800 bg-navy-900 text-white shadow-md">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-3">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded bg-blue-600 font-mono text-sm font-bold tracking-tight shadow-sm">
            MV
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold tracking-wide">Meridian Valuation Suite</span>
              <span className="rounded bg-navy-700 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-blue-200">
                SEC EDGAR Live
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-slate-300">
              <Building2 className="h-3 w-3" />
              <span className="max-w-[260px] truncate">
                {companyName ? `${companyName} (${activeTicker})` : 'Enter any US public ticker'}
              </span>
            </div>
          </div>
        </div>

        {/* Ticker search + Quick chips */}
        <div className="flex flex-wrap items-center gap-2">
          <form onSubmit={submit} className="relative flex items-center">
            <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value.toUpperCase())}
              placeholder="Ticker (e.g. AAPL)"
              className="h-8 w-36 rounded-l border border-slate-600 bg-slate-800 pl-8 pr-2 font-mono text-xs font-semibold uppercase text-white placeholder-slate-400 focus:border-blue-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={loading}
              className="h-8 rounded-r bg-blue-600 px-3 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-60"
            >
              {loading ? 'Loading…' : 'Analyze'}
            </button>
          </form>

          <div className="flex items-center gap-1 rounded bg-slate-800/80 p-0.5">
            {QUICK_TICKERS.map((t) => (
              <button
                key={t}
                type="button"
                disabled={loading}
                onClick={() => {
                  setQuery(t);
                  onSelectTicker(t, false);
                }}
                className={`rounded px-2 py-1 font-mono text-[11px] font-semibold transition ${
                  activeTicker === t
                    ? 'bg-white text-navy-900 shadow-sm'
                    : 'text-slate-300 hover:bg-slate-700 hover:text-white'
                }`}
              >
                {t}
              </button>
            ))}
          </div>
        </div>

        {/* Policy toggles & Export CTA */}
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex cursor-pointer items-center gap-1.5 rounded border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-[11px] text-slate-200 hover:border-slate-500">
            <input
              type="checkbox"
              checked={includeLeases}
              onChange={(e) => onToggleLeases(e.target.checked)}
              className="h-3.5 w-3.5 rounded accent-blue-500"
            />
            <span>Incl. Leases</span>
          </label>

          <label className="flex cursor-pointer items-center gap-1.5 rounded border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-[11px] text-slate-200 hover:border-slate-500">
            <input
              type="checkbox"
              checked={midYear}
              onChange={(e) => onToggleMidYear(e.target.checked)}
              className="h-3.5 w-3.5 rounded accent-blue-500"
            />
            <span>Mid-Year DCF</span>
          </label>

          <button
            type="button"
            disabled={loading}
            onClick={onCopyScenarioLink}
            title="Copy shareable URL with current ticker & assumption overrides"
            className="flex h-8 items-center gap-1 rounded border border-slate-600 bg-slate-800 px-2.5 text-xs font-medium text-blue-200 hover:bg-slate-700 hover:text-white disabled:opacity-60"
          >
            <Link2 className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Copy Link</span>
          </button>

          <button
            type="button"
            disabled={loading}
            onClick={() => onSelectTicker(activeTicker, true)}
            title="Force refresh SEC & Market cache"
            className="flex h-8 items-center gap-1 rounded border border-slate-600 bg-slate-800 px-2.5 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span className="hidden sm:inline">Refresh</span>
          </button>

          <button
            type="button"
            disabled={exporting || loading}
            onClick={onExport}
            className="flex h-8 items-center gap-1.5 rounded bg-emerald-600 px-3 text-xs font-semibold text-white shadow-sm hover:bg-emerald-500 disabled:opacity-60"
          >
            <Download className="h-3.5 w-3.5" />
            <span>{exporting ? 'Exporting…' : 'Export Auditable .xlsx'}</span>
          </button>
        </div>
      </div>
    </header>
  );
};
