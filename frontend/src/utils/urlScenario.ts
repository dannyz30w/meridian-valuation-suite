import { DCFAssumptions, LBOAssumptions, ScenarioCaseId } from '../types';

export type ValidTabId = 'overview' | 'dcf' | 'financials' | 'comps' | 'lbo' | 'montecarlo' | 'audit';
export type CompsMode = 'ltm' | 'ntm';

const VALID_TABS: Set<string> = new Set([
  'overview',
  'dcf',
  'financials',
  'comps',
  'lbo',
  'montecarlo',
  'audit',
]);

export interface ParsedScenarioUrl {
  ticker?: string;
  tab?: ValidTabId;
  activeCase?: ScenarioCaseId;
  leases?: boolean;
  midYear?: boolean;
  peers?: string[];
  compsMode?: CompsMode;
  dcfOverrides: Partial<DCFAssumptions>;
  lboOverrides: Partial<LBOAssumptions>;
  hasOverrides: boolean;
}

function parsePct(raw: string | null, min: number, max: number): number | undefined {
  if (!raw) return undefined;
  const n = Number(raw);
  if (!Number.isFinite(n)) return undefined;
  const dec = n / 100;
  return dec >= min && dec <= max ? dec : undefined;
}

function parseNum(raw: string | null, min: number, max: number): number | undefined {
  if (!raw) return undefined;
  const n = Number(raw);
  if (!Number.isFinite(n)) return undefined;
  return n >= min && n <= max ? n : undefined;
}

function parsePctList5(raw: string | null, min: number, max: number): number[] | undefined {
  if (!raw) return undefined;
  const parts = raw.split(',').map((s) => s.trim());
  if (parts.length !== 5) return undefined;
  const vals: number[] = [];
  for (const p of parts) {
    const v = parsePct(p, min, max);
    if (v === undefined) return undefined;
    vals.push(v);
  }
  return vals;
}

export function parseScenarioFromUrl(search: string): ParsedScenarioUrl {
  const params = new URLSearchParams(search);
  const tickerRaw = params.get('ticker')?.trim().toUpperCase();
  const ticker = tickerRaw && /^[A-Z0-9.-]{1,10}$/.test(tickerRaw) ? tickerRaw : undefined;

  const tabRaw = params.get('tab')?.trim().toLowerCase();
  const tab = tabRaw && VALID_TABS.has(tabRaw) ? (tabRaw as ValidTabId) : undefined;

  const caseRaw = params.get('case')?.trim().toLowerCase();
  const activeCase =
    caseRaw === 'bear' || caseRaw === 'base' || caseRaw === 'bull'
      ? (caseRaw as ScenarioCaseId)
      : undefined;

  const leasesRaw = params.get('leases');
  const leases = leasesRaw === '1' || leasesRaw === 'true' ? true : leasesRaw === '0' || leasesRaw === 'false' ? false : undefined;

  const myRaw = params.get('my');
  const midYear = myRaw === '1' || myRaw === 'true' ? true : myRaw === '0' || myRaw === 'false' ? false : undefined;

  const peersRaw = params.get('peers');
  const peers = peersRaw
    ? peersRaw
        .split(',')
        .map((p) => p.trim().toUpperCase())
        .filter((p) => /^[A-Z0-9.-]{1,10}$/.test(p))
    : undefined;

  const compsRaw = params.get('comps')?.trim().toLowerCase();
  const compsMode = compsRaw === 'ntm' || compsRaw === 'ltm' ? (compsRaw as CompsMode) : undefined;

  const dcfOverrides: Partial<DCFAssumptions> = {};
  const rg = parsePctList5(params.get('rg'), -0.35, 0.6);
  if (rg) dcfOverrides.revenue_growth = rg;
  const em = parsePctList5(params.get('em'), -0.2, 0.75);
  if (em) dcfOverrides.ebit_margin = em;
  const tax = parsePct(params.get('tax'), 0, 0.6);
  if (tax !== undefined) dcfOverrides.tax_rate = tax;
  const da = parsePct(params.get('da'), 0, 0.5);
  if (da !== undefined) dcfOverrides.da_pct_rev = da;
  const capex = parsePct(params.get('capex'), 0, 0.6);
  if (capex !== undefined) dcfOverrides.capex_pct_rev = capex;
  const nwc = parsePct(params.get('nwc'), -0.5, 0.5);
  if (nwc !== undefined) dcfOverrides.nwc_pct_rev = nwc;
  const rf = parsePct(params.get('rf'), 0, 0.15);
  if (rf !== undefined) dcfOverrides.risk_free_rate = rf;
  const erp = parsePct(params.get('erp'), 0.01, 0.12);
  if (erp !== undefined) dcfOverrides.equity_risk_premium = erp;
  const beta = parseNum(params.get('beta'), 0.1, 4.0);
  if (beta !== undefined) dcfOverrides.beta = beta;
  const kd = parsePct(params.get('kd'), 0.005, 0.25);
  if (kd !== undefined) dcfOverrides.pretax_cost_of_debt = kd;
  const tg = parsePct(params.get('tg'), -0.02, 0.08);
  if (tg !== undefined) dcfOverrides.terminal_growth_rate = tg;
  const exitMult = parseNum(params.get('exit'), 2.0, 80.0);
  if (exitMult !== undefined) dcfOverrides.exit_ebitda_multiple = exitMult;
  if (leases !== undefined) dcfOverrides.include_operating_leases = leases;
  if (midYear !== undefined) dcfOverrides.mid_year_convention = midYear;

  const lboOverrides: Partial<LBOAssumptions> = {};
  const lboPrem = parsePct(params.get('lbo_prem'), -0.3, 1.0);
  if (lboPrem !== undefined) lboOverrides.offer_premium_pct = lboPrem;
  const lboSen = parseNum(params.get('lbo_sen'), 0, 10);
  if (lboSen !== undefined) lboOverrides.senior_debt_ebitda = lboSen;
  const lboSub = parseNum(params.get('lbo_sub'), 0, 8);
  if (lboSub !== undefined) lboOverrides.sub_debt_ebitda = lboSub;
  const lboExit = parseNum(params.get('lbo_exit'), 2, 80);
  if (lboExit !== undefined) lboOverrides.exit_ebitda_multiple = lboExit;
  const lboSweep = params.get('lbo_sweep');
  if (lboSweep === '1' || lboSweep === 'true') lboOverrides.cash_sweep_enabled = true;
  if (lboSweep === '0' || lboSweep === 'false') lboOverrides.cash_sweep_enabled = false;

  const hasOverrides =
    Boolean(peers && peers.length > 0) ||
    Object.keys(dcfOverrides).length > 0 ||
    Object.keys(lboOverrides).length > 0 ||
    (activeCase !== undefined && activeCase !== 'base');

  return {
    ticker,
    tab,
    activeCase,
    leases,
    midYear,
    peers: peers && peers.length > 0 ? peers : undefined,
    compsMode,
    dcfOverrides,
    lboOverrides,
    hasOverrides,
  };
}

function listDiffers(a: number[], b: number[], eps = 1e-4): boolean {
  if (a.length !== b.length) return true;
  return a.some((v, i) => Math.abs(v - b[i]) > eps);
}

function fmtPctClean(val: number, dec = 2): string {
  return (val * 100).toFixed(dec).replace(/\.?0+$/, '') || '0';
}

export function buildScenarioUrl(state: {
  ticker: string;
  tab: ValidTabId;
  activeCase: ScenarioCaseId;
  compsMode: CompsMode;
  peers: string[];
  assumptions: DCFAssumptions;
  defaultAssumptions: DCFAssumptions;
  lboAssumptions: LBOAssumptions;
  defaultLboAssumptions: LBOAssumptions;
}): string {
  const params = new URLSearchParams();
  params.set('ticker', state.ticker);
  if (state.tab !== 'overview') params.set('tab', state.tab);
  if (state.activeCase !== 'base') params.set('case', state.activeCase);
  if (state.compsMode === 'ntm') params.set('comps', 'ntm');
  if (state.peers.length > 0) params.set('peers', state.peers.join(','));

  const a = state.assumptions;
  const d = state.defaultAssumptions;
  if (a.include_operating_leases) params.set('leases', '1');
  if (!a.mid_year_convention) params.set('my', '0');

  if (listDiffers(a.revenue_growth, d.revenue_growth)) {
    params.set('rg', a.revenue_growth.map((v) => fmtPctClean(v, 2)).join(','));
  }
  if (listDiffers(a.ebit_margin, d.ebit_margin)) {
    params.set('em', a.ebit_margin.map((v) => fmtPctClean(v, 2)).join(','));
  }
  if (Math.abs(a.tax_rate - d.tax_rate) > 1e-4) params.set('tax', fmtPctClean(a.tax_rate));
  if (Math.abs(a.da_pct_rev - d.da_pct_rev) > 1e-4) params.set('da', fmtPctClean(a.da_pct_rev));
  if (Math.abs(a.capex_pct_rev - d.capex_pct_rev) > 1e-4) params.set('capex', fmtPctClean(a.capex_pct_rev));
  if (Math.abs(a.nwc_pct_rev - d.nwc_pct_rev) > 1e-4) params.set('nwc', fmtPctClean(a.nwc_pct_rev));
  if (Math.abs(a.risk_free_rate - d.risk_free_rate) > 1e-4) params.set('rf', fmtPctClean(a.risk_free_rate));
  if (Math.abs(a.equity_risk_premium - d.equity_risk_premium) > 1e-4) params.set('erp', fmtPctClean(a.equity_risk_premium));
  if (Math.abs(a.beta - d.beta) > 1e-3) params.set('beta', a.beta.toFixed(3).replace(/\.?0+$/, ''));
  if (Math.abs(a.pretax_cost_of_debt - d.pretax_cost_of_debt) > 1e-4) params.set('kd', fmtPctClean(a.pretax_cost_of_debt));
  if (Math.abs(a.terminal_growth_rate - d.terminal_growth_rate) > 1e-4) params.set('tg', fmtPctClean(a.terminal_growth_rate));
  if (Math.abs(a.exit_ebitda_multiple - d.exit_ebitda_multiple) > 0.05) params.set('exit', a.exit_ebitda_multiple.toFixed(1).replace(/\.0$/, ''));

  const la = state.lboAssumptions;
  const ld = state.defaultLboAssumptions;
  if (Math.abs(la.offer_premium_pct - ld.offer_premium_pct) > 1e-4) params.set('lbo_prem', fmtPctClean(la.offer_premium_pct));
  if (Math.abs(la.senior_debt_ebitda - ld.senior_debt_ebitda) > 0.05) params.set('lbo_sen', la.senior_debt_ebitda.toFixed(2).replace(/\.?0+$/, ''));
  if (Math.abs(la.sub_debt_ebitda - ld.sub_debt_ebitda) > 0.05) params.set('lbo_sub', la.sub_debt_ebitda.toFixed(2).replace(/\.?0+$/, ''));
  if (Math.abs(la.exit_ebitda_multiple - ld.exit_ebitda_multiple) > 0.05) params.set('lbo_exit', la.exit_ebitda_multiple.toFixed(1).replace(/\.0$/, ''));
  if (la.cash_sweep_enabled !== ld.cash_sweep_enabled) params.set('lbo_sweep', la.cash_sweep_enabled ? '1' : '0');

  return `${window.location.origin}${window.location.pathname}?${params.toString()}`;
}
