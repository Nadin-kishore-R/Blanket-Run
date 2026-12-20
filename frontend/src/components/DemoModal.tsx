import { useState } from 'react';
import { Flame, Loader2, Play, RotateCcw, Swords, X, Zap } from 'lucide-react';
import { api } from '../api';
import type {
  Bundle,
  RaceSimulationResponse,
  Shelter,
  StormSimulationResponse,
} from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
  bundles: Bundle[];
  shelters: Shelter[];
  onRefresh: () => Promise<void>;
  onOpenActivity: () => void;
}

export function DemoModal({
  open,
  onClose,
  bundles,
  shelters,
  onRefresh,
  onOpenActivity,
}: Props) {
  const availableBundles = bundles.filter((b) => b.status === 'AVAILABLE');
  const openShelters = shelters.filter((s) => s.remaining_needed > 0);

  const [selectedBundle, setSelectedBundle] = useState<string>('');
  const [selectedShelter, setSelectedShelter] = useState<string>('');
  const [busy, setBusy] = useState(false);
  const [raceResult, setRaceResult] = useState<RaceSimulationResponse | null>(null);
  const [stormResult, setStormResult] = useState<StormSimulationResponse | null>(null);
  const [stormShown, setStormShown] = useState(0);
  const [scriptLog, setScriptLog] = useState<string[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!open) return null;

  const targetBundleId =
    selectedBundle && availableBundles.some((b) => b.bundle_id === selectedBundle)
      ? selectedBundle
      : availableBundles[0]?.bundle_id;
  const targetShelterId =
    selectedShelter && openShelters.some((s) => s.shelter_id === selectedShelter)
      ? selectedShelter
      : openShelters[0]?.shelter_id;

  const handleDoubleClaim = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStormResult(null);
    try {
      const res = await api.simulateRace(targetBundleId, targetShelterId);
      setRaceResult(res);
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Simulation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleStorm = async () => {
    setBusy(true);
    setErrorMsg(null);
    setRaceResult(null);
    setStormShown(0);
    try {
      const res = await api.simulateStorm(targetBundleId, targetShelterId, 20);
      setStormResult(res);
      for (let i = 1; i <= res.results.length; i += 2) {
        setStormShown(Math.min(i + 1, res.results.length));
        await new Promise((r) => setTimeout(r, 55));
      }
      setStormShown(res.results.length);
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Storm failed.');
    } finally {
      setBusy(false);
    }
  };

  const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

  const handleRunFullScript = async () => {
    setBusy(true);
    setErrorMsg(null);
    setRaceResult(null);
    setStormResult(null);
    const push = (msg: string) => setScriptLog((prev) => [...prev, msg]);
    setScriptLog([]);

    try {
      push('1/7 Resetting demo state (fresh 10 bundles & 8 shelters)...');
      await api.reset();
      await onRefresh();
      await sleep(500);

      push('2/7 Firing concurrent double-claim (Aarav vs Priya) on B-102...');
      const race = await api.simulateRace('B-102', 'S-201');
      setRaceResult(race);
      push(
        `    → Winner: ${race.winner?.volunteer_name ?? 'none'} (200) | Loser: ${race.loser?.volunteer_name ?? 'none'} (409 ConditionalCheckFailedException)`,
      );
      await onRefresh();
      await sleep(800);

      push('3/7 Aarav claims B-103 for Lucknow Charbagh Rain Basera (S-202)...');
      await api.claim('B-103', 'S-202', 'vol_a');
      await onRefresh();
      await sleep(600);

      push('4/7 Simulating mid-route change: S-202 need drops to 0 + cold wave 3°C at S-203...');
      await api.patchShelter('S-202', { remaining_needed: 0 }, 'vol_b');
      await api.patchShelter('S-203', { temp_c: 3 }, 'vol_b');
      await onRefresh();
      await sleep(700);

      push('5/7 Alert detected (NEED_FULFILLED) → 1-click redirect B-103 to Patna S-206...');
      await api.redirect('B-103', 'S-206', 'vol_a');
      await onRefresh();
      await sleep(700);

      push('6/7 Partial fulfilment: Aarav claims B-101 (25) → S-203 (need 10) & delivers...');
      await api.claim('B-101', 'S-203', 'vol_a');
      const del = await api.deliver('B-101', 'vol_a');
      push(
        `    → Atomic TransactWriteItems delivered ${del.delivered_qty}; leftover ${del.leftover_qty} returned to AVAILABLE!`,
      );
      await onRefresh();
      await sleep(700);

      push('7/7 Releasing B-103 back to AVAILABLE so volunteers can pick it up...');
      await api.release('B-103', 'vol_a');
      await onRefresh();
      push('DONE — open the Activity Log to inspect every 200 / 409 / TransactionCommitted event.');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Full demo script failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleResetShortTtl = async () => {
    setBusy(true);
    setErrorMsg(null);
    try {
      await api.reset(90);
      await onRefresh();
      setRaceResult(null);
      setStormResult(null);
      setScriptLog(['Demo reset with 90-second claim TTL so auto-release is visible live!']);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Reset failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 backdrop-blur-sm p-4">
      <div
        className="w-full max-w-3xl max-h-[90vh] flex flex-col rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden"
        role="dialog"
        aria-modal="true"
        aria-label="Concurrency Demo Simulator"
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <Swords className="h-5 w-5 text-amber-400" />
            <div>
              <h2 className="text-base font-bold text-white">Concurrency Demo Simulator</h2>
              <p className="text-xs text-slate-400">
                Prove DynamoDB conditional writes and atomic transactions live
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
            aria-label="Close simulator"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="text-xs text-slate-300 space-y-1">
              <span>Target Available Bundle</span>
              <select
                value={targetBundleId ?? ''}
                onChange={(e) => setSelectedBundle(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-amber-400 focus:outline-none"
              >
                {availableBundles.length === 0 ? (
                  <option value="">No available bundles (reset first)</option>
                ) : (
                  availableBundles.map((b) => (
                    <option key={b.bundle_id} value={b.bundle_id}>
                      {b.bundle_id} — {b.city} ({b.quantity_remaining} {b.item_type.toLowerCase()})
                    </option>
                  ))
                )}
              </select>
            </label>
            <label className="text-xs text-slate-300 space-y-1">
              <span>Target Shelter</span>
              <select
                value={targetShelterId ?? ''}
                onChange={(e) => setSelectedShelter(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-amber-400 focus:outline-none"
              >
                {openShelters.length === 0 ? (
                  <option value="">No open shelters (reset first)</option>
                ) : (
                  openShelters.map((s) => (
                    <option key={s.shelter_id} value={s.shelter_id}>
                      {s.shelter_id} — {s.name} (need {s.remaining_needed})
                    </option>
                  ))
                )}
              </select>
            </label>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              disabled={busy || !targetBundleId || !targetShelterId}
              onClick={handleDoubleClaim}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-4 py-2 text-xs font-semibold text-white transition"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Zap className="h-4 w-4" />}
              Fire Double Claim (A vs B)
            </button>
            <button
              type="button"
              disabled={busy || !targetBundleId || !targetShelterId}
              onClick={handleStorm}
              className="inline-flex items-center gap-2 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-50 px-4 py-2 text-xs font-semibold text-slate-950 transition"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Flame className="h-4 w-4" />}
              Race Storm (20 contenders)
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={handleRunFullScript}
              className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 px-4 py-2 text-xs font-semibold text-white transition"
            >
              <Play className="h-4 w-4" />
              Run Full Demo Script
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={handleResetShortTtl}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-600 hover:bg-slate-800 disabled:opacity-50 px-3 py-2 text-xs font-medium text-slate-200 transition"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset (90s TTL)
            </button>
          </div>

          {errorMsg && (
            <div className="rounded-lg border border-red-500/40 bg-red-950/30 p-3 text-xs text-red-200">
              {errorMsg}
            </div>
          )}

          {raceResult && (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-200">
                  Double-Claim Result on {raceResult.bundle_id}
                </span>
                <span className="font-mono text-amber-300">
                  {raceResult.wins} winner · {raceResult.conflicts} conflict (409)
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {raceResult.results.map((r) => {
                  const won = r.http_status === 200;
                  return (
                    <div
                      key={r.volunteer_id}
                      className={`rounded-xl border p-3.5 ${
                        won
                          ? 'border-emerald-500/50 bg-emerald-950/25'
                          : 'border-red-500/50 bg-red-950/25'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-sm font-bold text-white">{r.volunteer_name}</span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-mono font-bold ${
                            won
                              ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                              : 'bg-red-500/20 text-red-300 border border-red-500/40'
                          }`}
                        >
                          {won ? 'WINNER · 200' : 'REJECTED · 409'}
                        </span>
                      </div>
                      <p className="text-xs font-mono mt-2 text-slate-300">{r.db_result}</p>
                      <p className="text-[11px] text-slate-400 mt-1">
                        {r.message || (won ? 'Conditional write committed.' : 'Blocked atomically.')}
                      </p>
                      <p className="text-[10px] font-mono text-slate-500 mt-1.5">
                        latency: {r.latency_ms.toFixed(1)}ms
                        {r.version !== undefined ? ` · version: v${r.version}` : ''}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {stormResult && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-500/30 bg-slate-950 p-3">
                <div className="text-xs font-semibold text-white">
                  Race Storm on {stormResult.bundle_id} ({stormResult.contenders} concurrent requests)
                </div>
                <div className="flex items-center gap-3 font-mono text-xs">
                  <span className="text-emerald-300 font-bold">
                    200 WINS: {stormResult.results.slice(0, stormShown).filter((r) => r.http_status === 200).length}
                  </span>
                  <span className="text-red-300 font-bold">
                    409 CONFLICTS: {stormResult.results.slice(0, stormShown).filter((r) => r.http_status === 409).length}
                  </span>
                </div>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 max-h-60 overflow-y-auto pr-1">
                {stormResult.results.slice(0, stormShown).map((r, i) => {
                  const won = r.http_status === 200;
                  return (
                    <div
                      key={`${r.volunteer_id}-${i}`}
                      className={`rounded-lg border px-2.5 py-2 text-[11px] font-mono ${
                        won
                          ? 'border-emerald-400 bg-emerald-500/20 text-emerald-100 ring-1 ring-emerald-400/50'
                          : 'border-red-900/70 bg-red-950/30 text-red-300'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="truncate">{r.volunteer_name}</span>
                        <span className="font-bold">{r.http_status}</span>
                      </div>
                      <div className="text-[10px] opacity-80 truncate">
                        {won ? 'WINNER' : 'ConditionalFail'} · {r.latency_ms.toFixed(0)}ms
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {scriptLog.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] space-y-1 text-slate-300">
              {scriptLog.map((line, i) => (
                <div key={i} className={line.startsWith('DONE') ? 'text-emerald-300 font-semibold' : ''}>
                  {line}
                </div>
              ))}
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onOpenActivity();
                }}
                className="mt-2 inline-flex items-center gap-1 text-amber-300 hover:text-amber-200 underline"
              >
                Open Activity Log →
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
