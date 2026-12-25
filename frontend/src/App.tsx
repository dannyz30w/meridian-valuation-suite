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
  ScenarioCaseId,
  ValuationPackage,
} from './types';
import {
  buildScenarioUrl,
  CompsMode,
  parseScenarioFromUrl,
  ValidTabId,
} from './utils/urlScenario';

const TABS: { id: ValidTabId; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Overview & Football Field', icon: BarChart3 },
  { id: 'dcf', label: 'DCF & WACC Workbench', icon: Calculator },
  { id: 'financials', label: '3-Statement Financials', icon: FileSpreadsheet },
  { id: 'comps', label: 'Comparable Companies', icon: Layers },
  { id: 'lbo', label: 'LBO Model (IRR/MoM)', icon: Briefcase },
  { id: 'montecarlo', label: 'Monte Carlo DCF', icon: Activity },
  { id: 'audit', label: 'Audit Log & Provenance', icon: ShieldCheck },
];

function extractCases(data: ValuationPackage): Record<ScenarioCaseId, DCFAssumptions> {
  const map: Record<ScenarioCaseId, DCFAssumptions> = {
    bear: data.dcf.assumptions,
    base: data.dcf.assumptions,
    bull: data.dcf.assumptions,
  };
  for (const s of data.scenarios || []) {
    if (s.case === 'bear' || s.case === 'base' || s.case === 'bull') {
      map[s.case] = s.assumptions;
    }
  }
  return map;
}

export default function App() {
  const [ticker, setTicker] = useState('AAPL');
  const [pkg, setPkg] = useState<ValuationPackage | null>(null);
  const [assumptions, setAssumptions] = useState<DCFAssumptions | null>(null);
  const [baseAssumptions, setBaseAssumptions] = useState<DCFAssumptions | null>(null);
  const [savedCases, setSavedCases] = useState<Record<ScenarioCaseId, DCFAssumptions> | null>(null);
  const [activeCase, setActiveCase] = useState<ScenarioCaseId>('base');
  const [compsMode, setCompsMode] = useState<CompsMode>('ltm');
  const [lboAssumptions, setLboAssumptions] = useState<LBOAssumptions | null>(null);
  const [mcAssumptions, setMcAssumptions] = useState<MonteCarloAssumptions | null>(null);
  const [activeTab, setActiveTab] = useState<ValidTabId>('overview');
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

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 4000);
  }, []);

  const loadTicker = useCallback(
    async (
      targetTicker: string,
      forceRefresh = false,
      leases = false,
      midYear = true,
      clearUrl = true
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
        setBaseAssumptions(data.dcf.assumptions);
        setSavedCases(extractCases(data));
        setActiveCase('base');
        setCompsMode('ltm');
        setLboAssumptions(data.lbo.assumptions);
        setMcAssumptions(data.monte_carlo.assumptions);
        if (clearUrl) {
          window.history.replaceState(null, '', `${window.location.pathname}?ticker=${encodeURIComponent(data.ticker)}`);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setLoading(false);
      }
    },
    []
  );

  // Initial mount: hydrate directly from shareable URL overrides when present
  useEffect(() => {
    const parsed = parseScenarioFromUrl(window.location.search);
    if (parsed.tab) setActiveTab(parsed.tab);
    if (parsed.compsMode) setCompsMode(parsed.compsMode);

    const initTicker = parsed.ticker || 'AAPL';
    const initLeases = parsed.leases ?? false;
    const initMidYear = parsed.midYear ?? true;

    if (!parsed.hasOverrides) {
      loadTicker(initTicker, false, initLeases, initMidYear, false);
      return;
    }

    (async () => {
      setLoading(true);
      setError(null);
      try {
        const basePkg = await analyzeTicker(initTicker, {
          forceRefresh: false,
          includeOperatingLeases: initLeases,
          midYearConvention: initMidYear,
        });
        const mergedBase: DCFAssumptions = {
          ...basePkg.dcf.default_assumptions,
          ...parsed.dcfOverrides,
        };
        const mergedLbo: LBOAssumptions = {
          ...basePkg.lbo.default_assumptions,
          ...parsed.lboOverrides,
        };
        const targetPeers = parsed.peers ?? basePkg.comps.peer_tickers;
        const targetCase: ScenarioCaseId = parsed.activeCase ?? 'base';

        let updated = await recalculateDcf(
          basePkg.ticker,
          mergedBase,
          targetPeers,
          mergedLbo,
          undefined,
          targetCase,
          mergedBase
        );
        const cases = extractCases(updated);

        if (targetCase !== 'base') {
          updated = await recalculateDcf(
            basePkg.ticker,
            cases[targetCase],
            targetPeers,
            mergedLbo,
            undefined,
            targetCase,
            mergedBase
          );
        }

        setTicker(updated.ticker);
        setPkg(updated);
        setAssumptions(updated.dcf.assumptions);
        setBaseAssumptions(mergedBase);
        setSavedCases(extractCases(updated));
        setActiveCase(targetCase);
        setLboAssumptions(updated.lbo.assumptions);
        setMcAssumptions(updated.monte_carlo.assumptions);
        showToast(`Loaded shared scenario for ${updated.ticker} from URL`);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setLoading(false);
      }
    })();
  }, [loadTicker, showToast]);

  const handleUpdateAssumptions = useCallback(
    async (next: DCFAssumptions) => {
      setAssumptions(next);
      setRecalcError(null);
      if (!pkg) return;
      const nextBase = activeCase === 'base' ? next : (baseAssumptions ?? next);
      if (activeCase === 'base') setBaseAssumptions(next);
      try {
        const updated = await recalculateDcf(
          pkg.ticker,
          next,
          pkg.comps.peer_tickers,
          lboAssumptions ?? undefined,
          mcAssumptions ?? undefined,
          activeCase,
          nextBase
        );
        setPkg(updated);
        if (activeCase === 'base') {
          setSavedCases(extractCases(updated));
        } else {
          setSavedCases((prev) => ({ ...(prev ?? extractCases(updated)), [activeCase]: next }));
        }
      } catch (err) {
        setRecalcError(err instanceof Error ? err.message : String(err));
      }
    },
    [pkg, activeCase, baseAssumptions, lboAssumptions, mcAssumptions]
  );

  const handleSelectScenario = useCallback(
    async (targetCase: ScenarioCaseId) => {
      if (!pkg || !baseAssumptions) return;
      const casesMap = savedCases ?? extractCases(pkg);
      const targetAssumptions = casesMap[targetCase] ?? pkg.dcf.assumptions;
      setActiveCase(targetCase);
      setAssumptions(targetAssumptions);
      setRecalcError(null);
      try {
        const updated = await recalculateDcf(
          pkg.ticker,
          targetAssumptions,
          pkg.comps.peer_tickers,
          lboAssumptions ?? undefined,
          mcAssumptions ?? undefined,
          targetCase,
          baseAssumptions
        );
        setPkg(updated);
      } catch (err) {
        setRecalcError(err instanceof Error ? err.message : String(err));
      }
    },
    [pkg, baseAssumptions, savedCases, lboAssumptions, mcAssumptions]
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
          mcAssumptions ?? undefined,
          activeCase,
          baseAssumptions ?? undefined
        );
        setPkg(updated);
      } catch (err) {
        setLboError(err instanceof Error ? err.message : String(err));
      }
    },
    [pkg, assumptions, mcAssumptions, activeCase, baseAssumptions]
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
          pkg.comps.peer_tickers,
          activeCase,
          baseAssumptions ?? undefined
        );
        setPkg(updated);
        setMcAssumptions(updated.monte_carlo.assumptions);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setRunningMc(false);
      }
    },
    [pkg, assumptions, lboAssumptions, mcAssumptions, activeCase, baseAssumptions]
  );

  const handleToggleLeases = (val: boolean) => {
    if (!assumptions) return;
    handleUpdateAssumptions({ ...assumptions, include_operating_leases: val });
  };

  const handleToggleMidYear = (val: boolean) => {
    if (!assumptions) return;
    handleUpdateAssumptions({ ...assumptions, mid_year_convention: val });
  };

  const handleResetDefaults = async () => {
    if (!pkg) return;
    const def = pkg.dcf.default_assumptions;
    setActiveCase('base');
    setAssumptions(def);
    setBaseAssumptions(def);
    setRecalcError(null);
    try {
      const updated = await recalculateDcf(
        pkg.ticker,
        def,
        pkg.comps.peer_tickers,
        lboAssumptions ?? undefined,
        mcAssumptions ?? undefined,
        'base',
        def
      );
      setPkg(updated);
      setSavedCases(extractCases(updated));
    } catch (err) {
      setRecalcError(err instanceof Error ? err.message : String(err));
    }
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
        mcAssumptions ?? undefined,
        activeCase,
        baseAssumptions ?? undefined
      );
      setPkg(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUpdatingPeers(false);
    }
  };

  const handleCopyScenarioLink = async () => {
    if (!pkg || !assumptions || !lboAssumptions) return;
    const shareAssumptions = activeCase === 'base' ? assumptions : (baseAssumptions ?? assumptions);
    const url = buildScenarioUrl({
      ticker: pkg.ticker,
      tab: activeTab,
      activeCase,
      compsMode,
      peers: pkg.comps.peer_tickers,
      assumptions: shareAssumptions,
      defaultAssumptions: pkg.dcf.default_assumptions,
      lboAssumptions,
      defaultLboAssumptions: pkg.lbo.default_assumptions,
    });
    window.history.replaceState(null, '', url);
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = url;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
    }
    showToast('Copied shareable scenario link to clipboard');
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
        mcAssumptions ?? undefined,
        activeCase,
        baseAssumptions ?? undefined
      );
      showToast(`Exported 7-tab live-formula workbook: ${filename}`);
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
            assumptions?.mid_year_convention ?? true,
            true
          )
        }
        onToggleLeases={handleToggleLeases}
        onToggleMidYear={handleToggleMidYear}
        onCopyScenarioLink={handleCopyScenarioLink}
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
            {activeTab === 'overview' && (
              <OverviewTab
                pkg={pkg}
                activeCase={activeCase}
                onSelectScenario={handleSelectScenario}
              />
            )}
            {activeTab === 'dcf' && (
              <DcfWorkbenchTab
                pkg={pkg}
                assumptions={assumptions}
                activeCase={activeCase}
                onSelectScenario={handleSelectScenario}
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
                compsMode={compsMode}
                onChangeCompsMode={setCompsMode}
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
