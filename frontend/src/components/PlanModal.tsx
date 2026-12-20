import { useEffect, useState } from 'react';
import { Loader2, Route, X } from 'lucide-react';
import { api } from '../api';
import type { PlanStep } from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
  volunteerId: string;
  onClaimStep: (bundleId: string, shelterId: string) => Promise<void>;
}

export function PlanModal({ open, onClose, volunteerId, onClaimStep }: Props) {
  const [steps, setSteps] = useState<PlanStep[]>([]);
  const [loading, setLoading] = useState(false);
  const [claimingId, setClaimingId] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    let active = true;
    setLoading(true);
    api
      .plan(volunteerId, 3)
      .then((res) => {
        if (active) setSteps(res.plan);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open, volunteerId]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 backdrop-blur-sm p-4">
      <div
        className="w-full max-w-2xl rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden"
        role="dialog"
        aria-modal="true"
        aria-label="Plan my Blanket Run"
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <Route className="h-5 w-5 text-amber-400" />
            <div>
              <h2 className="text-base font-bold text-white">Plan my Blanket Run</h2>
              <p className="text-xs text-slate-400">
                Top 3 matches ranked by priority × fit × proximity (uses race-safe Claim)
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
            aria-label="Close plan modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-5 space-y-3 max-h-[75vh] overflow-y-auto">
          {loading ? (
            <div className="flex items-center justify-center gap-2 py-12 text-slate-400 text-sm">
              <Loader2 className="h-4 w-4 animate-spin" />
              Computing best Blanket Run route...
            </div>
          ) : steps.length === 0 ? (
            <p className="text-sm text-slate-400 text-center py-8">
              No available bundles and open shelters left to plan right now.
            </p>
          ) : (
            steps.map((step) => (
              <div
                key={step.bundle_id}
                className="rounded-xl border border-slate-700/80 bg-slate-950/60 p-4 flex flex-col sm:flex-row sm:items-center gap-3"
              >
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-amber-500/20 border border-amber-400/40 text-amber-300 font-bold text-sm">
                  {step.order}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-white">
                      {step.bundle_id} → {step.shelter_name}
                    </span>
                    <span className="rounded bg-indigo-500/20 border border-indigo-500/30 px-1.5 py-0.5 text-[10px] font-mono text-indigo-300">
                      score {step.match_score.toFixed(1)}
                    </span>
                  </div>
                  <p className="text-xs text-slate-300 mt-1">
                    {step.collection_point_name} ({step.quantity_remaining}{' '}
                    {step.item_type.toLowerCase()})
                  </p>
                  <p className="text-[11px] text-slate-400 mt-1">{step.explanation}</p>
                </div>
                <button
                  type="button"
                  disabled={claimingId !== null}
                  onClick={async () => {
                    setClaimingId(step.bundle_id);
                    try {
                      await onClaimStep(step.bundle_id, step.shelter_id);
                      setSteps((prev) => prev.filter((s) => s.bundle_id !== step.bundle_id));
                    } finally {
                      setClaimingId(null);
                    }
                  }}
                  className="shrink-0 inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-3.5 py-2 text-xs font-semibold text-white transition"
                >
                  {claimingId === step.bundle_id && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Claim
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
