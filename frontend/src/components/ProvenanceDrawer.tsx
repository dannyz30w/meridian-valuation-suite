import React from 'react';
import { X, ExternalLink, FileText, Info } from 'lucide-react';
import { CellValue } from '../types';
import { fmtSharesM, fmtUsdM } from '../utils/format';

interface ProvenanceDrawerProps {
  cell: {
    statement: string;
    period: string;
    data: CellValue;
  } | null;
  onClose: () => void;
}

const SOURCE_BADGE: Record<string, string> = {
  SEC_XBRL: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  SEC_COMPOSITE: 'bg-blue-100 text-blue-800 border-blue-200',
  LTM_COMPUTED: 'bg-indigo-100 text-indigo-800 border-indigo-200',
  DERIVED: 'bg-slate-100 text-slate-700 border-slate-300',
  FALLBACK: 'bg-amber-100 text-amber-800 border-amber-200',
  MISSING: 'bg-rose-100 text-rose-800 border-rose-200',
};

export const ProvenanceDrawer: React.FC<ProvenanceDrawerProps> = ({ cell, onClose }) => {
  if (!cell) return null;
  const { statement, period, data } = cell;
  const formattedVal =
    data.unit === 'SHARES_M' ? `${fmtSharesM(data.value)} M sh.` : `${fmtUsdM(data.value)} M`;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
      <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-200 bg-navy-900 px-4 py-3 text-white">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-blue-300" />
            <span className="text-xs font-semibold uppercase tracking-wider">SEC XBRL Audit Trail</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-slate-300 hover:bg-navy-700 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
          <div>
            <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
              {statement} · {period}
            </div>
            <h3 className="mt-0.5 text-base font-bold text-navy-900">{data.concept_label}</h3>
            <div className="mt-2 flex items-center gap-2">
              <span className="num text-xl font-bold text-slate-900">{formattedVal}</span>
              <span
                className={`rounded border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                  SOURCE_BADGE[data.source_type] || 'bg-slate-100 text-slate-700'
                }`}
              >
                {data.source_type.replace('_', ' ')}
              </span>
            </div>
          </div>

          {data.formula_note && (
            <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-slate-800">
              <div className="mb-1 flex items-center gap-1.5 font-semibold text-navy-800">
                <Info className="h-3.5 w-3.5" /> Derivation / Formula Note
              </div>
              <div className="font-mono text-[11px] leading-relaxed">{data.formula_note}</div>
            </div>
          )}

          <div>
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Underlying SEC EDGAR Filing Facts ({data.filings.length})
            </div>
            {data.filings.length === 0 ? (
              <div className="rounded border border-slate-200 bg-slate-50 p-3 text-slate-500">
                No direct XBRL fact attached (derived residual, optional default, or not reported by issuer).
              </div>
            ) : (
              <div className="space-y-2.5">
                {data.filings.map((f, idx) => (
                  <div key={`${f.accn}-${f.tag}-${idx}`} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <div className="flex items-start justify-between gap-2">
                      <code className="break-all rounded bg-white px-1.5 py-0.5 font-mono text-[11px] font-semibold text-navy-800 ring-1 ring-slate-200">
                        {f.taxonomy}:{f.tag}
                      </code>
                      <span className="shrink-0 rounded bg-navy-800 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                        {f.form}
                      </span>
                    </div>
                    <dl className="mt-2 grid grid-cols-2 gap-y-1 text-[11px]">
                      <dt className="text-slate-500">Filed Date</dt>
                      <dd className="num text-right font-medium text-slate-800">{f.filed}</dd>
                      <dt className="text-slate-500">Period</dt>
                      <dd className="num text-right font-medium text-slate-800">
                        {f.start ? `${f.start} → ${f.end}` : `As of ${f.end}`}
                      </dd>
                      <dt className="text-slate-500">Raw Value</dt>
                      <dd className="num text-right font-medium text-slate-800">
                        {f.raw_value.toLocaleString('en-US')} {f.unit}
                      </dd>
                      <dt className="text-slate-500">Accession #</dt>
                      <dd className="num text-right font-mono text-[10px] text-slate-700">{f.accn}</dd>
                    </dl>
                    <a
                      href={f.sec_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-2.5 inline-flex items-center gap-1 text-[11px] font-semibold text-blue-700 hover:underline"
                    >
                      Open Filing on sec.gov <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
