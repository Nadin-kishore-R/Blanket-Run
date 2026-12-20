import { Cloud, Database, Server, ShieldCheck, X } from 'lucide-react';
import { API_BASE_URL, getLastRequestId } from '../api';
import type { HealthInfo } from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
  health: HealthInfo | null;
}

export function AwsProofModal({ open, onClose, health }: Props) {
  if (!open) return null;

  const lastReqId = getLastRequestId();

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 backdrop-blur-sm p-4">
      <div
        className="w-full max-w-lg rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden"
        role="dialog"
        aria-modal="true"
        aria-label="AWS Proof Panel"
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <Cloud className="h-5 w-5 text-amber-400" />
            <h2 className="text-base font-bold text-white">AWS Architecture Proof</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
            aria-label="Close AWS Proof panel"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-5 space-y-3 text-xs font-mono">
          <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950 p-3">
            <span className="text-slate-400 inline-flex items-center gap-1.5">
              <Server className="h-3.5 w-3.5" /> Backend Mode
            </span>
            <span
              className={`font-bold px-2 py-0.5 rounded ${
                health?.mode === 'aws'
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : 'bg-amber-500/20 text-amber-300'
              }`}
            >
              {health?.mode === 'aws' ? 'AWS (Lambda + DynamoDB)' : 'LOCAL STORE (dev parity)'}
            </span>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1.5">
            <div className="flex justify-between">
              <span className="text-slate-500">AWS Region</span>
              <span className="text-slate-100">{health?.region ?? 'ap-south-1'}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500 shrink-0">API URL</span>
              <span className="text-cyan-300 truncate">{API_BASE_URL}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Claim TTL</span>
              <span className="text-slate-100">{health?.claim_ttl_seconds ?? 600}s</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Last Request ID</span>
              <span className="text-amber-300">{lastReqId ?? '—'}</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1">
            <div className="text-slate-400 inline-flex items-center gap-1.5 mb-1">
              <Database className="h-3.5 w-3.5 text-indigo-400" /> DynamoDB Tables
            </div>
            <div className="text-slate-200">• {health?.tables.donations ?? 'blanket-run-donations'}</div>
            <div className="text-slate-200">• {health?.tables.shelters ?? 'blanket-run-shelters'}</div>
            <div className="text-slate-200">• {health?.tables.activity_log ?? 'blanket-run-activity-log'}</div>
          </div>

          <div className="rounded-lg border border-emerald-500/20 bg-emerald-950/20 p-3 text-[11px] font-sans text-emerald-200 flex items-start gap-2">
            <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5 text-emerald-400" />
            <span>
              Same framework-free Python router runs inside AWS Lambda (Python 3.12, pure boto3) and local dev. Every claim uses a conditional write; every delivery uses an atomic <code>TransactWriteItems</code> transaction.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
