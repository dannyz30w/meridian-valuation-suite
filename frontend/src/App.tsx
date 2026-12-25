import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Briefcase,
  Calculator,
  CheckCircle2,
  FileSpreadsheet,
  Layers,
  ShieldCheck,
} from 'lucide-react';
import {
  analyzeTicker,
  downloadWorkbookXlsx,
  recalculateDcf,
  recalculateLbo,
  runMonteCarloSim,
  updatePeers,
} from './api/client';
import { AuditLogTab } from './components/AuditLogTab';
import { CommandBar } from './components/CommandBar';
import { CompsTab } from './components/CompsTab';
import { DcfWorkbenchTab } from './components/DcfWorkbenchTab';
import { FinancialsTab } from './components/FinancialsTab';
import { KpiRibbon } from './components/KpiRibbon';
import { LboTab } from './components/LboTab';
import { MonteCarloTab } from './components/MonteCarloTab';
import { OverviewTab } from './components/OverviewTab';
import { ProvenanceDrawer } from './components/ProvenanceDrawer';
import {
  CellValue,
  DCFAssumptions,
  LBOAssumptions,
  MonteCarloAssumptions,
  ValuationPackage,
} from './types';

type TabId = 'overview' | 'dcf' | 'financials' | 'comps' | 'lbo' | 'montecarlo' | 'audit';

const TABS: { id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Overview & Football Field', icon: BarChart3 },
  { id: 'dcf', label: 'DCF & WACC Workbench', icon: Calculator },
  { id: 'financials', label: '3-Statement Financials', icon: FileSpreadsheet },
  { id: 'comps', label: 'Comparable Companies', icon: Layers },
  { id: 'lbo', label: 'LBO Model (IRR/MoM)', icon: Briefcase },
  { id: 'montecarlo', label: 'Monte Carlo DCF', icon: Activity },
  { id: 'audit', label: 'Audit Log & Provenance', icon: ShieldCheck },
];

export default function App() {
  const [ticker, setTicker] = useState('AAPL');
  const [pkg, setPkg] = useState<ValuationPackage | null>(null);
  const [assumptions, setAssumptions] = useState<DCFAssumptions | null>(null);
  const [lboAssumptions, setLboAssumptions] = useState<LBOAssumptions | null>(null);
  const [mcAssumptions, setMcAssumptions] = useState<MonteCarloAssumptions | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>('overview');
  const [loading, setLoading] = useState(false);
  const [updatingPeers, setUpdatingPeers] = useState(false);
  const [runningMc, setRunningMc] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recalcError, setRecalcError] = useState<string | null>(null);
  const [lboError, setLboError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [inspectCell, setInspectCell] = useState<{
    statement: string;
    period: string;
    data: CellValue;
  } | null>(null);

  const loadTicker = useCallback(
    async (
      targetTicker: string,
      forceRefresh = false,
      leases = false,
      midYear = true
    ) => {
      setLoading(true);
      setError(null);
      setRecalcError(null);
      setLboError(null);
      try {
        const data = await analyzeTicker(targetTicker, {
          forceRefresh,
          includeOperatingLeases: leases,
          midYearConvention: midYear,
        });
        setTicker(data.ticker);
        setPkg(data);
        setAssumptions(data.dcf.assumptions);
        setLboAssumptions(data.lbo.assumptions);
        setMcAssumptions(data.monte_carlo.assumptions);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    loadTicker('AAPL', false, false, true);
  }, [loadTicker]);

  const handleUpdateAssumptions = useCallback(
    async (next: DCFAssumptions) => {
      setAssumptions(next);
      setRecalcError(null);
      if (!pkg) return;
      try {
        const updated = await recalculateDcf(
          pkg.ticker,
          next,
          pkg.comps.peer_tickers,
          lboAssumptions ?? undefined,
          mcAssumptions ?? undefined
        );
        setPkg(updated);
      } catch (err) {
        setRecalcError(err instanceof Error ? err.message : String(err));
      }
    },
    [pkg, lboAssumptions, mcAssumptions]
  );

  const handleUpdateLboAssumptions = useCallback(
    async (next: LBOAssumptions) => {
      setLboAssumptions(next);
      setLboError(null);
      if (!pkg || !assumptions) return;
      try {
        const updated = await recalculateLbo(
          pkg.ticker,
          assumptions,
          next,
          pkg.comps.peer_tickers,
          mcAssumptions ?? undefined
        );
        setPkg(updated);
      } catch (err) {
        setLboError(err instanceof Error ? err.message : String(err));
      }
    },
    [pkg, assumptions, mcAssumptions]
  );

  const handleRunMonteCarlo = useCallback(
    async (override?: MonteCarloAssumptions) => {
      const target = override ?? mcAssumptions;
      if (!pkg || !assumptions || !target) return;
      setRunningMc(true);
      setError(null);
      try {
        const updated = await runMonteCarloSim(
          pkg.ticker,
          assumptions,
          target,
          lboAssumptions ?? undefined,
          pkg.comps.peer_tickers
        );
        setPkg(updated);
        setMcAssumptions(updated.monte_carlo.assumptions);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setRunningMc(false);
      }
    },
    [pkg, assumptions, lboAssumptions, mcAssumptions]
  );

  const handleToggleLeases = (val: boolean) => {
    if (!assumptions) return;
    handleUpdateAssumptions({ ...assumptions, include_operating_leases: val });
  };

  const handleToggleMidYear = (val: boolean) => {
    if (!assumptions) return;
    handleUpdateAssumptions({ ...assumptions, mid_year_convention: val });
  };

  const handleResetDefaults = () => {
    if (!pkg) return;
    handleUpdateAssumptions(pkg.dcf.default_assumptions);
  };

  const handleResetLboDefaults = () => {
    if (!pkg) return;
    handleUpdateLboAssumptions(pkg.lbo.default_assumptions);
  };

  const handleUpdatePeers = async (nextPeers: string[]) => {
    if (!pkg || !assumptions) return;
    setUpdatingPeers(true);
    setError(null);
    try {
      const updated = await updatePeers(
        pkg.ticker,
        nextPeers,
        assumptions,
        lboAssumptions ?? undefined,
        mcAssumptions ?? undefined
      );
      setPkg(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUpdatingPeers(false);
    }
  };

  const handleExport = async () => {
    if (!pkg || !assumptions) return;
    setExporting(true);
    setError(null);
    try {
      const filename = await downloadWorkbookXlsx(
        pkg.ticker,
        assumptions,
        pkg.comps.peer_tickers,
        lboAssumptions ?? undefined,
        mcAssumptions ?? undefined
      );
      setToast(`Exported 7-tab live-formula workbook: ${filename}`);
      setTimeout(() => setToast(null), 4000);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <CommandBar
        activeTicker={ticker}
        companyName={pkg?.company_name}
        loading={loading}
        exporting={exporting}
        includeLeases={assumptions?.include_operating_leases ?? false}
        midYear={assumptions?.mid_year_convention ?? true}
        onSelectTicker={(t, force) =>
          loadTicker(
            t,
            force,
            assumptions?.include_operating_leases ?? false,
            assumptions?.mid_year_convention ?? true
          )
        }
        onToggleLeases={handleToggleLeases}
        onToggleMidYear={handleToggleMidYear}
        onExport={handleExport}
      />

      {toast && (
        <div className="fixed bottom-4 right-4 z-50 flex items-center gap-2 rounded-lg bg-emerald-700 px-4 py-2.5 text-xs font-semibold text-white shadow-xl">
          <CheckCircle2 className="h-4 w-4" />
          {toast}
        </div>
      )}

      {pkg && <KpiRibbon pkg={pkg} onOpenAudit={() => setActiveTab('audit')} />}

      {/* Navigation Tabs */}
      <nav className="border-b border-slate-200 bg-white">
        <div className="no-scrollbar mx-auto flex max-w-[1440px] gap-1 overflow-x-auto px-4">
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActiveTab(id)}
                className={`flex shrink-0 items-center gap-1.5 border-b-2 px-2.5 py-2.5 text-xs font-semibold transition ${
                  active
                    ? 'border-navy-800 text-navy-900'
                    : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            );
          })}
        </div>
      </nav>

      {/* Main Content */}
      <main className="mx-auto max-w-[1440px] px-4 py-5">
        {error && (
          <div className="mb-4 rounded-lg border border-rose-300 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-900">
            <strong>Error:</strong> {error}
          </div>
        )}

        {loading && !pkg ? (
          <div className="flex flex-col items-center justify-center rounded-lg border border-slate-200 bg-white py-20 shadow-sm">
            <div className="h-8 w-8 animate-spin rounded-full border-4 border-slate-200 border-t-navy-800" />
            <p className="mt-3 text-sm font-semibold text-navy-900">
              Pulling SEC EDGAR XBRL filings & live market data for {ticker}…
            </p>
            <p className="mt-1 text-xs text-slate-500">
              First run caches companyfacts & peer filings locally for instant repeat analysis.
            </p>
          </div>
        ) : pkg && assumptions && lboAssumptions && mcAssumptions ? (
          <>
            {activeTab === 'overview' && <OverviewTab pkg={pkg} />}
            {activeTab === 'dcf' && (
              <DcfWorkbenchTab
                pkg={pkg}
                assumptions={assumptions}
                onUpdateAssumptions={handleUpdateAssumptions}
                onResetDefaults={handleResetDefaults}
                recalcError={recalcError}
              />
            )}
            {activeTab === 'financials' && (
              <FinancialsTab
                pkg={pkg}
                onInspectCell={(statement, period, data) =>
                  setInspectCell({ statement, period, data })
                }
              />
            )}
            {activeTab === 'comps' && (
              <CompsTab
                pkg={pkg}
                updatingPeers={updatingPeers}
                onUpdatePeers={handleUpdatePeers}
              />
            )}
            {activeTab === 'lbo' && (
              <LboTab
                pkg={pkg}
                assumptions={lboAssumptions}
                onUpdateAssumptions={handleUpdateLboAssumptions}
                onResetDefaults={handleResetLboDefaults}
                error={lboError}
              />
            )}
            {activeTab === 'montecarlo' && (
              <MonteCarloTab
                pkg={pkg}
                assumptions={mcAssumptions}
                running={runningMc}
                onChangeAssumptions={setMcAssumptions}
                onRun={handleRunMonteCarlo}
              />
            )}
            {activeTab === 'audit' && <AuditLogTab pkg={pkg} />}
          </>
        ) : null}
      </main>

      <ProvenanceDrawer cell={inspectCell} onClose={() => setInspectCell(null)} />
    </div>
  );
}
