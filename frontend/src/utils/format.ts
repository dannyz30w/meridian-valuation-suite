export function fmtUsdM(val: number | null | undefined, showDollar = true): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  const abs = Math.abs(val);
  const formatted = abs.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const sign = val < 0 ? '(' : '';
  const close = val < 0 ? ')' : '';
  return `${sign}${showDollar ? '$' : ''}${formatted}${close}`;
}

export function fmtCompactB(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  if (Math.abs(val) >= 1_000_000) {
    return `$${(val / 1_000_000).toFixed(2)}T`;
  }
  if (Math.abs(val) >= 1_000) {
    return `$${(val / 1_000).toFixed(1)}B`;
  }
  return `$${val.toFixed(1)}M`;
}

export function fmtPrice(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'NM';
  const abs = Math.abs(val).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return val < 0 ? `($${abs})` : `$${abs}`;
}

export function fmtPct(val: number | null | undefined, decimals = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return `${(val * 100).toFixed(decimals)}%`;
}

export function fmtMult(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val) || val <= 0) return 'NM';
  return `${val.toFixed(1)}x`;
}

export function fmtSharesM(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return val.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}
