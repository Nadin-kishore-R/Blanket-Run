import { useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, Info, X, XCircle } from 'lucide-react';
import type { ToastMessage } from '../types';

interface Props {
  toasts: ToastMessage[];
  onDismiss: (id: string) => void;
  underTheHoodLabel: string;
}

export function ToastList({ toasts, onDismiss, underTheHoodLabel }: Props) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  if (toasts.length === 0) return null;

  return (
    <div
      className="fixed bottom-4 right-4 z-50 flex flex-col gap-2.5 w-[min(420px,calc(100vw-2rem))]"
      role="region"
      aria-label="Notifications"
      aria-live="polite"
    >
      {toasts.map((t) => {
        const isOpen = !!expanded[t.id];
        const styles =
          t.tone === 'success'
            ? 'border-emerald-500/40 bg-slate-900/95 text-emerald-100'
            : t.tone === 'error'
              ? 'border-red-500/50 bg-slate-900/95 text-red-100'
              : t.tone === 'warning'
                ? 'border-amber-400/50 bg-slate-900/95 text-amber-100'
                : 'border-indigo-500/40 bg-slate-900/95 text-indigo-100';

        const Icon =
          t.tone === 'success'
            ? CheckCircle2
            : t.tone === 'error'
              ? XCircle
              : t.tone === 'warning'
                ? AlertTriangle
                : Info;

        return (
          <div
            key={t.id}
            className={`rounded-xl border shadow-2xl backdrop-blur-md p-3.5 ${styles}`}
          >
            <div className="flex items-start gap-2.5">
              <Icon className="h-5 w-5 shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <p className="text-sm font-semibold">{t.title}</p>
                  {t.httpStatus && (
                    <span
                      className={`text-[10px] font-mono px-1.5 py-0.5 rounded font-bold ${
                        t.httpStatus >= 400
                          ? 'bg-red-500/20 text-red-300 border border-red-500/30'
                          : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                      }`}
                    >
                      HTTP {t.httpStatus}
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-200 mt-0.5 leading-relaxed">{t.message}</p>

                {t.underTheHood && (
                  <div className="mt-2">
                    <button
                      type="button"
                      onClick={() =>
                        setExpanded((prev) => ({ ...prev, [t.id]: !prev[t.id] }))
                      }
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-300 hover:text-amber-200 transition"
                    >
                      {underTheHoodLabel}
                      {isOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                    </button>
                    {isOpen && (
                      <div className="mt-2 rounded-lg bg-slate-950/90 border border-slate-700/80 p-2.5 text-[11px] font-mono space-y-1 text-slate-300">
                        <div>
                          <span className="text-slate-500">Error code:</span>{' '}
                          <span className="text-red-300">{t.underTheHood.code}</span>
                        </div>
                        {t.underTheHood.dbResult && (
                          <div>
                            <span className="text-slate-500">DynamoDB:</span>{' '}
                            <span className="text-amber-300">{t.underTheHood.dbResult}</span>
                          </div>
                        )}
                        {t.underTheHood.conditionExpression && (
                          <div className="break-all">
                            <span className="text-slate-500">ConditionExpression:</span>{' '}
                            <span className="text-cyan-300">{t.underTheHood.conditionExpression}</span>
                          </div>
                        )}
                        {t.underTheHood.versionBefore !== undefined && (
                          <div>
                            <span className="text-slate-500">Item version:</span>{' '}
                            <span>
                              v{t.underTheHood.versionBefore} → v
                              {t.underTheHood.versionAfter ?? t.underTheHood.versionBefore}
                            </span>
                          </div>
                        )}
                        {t.underTheHood.winnerName && (
                          <div>
                            <span className="text-slate-500">Winner:</span>{' '}
                            <span className="text-emerald-300">{t.underTheHood.winnerName}</span>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => onDismiss(t.id)}
                className="text-slate-400 hover:text-white p-0.5 rounded"
                aria-label="Dismiss notification"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}
