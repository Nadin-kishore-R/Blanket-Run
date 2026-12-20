import { Database, RefreshCw, Terminal, X } from 'lucide-react';
import type { ActivityEvent } from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
  events: ActivityEvent[];
  mode: 'local' | 'aws';
  onRefresh: () => void;
}

export function ActivityDrawer({ open, onClose, events, mode, onRefresh }: Props) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/60 backdrop-blur-sm">
      <div
        className="drawer-enter flex flex-col w-full max-w-xl bg-slate-950 border-l border-slate-700/80 shadow-2xl h-full"
        role="dialog"
        aria-modal="true"
        aria-label="Activity and DynamoDB Event Log"
      >
        <div className="flex items-center justify-between px-4 py-3.5 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <Terminal className="h-5 w-5 text-amber-400" />
            <h2 className="text-sm font-bold tracking-wide text-slate-50">
              Live Activity & Event Log
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full bg-indigo-500/15 border border-indigo-500/30 px-2 py-0.5 text-[10px] font-mono text-indigo-300">
              <Database className="h-3 w-3" />
              {mode === 'aws' ? 'DynamoDB' : 'LocalStore (DynamoDB semantics)'}
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={onRefresh}
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
              aria-label="Refresh activity log"
            >
              <RefreshCw className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
              aria-label="Close activity log"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-3 space-y-2 font-mono text-xs">
          {events.length === 0 ? (
            <p className="text-slate-500 text-center py-10">No events recorded yet.</p>
          ) : (
            events.map((ev) => {
              const isFail =
                ev.http_status >= 400 ||
                ev.db_result === 'ConditionalCheckFailedException' ||
                ev.db_result === 'TransactionCanceled';
              const isAuto = ev.db_result === 'AutoReleased';
              const badgeClass = isFail
                ? 'bg-red-500/20 text-red-300 border-red-500/40'
                : isAuto
                  ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                  : 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
              const timeStr = new Date(ev.timestamp).toLocaleTimeString([], {
                hour12: false,
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit',
              });

              return (
                <div
                  key={ev.sk}
                  className={`rounded-lg border p-2.5 ${
                    isFail
                      ? 'bg-red-950/20 border-red-900/60'
                      : isAuto
                        ? 'bg-amber-950/20 border-amber-900/60'
                        : 'bg-slate-900/80 border-slate-800'
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className={`px-1.5 py-0.5 rounded border text-[10px] font-bold ${badgeClass}`}>
                      {isFail ? 'FAIL' : isAuto ? 'AUTO' : 'PASS'} {ev.http_status}
                    </span>
                    <span
                      className={`text-[11px] font-semibold ${
                        isFail ? 'text-red-300' : isAuto ? 'text-amber-300' : 'text-emerald-300'
                      }`}
                    >
                      {ev.db_result}
                    </span>
                    <span className="ml-auto text-[10px] text-slate-500">
                      {timeStr} · {ev.latency_ms.toFixed(1)}ms
                    </span>
                  </div>
                  <p className="text-slate-200 mt-1.5 leading-snug">{ev.message}</p>
                  {ev.condition_expression && (
                    <p className="text-[10px] text-cyan-300/85 mt-1 break-all">
                      cond: {ev.condition_expression}
                    </p>
                  )}
                  {(ev.version_before !== null && ev.version_before !== undefined) && (
                    <p className="text-[10px] text-slate-500 mt-0.5">
                      ver: {ev.version_before}→{ev.version_after ?? ev.version_before}
                      {ev.request_id ? ` · req: ${ev.request_id}` : ''}
                    </p>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
