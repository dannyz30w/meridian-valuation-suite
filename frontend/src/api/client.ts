import {
  DCFAssumptions,
  LBOAssumptions,
  MonteCarloAssumptions,
  ScenarioCaseId,
  ValuationPackage,
} from '../types';

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) msg = data.detail;
    } catch {
      // ignore json parse failure
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export async function analyzeTicker(
  ticker: string,
  opts?: { forceRefresh?: boolean; includeOperatingLeases?: boolean; midYearConvention?: boolean }
): Promise<ValuationPackage> {
  const params = new URLSearchParams();
  if (opts?.forceRefresh) params.set('force_refresh', 'true');
  if (opts?.includeOperatingLeases !== undefined) {
    params.set('include_operating_leases', String(opts.includeOperatingLeases));
  }
  if (opts?.midYearConvention !== undefined) {
    params.set('mid_year_convention', String(opts.midYearConvention));
  }
  const res = await fetch(`/api/analyze/${encodeURIComponent(ticker)}?${params.toString()}`);
  return handleResponse<ValuationPackage>(res);
}

export async function recalculateDcf(
  ticker: string,
  assumptions: DCFAssumptions,
  peers?: string[],
  lboAssumptions?: LBOAssumptions,
  mcAssumptions?: MonteCarloAssumptions,
  activeScenario: ScenarioCaseId = 'base',
  baseAssumptions?: DCFAssumptions
): Promise<ValuationPackage> {
  const res = await fetch('/api/recalculate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ticker,
      assumptions,
      peers,
      lbo_assumptions: lboAssumptions,
      mc_assumptions: mcAssumptions,
      active_scenario: activeScenario,
      base_assumptions: baseAssumptions,
    }),
  });
  return handleResponse<ValuationPackage>(res);
}

export async function recalculateLbo(
  ticker: string,
  dcfAssumptions: DCFAssumptions,
  lboAssumptions: LBOAssumptions,
  peers?: string[],
  mcAssumptions?: MonteCarloAssumptions,
  activeScenario: ScenarioCaseId = 'base',
  baseAssumptions?: DCFAssumptions
): Promise<ValuationPackage> {
  const res = await fetch('/api/lbo/recalculate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ticker,
      dcf_assumptions: dcfAssumptions,
      lbo_assumptions: lboAssumptions,
      mc_assumptions: mcAssumptions,
      peers,
      active_scenario: activeScenario,
      base_assumptions: baseAssumptions,
    }),
  });
  return handleResponse<ValuationPackage>(res);
}

export async function runMonteCarloSim(
  ticker: string,
  dcfAssumptions: DCFAssumptions,
  mcAssumptions: MonteCarloAssumptions,
  lboAssumptions?: LBOAssumptions,
  peers?: string[],
  activeScenario: ScenarioCaseId = 'base',
  baseAssumptions?: DCFAssumptions
): Promise<ValuationPackage> {
  const res = await fetch('/api/montecarlo/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ticker,
      dcf_assumptions: dcfAssumptions,
      mc_assumptions: mcAssumptions,
      lbo_assumptions: lboAssumptions,
      peers,
      active_scenario: activeScenario,
      base_assumptions: baseAssumptions,
    }),
  });
  return handleResponse<ValuationPackage>(res);
}

export async function updatePeers(
  ticker: string,
  peers: string[],
  assumptions?: DCFAssumptions,
  lboAssumptions?: LBOAssumptions,
  mcAssumptions?: MonteCarloAssumptions,
  activeScenario: ScenarioCaseId = 'base',
  baseAssumptions?: DCFAssumptions
): Promise<ValuationPackage> {
  const res = await fetch('/api/peers/update', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ticker,
      peers,
      assumptions,
      lbo_assumptions: lboAssumptions,
      mc_assumptions: mcAssumptions,
      active_scenario: activeScenario,
      base_assumptions: baseAssumptions,
    }),
  });
  return handleResponse<ValuationPackage>(res);
}

export async function downloadWorkbookXlsx(
  ticker: string,
  assumptions: DCFAssumptions,
  peers: string[],
  lboAssumptions?: LBOAssumptions,
  mcAssumptions?: MonteCarloAssumptions,
  activeScenario: ScenarioCaseId = 'base',
  baseAssumptions?: DCFAssumptions
): Promise<string> {
  const res = await fetch('/api/export/xlsx', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ticker,
      assumptions,
      lbo_assumptions: lboAssumptions,
      mc_assumptions: mcAssumptions,
      peers,
      active_scenario: activeScenario,
      base_assumptions: baseAssumptions,
    }),
  });
  if (!res.ok) {
    let msg = `Excel export failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) msg = data.detail;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  const blob = await res.blob();
  const disposition = res.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^"]+)"?/i);
  const filename = match ? match[1] : `${ticker}_Meridian_Valuation.xlsx`;

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  return filename;
}
