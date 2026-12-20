import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Cloud,
  CloudSnow,
  Flame,
  HelpCircle,
  Loader2,
  MapPin,
  Package,
  RefreshCw,
  RotateCcw,
  Route,
  Snowflake,
  Swords,
  Terminal,
  Thermometer,
  Truck,
  Users,
} from 'lucide-react';
import { ApiError, api } from './api';
import { ActivityDrawer } from './components/ActivityDrawer';
import { AwsProofModal } from './components/AwsProofModal';
import { CountdownRing } from './components/CountdownRing';
import { DemoModal } from './components/DemoModal';
import { ImpactModal } from './components/ImpactModal';
import { PlanModal } from './components/PlanModal';
import { SnowOverlay } from './components/SnowOverlay';
import { ToastList } from './components/ToastList';
import { LANG_LABELS, TRANSLATIONS } from './i18n';
import {
  VOLUNTEERS,
  type ActiveDelivery,
  type ActivityEvent,
  type Bundle,
  type BundleStatus,
  type HealthInfo,
  type ItemType,
  type LangCode,
  type MatchSuggestion,
  type Shelter,
  type Stats,
  type ToastMessage,
  type Urgency,
} from './types';

function AnimatedNumber({ value }: { value: number }) {
  const [display, setDisplay] = useState(value);
  const prevRef = useRef(value);

  useEffect(() => {
    const start = prevRef.current;
    const diff = value - start;
    if (diff === 0) return;
    const duration = 260;
    const startTime = performance.now();
    let raf = 0;

    const tick = (now: number) => {
      const progress = Math.min(1, (now - startTime) / duration);
      setDisplay(Math.round(start + diff * progress));
      if (progress < 1) {
        raf = requestAnimationFrame(tick);
      } else {
        prevRef.current = value;
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);

  return <span>{display}</span>;
}

const URGENCY_STYLES: Record<Urgency, string> = {
  CRITICAL: 'bg-red-500/20 text-red-300 border-red-500/40',
  HIGH: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  MEDIUM: 'bg-yellow-500/20 text-yellow-200 border-yellow-500/40',
};

const STATUS_STYLES: Record<BundleStatus, string> = {
  AVAILABLE: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  CLAIMED: 'bg-indigo-500/20 text-indigo-200 border-indigo-500/40',
  DELIVERED: 'bg-slate-600/30 text-slate-300 border-slate-500/40',
};

export default function App() {
  const [volunteerId, setVolunteerId] = useState<'vol_a' | 'vol_b' | 'vol_c'>('vol_a');
  const [lang, setLang] = useState<LangCode>(() => {
    const saved = localStorage.getItem('blanket_run_lang');
    return saved === 'hi' || saved === 'ta' ? saved : 'en';
  });
  const [snowOn, setSnowOn] = useState(true);

  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [bundles, setBundles] = useState<Bundle[]>([]);
  const [shelters, setShelters] = useState<Shelter[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [active, setActive] = useState<ActiveDelivery[]>([]);
  const [matches, setMatches] = useState<MatchSuggestion[]>([]);
  const [activity, setActivity] = useState<ActivityEvent[]>([]);

  const [loading, setLoading] = useState(true);
  const [apiDown, setApiDown] = useState(false);
  const [inFlight, setInFlight] = useState<Record<string, boolean>>({});
  const [syncingWeather, setSyncingWeather] = useState(false);

  const [statusFilter, setStatusFilter] = useState<BundleStatus | 'ALL'>('ALL');
  const [typeFilter, setTypeFilter] = useState<ItemType | 'ALL'>('ALL');
  const [pickedShelters, setPickedShelters] = useState<Record<string, string>>({});
  const [openWhyId, setOpenWhyId] = useState<string | null>(null);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [demoOpen, setDemoOpen] = useState(false);
  const [planOpen, setPlanOpen] = useState(false);
  const [impactOpen, setImpactOpen] = useState(false);
  const [proofOpen, setProofOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const t = TRANSLATIONS[lang];
  const currentVolunteer = VOLUNTEERS.find((v) => v.id === volunteerId) ?? VOLUNTEERS[0];

  const pushToast = useCallback((toast: Omit<ToastMessage, 'id'>) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [{ ...toast, id }, ...prev].slice(0, 4));
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, toast.underTheHood ? 9500 : 5000);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((tItem) => tItem.id !== id));
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [h, b, s, st, act, m, ev] = await Promise.all([
        api.health(),
        api.bundles(),
        api.shelters(),
        api.stats(),
        api.activeDeliveries(volunteerId),
        api.matches(),
        api.activity(50),
      ]);
      setHealth(h);
      setBundles(b.bundles);
      setShelters(s.shelters);
      setStats(st);
      setActive(act.active);
      setMatches(m.suggestions);
      setActivity(ev.events);
      setApiDown(false);
    } catch {
      setApiDown(true);
    } finally {
      setLoading(false);
    }
  }, [volunteerId]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  // Poll every 2.5s, pause when tab is hidden
  useEffect(() => {
    const id = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void refreshAll();
      }
    }, 2500);
    return () => window.clearInterval(id);
  }, [refreshAll]);

  // Local 1-second tick for smooth countdown rings between polls
  useEffect(() => {
    const id = window.setInterval(() => {
      setBundles((prev) =>
        prev.map((b) =>
          b.status === 'CLAIMED' && b.seconds_left !== null && b.seconds_left > 0
            ? { ...b, seconds_left: b.seconds_left - 1 }
            : b,
        ),
      );
      setActive((prev) =>
        prev.map((a) =>
          a.seconds_left !== null && a.seconds_left > 0
            ? { ...a, seconds_left: a.seconds_left - 1 }
            : a,
        ),
      );
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const changeLang = (next: LangCode) => {
    setLang(next);
    localStorage.setItem('blanket_run_lang', next);
  };

  const matchByBundle = useMemo(() => {
    const map: Record<string, MatchSuggestion['recommended_shelter']> = {};
    for (const m of matches) {
      map[m.bundle_id] = m.recommended_shelter;
    }
    return map;
  }, [matches]);

  const openShelters = useMemo(
    () => shelters.filter((s) => s.remaining_needed > 0),
    [shelters],
  );

  const shelterById = useMemo(() => {
    const map: Record<string, Shelter> = {};
    for (const s of shelters) map[s.shelter_id] = s;
    return map;
  }, [shelters]);

  const filteredBundles = useMemo(
    () =>
      bundles.filter((b) => {
        if (statusFilter !== 'ALL' && b.status !== statusFilter) return false;
        if (typeFilter !== 'ALL' && b.item_type !== typeFilter) return false;
        return true;
      }),
    [bundles, statusFilter, typeFilter],
  );

  const handleApiError = useCallback(
    async (err: unknown, fallbackTitle: string) => {
      if (err instanceof ApiError) {
        const isConflict = err.status === 409;
        pushToast({
          tone: isConflict ? 'error' : 'warning',
          title: isConflict ? fallbackTitle : err.code,
          message: err.message,
          httpStatus: err.status,
          underTheHood: isConflict
            ? {
                code: err.code,
                conditionExpression: err.details?.condition_expression,
                versionBefore: err.details?.version_before,
                versionAfter: err.details?.version_after,
                winnerName: err.details?.claimed_by_name,
                dbResult: err.details?.db_result,
              }
            : undefined,
        });
        if (isConflict) {
          await refreshAll();
        }
      } else {
        pushToast({
          tone: 'error',
          title: fallbackTitle,
          message: err instanceof Error ? err.message : 'Unexpected error.',
        });
      }
    },
    [pushToast, refreshAll],
  );

  const withFlight = async (key: string, fn: () => Promise<void>) => {
    setInFlight((prev) => ({ ...prev, [key]: true }));
    try {
      await fn();
    } finally {
      setInFlight((prev) => ({ ...prev, [key]: false }));
    }
  };

  const handleClaim = async (bundleId: string, shelterId: string) => {
    await withFlight(`bundle:${bundleId}`, async () => {
      try {
        await api.claim(bundleId, shelterId, volunteerId);
        const sName = shelterById[shelterId]?.name ?? shelterId;
        pushToast({
          tone: 'success',
          title: `Claimed ${bundleId}`,
          message: `${currentVolunteer.name} locked ${bundleId} for ${sName}.`,
          httpStatus: 200,
        });
        await refreshAll();
      } catch (err) {
        await handleApiError(err, 'Claim conflict');
      }
    });
  };

  const handleRelease = async (bundleId: string) => {
    await withFlight(`bundle:${bundleId}`, async () => {
      try {
        await api.release(bundleId, volunteerId);
        pushToast({
          tone: 'info',
          title: `Released ${bundleId}`,
          message: `${bundleId} is back to AVAILABLE for other volunteers.`,
          httpStatus: 200,
        });
        await refreshAll();
      } catch (err) {
        await handleApiError(err, 'Release blocked');
      }
    });
  };

  const handleDeliver = async (bundleId: string) => {
    await withFlight(`bundle:${bundleId}`, async () => {
      try {
        const res = await api.deliver(bundleId, volunteerId);
        const leftoverNote =
          res.leftover_qty > 0
            ? ` Leftover ${res.leftover_qty} returned to AVAILABLE.`
            : ' Bundle fully delivered!';
        pushToast({
          tone: 'success',
          title: `Delivered ${res.delivered_qty} items`,
          message: `${res.shelter.name} remaining need: ${res.shelter.remaining_needed}.${leftoverNote}`,
          httpStatus: 200,
        });
        await refreshAll();
      } catch (err) {
        await handleApiError(err, 'Delivery canceled');
      }
    });
  };

  const handleRedirect = async (bundleId: string, newShelterId: string) => {
    await withFlight(`bundle:${bundleId}`, async () => {
      try {
        const res = await api.redirect(bundleId, newShelterId, volunteerId);
        pushToast({
          tone: 'success',
          title: `Redirected ${bundleId}`,
          message: `Route updated to ${res.shelter.name}.`,
          httpStatus: 200,
        });
        await refreshAll();
      } catch (err) {
        await handleApiError(err, 'Redirect failed');
      }
    });
  };

  const handlePatchShelter = async (
    shelter: Shelter,
    patch: { remaining_needed?: number; urgency?: Urgency; temp_c?: number },
    label: string,
  ) => {
    await withFlight(`shelter:${shelter.shelter_id}`, async () => {
      try {
        const res = await api.patchShelter(shelter.shelter_id, patch, volunteerId);
        pushToast({
          tone: 'warning',
          title: `${shelter.shelter_id} updated`,
          message: `${label} → urgency ${res.shelter.urgency}, temp ${res.shelter.temp_c}°C, remaining ${res.shelter.remaining_needed}.`,
          httpStatus: 200,
        });
        await refreshAll();
      } catch (err) {
        await handleApiError(err, 'Update failed');
      }
    });
  };

  const handleReset = async () => {
    await withFlight('reset', async () => {
      try {
        await api.reset();
        pushToast({
          tone: 'info',
          title: 'Demo Reset',
          message: 'Restored 10 collection bundles and 8 shelters.',
          httpStatus: 200,
        });
        await refreshAll();
      } catch (err) {
        await handleApiError(err, 'Reset failed');
      }
    });
  };

  const handleSyncTemperatures = async () => {
    setSyncingWeather(true);
    let updated = 0;
    try {
      await Promise.all(
        shelters.map(async (s) => {
          const url = `https://api.open-meteo.com/v1/forecast?latitude=${s.lat}&longitude=${s.lon}&current=temperature_2m`;
          const res = await fetch(url);
          if (!res.ok) throw new Error('Weather API unavailable');
          const json = (await res.json()) as { current?: { temperature_2m?: number } };
          const temp = json.current?.temperature_2m;
          if (typeof temp === 'number') {
            await api.patchShelter(s.shelter_id, { temp_c: temp }, volunteerId);
            updated += 1;
          }
        }),
      );
      pushToast({
        tone: 'success',
        title: 'Live temperatures synced',
        message: `Updated ${updated} shelters from Open-Meteo (no API key).`,
      });
      await refreshAll();
    } catch {
      pushToast({
        tone: 'info',
        title: 'Using simulated winter temperatures',
        message: 'Live Open-Meteo lookup was unavailable; keeping seeded shelter temperatures.',
      });
    } finally {
      setSyncingWeather(false);
    }
  };

  const nextUrgency = (u: Urgency): Urgency => (u === 'MEDIUM' ? 'HIGH' : 'CRITICAL');
  const ttlTotal = health?.claim_ttl_seconds ?? 600;

  return (
    <div className="min-h-screen text-slate-50 relative">
      <SnowOverlay enabled={snowOn} />

      <div className="relative z-10 max-w-[1440px] mx-auto px-4 sm:px-6 pb-12">
        {/* HEADER */}
        <header className="sticky top-0 z-30 -mx-4 sm:-mx-6 px-4 sm:px-6 py-3 mb-5 bg-slate-900/90 backdrop-blur-md border-b border-slate-800/90">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-amber-400 to-orange-500 text-slate-950 shadow-lg shadow-amber-500/20">
                <Snowflake className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="text-lg font-extrabold tracking-tight text-white">
                    {t.appName}
                  </h1>
                  <button
                    type="button"
                    onClick={() => setProofOpen(true)}
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-mono font-bold border transition ${
                      health?.mode === 'aws'
                        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40 hover:bg-emerald-500/25'
                        : 'bg-amber-500/15 text-amber-300 border-amber-500/40 hover:bg-amber-500/25'
                    }`}
                    title="Inspect AWS Proof"
                  >
                    <Cloud className="h-3 w-3" />
                    {health?.mode === 'aws' ? t.modeAws : t.modeLocal}
                  </button>
                </div>
                <p className="text-[11px] text-slate-400">{t.tagline}</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {/* Volunteer Identity Switcher */}
              <div
                className="inline-flex items-center rounded-lg border border-slate-700 bg-slate-950/90 p-0.5"
                role="group"
                aria-label={t.volunteer}
              >
                {VOLUNTEERS.map((v) => (
                  <button
                    key={v.id}
                    type="button"
                    onClick={() => setVolunteerId(v.id)}
                    className={`px-2.5 py-1 rounded-md text-xs font-semibold transition ${
                      volunteerId === v.id
                        ? 'bg-indigo-600 text-white shadow'
                        : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    {v.name}
                  </button>
                ))}
              </div>

              {/* Language Switcher */}
              <div
                className="inline-flex items-center rounded-lg border border-slate-700 bg-slate-950/90 p-0.5"
                role="group"
                aria-label="Language"
              >
                {(['en', 'hi', 'ta'] as LangCode[]).map((code) => (
                  <button
                    key={code}
                    type="button"
                    onClick={() => changeLang(code)}
                    className={`px-2 py-1 rounded-md text-[11px] font-semibold transition ${
                      lang === code
                        ? 'bg-amber-500 text-slate-950'
                        : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    {LANG_LABELS[code]}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={() => setPlanOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 hover:bg-slate-700 px-3 py-1.5 text-xs font-semibold text-slate-100 transition"
              >
                <Route className="h-3.5 w-3.5 text-amber-400" />
                {t.planMyRun}
              </button>

              <button
                type="button"
                onClick={() => setDemoOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 px-3 py-1.5 text-xs font-bold text-slate-950 shadow transition"
              >
                <Swords className="h-3.5 w-3.5" />
                {t.demoSimulator}
              </button>

              <button
                type="button"
                onClick={() => setImpactOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 hover:bg-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition"
              >
                <Award className="h-3.5 w-3.5 text-emerald-400" />
                <span className="hidden sm:inline">{t.impactCard}</span>
              </button>

              <button
                type="button"
                onClick={handleSyncTemperatures}
                disabled={syncingWeather}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 hover:bg-slate-700 disabled:opacity-50 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition"
                title={t.syncWeather}
                aria-label={t.syncWeather}
              >
                {syncingWeather ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-cyan-300" />
                ) : (
                  <CloudSnow className="h-3.5 w-3.5 text-cyan-300" />
                )}
                <span className="hidden xl:inline">{t.syncWeather}</span>
              </button>

              <button
                type="button"
                onClick={() => setSnowOn((s) => !s)}
                className={`inline-flex items-center justify-center rounded-lg border px-2 py-1.5 text-xs transition ${
                  snowOn
                    ? 'border-cyan-500/40 bg-cyan-500/15 text-cyan-200'
                    : 'border-slate-700 bg-slate-800/70 text-slate-400'
                }`}
                title="Toggle snowfall effect"
                aria-label="Toggle snowfall effect"
              >
                <Snowflake className="h-3.5 w-3.5" />
              </button>

              <button
                type="button"
                onClick={handleReset}
                disabled={!!inFlight.reset}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800/80 hover:bg-slate-700 disabled:opacity-50 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition"
                title={t.reset}
                aria-label={t.reset}
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span className="hidden md:inline">{t.reset}</span>
              </button>

              <button
                type="button"
                onClick={() => setDrawerOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white transition"
              >
                <Terminal className="h-3.5 w-3.5" />
                {t.activityLog}
                <span className="rounded bg-indigo-900/80 px-1.5 text-[10px] font-mono">
                  {activity.length}
                </span>
              </button>
            </div>
          </div>
        </header>

        {/* API DOWN BANNER */}
        {apiDown && (
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-500/50 bg-red-950/40 px-4 py-3 text-sm text-red-200">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-5 w-5 text-red-400" />
              <span>{t.apiDown}</span>
            </div>
            <button
              type="button"
              onClick={() => void refreshAll()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 hover:bg-red-500 px-3 py-1.5 text-xs font-semibold text-white"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              {t.retry}
            </button>
          </div>
        )}

        {/* KPI STRIP */}
        <section
          aria-label="Key metrics"
          className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-5"
        >
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-400">{t.availableBundles}</p>
              <p className="text-2xl sm:text-3xl font-extrabold text-emerald-300 mt-1">
                <AnimatedNumber value={stats?.available_bundles ?? 0} />
              </p>
            </div>
            <Package className="h-8 w-8 text-emerald-400/50" />
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-400">{t.activeDeliveries}</p>
              <p className="text-2xl sm:text-3xl font-extrabold text-indigo-300 mt-1">
                <AnimatedNumber value={stats?.active_deliveries ?? 0} />
              </p>
            </div>
            <Truck className="h-8 w-8 text-indigo-400/50" />
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-400">{t.urgentShelters}</p>
              <p className="text-2xl sm:text-3xl font-extrabold text-red-300 mt-1">
                <AnimatedNumber value={stats?.urgent_shelters ?? 0} />
              </p>
            </div>
            <Flame className="h-8 w-8 text-red-400/50" />
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-400">{t.peopleCovered}</p>
              <p className="text-2xl sm:text-3xl font-extrabold text-amber-300 mt-1">
                <AnimatedNumber value={stats?.people_covered ?? 0} />
              </p>
            </div>
            <Users className="h-8 w-8 text-amber-400/50" />
          </div>
        </section>

        {/* MY ACTIVE DELIVERIES */}
        <section
          aria-label={t.myActiveDeliveries}
          className="mb-6 rounded-2xl border border-indigo-500/30 bg-slate-900/85 p-4"
        >
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-white flex items-center gap-2">
              <Truck className="h-4 w-4 text-indigo-400" />
              {t.myActiveDeliveries} —{' '}
              <span className="text-amber-300">{currentVolunteer.name}</span>
            </h2>
            <span className="text-xs font-mono text-slate-400">{active.length} active</span>
          </div>

          {active.length === 0 ? (
            <p className="text-xs text-slate-400 py-2">{t.noActiveDeliveries}</p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {active.map((item) => {
                const busy = !!inFlight[`bundle:${item.bundle.bundle_id}`];
                return (
                  <div
                    key={item.bundle.bundle_id}
                    className={`rounded-xl border p-3.5 space-y-2.5 ${
                      item.alert
                        ? 'border-amber-400/60 bg-amber-950/20'
                        : 'border-slate-700 bg-slate-950/60'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-indigo-300">
                            {item.bundle.bundle_id}
                          </span>
                          <span className="text-sm font-semibold text-white">
                            {item.bundle.quantity_remaining} {item.bundle.item_type.toLowerCase()}
                          </span>
                        </div>
                        <p className="text-xs text-slate-300 mt-0.5">
                          → {item.shelter?.name ?? item.bundle.target_shelter_id}
                        </p>
                      </div>
                      {item.seconds_left !== null && (
                        <CountdownRing secondsLeft={item.seconds_left} totalSeconds={ttlTotal} />
                      )}
                    </div>

                    {item.alert && (
                      <div className="rounded-lg border border-amber-400/40 bg-amber-500/10 p-2.5 text-xs text-amber-100 space-y-2">
                        <div className="flex items-start gap-2">
                          <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                          <span>{item.alert.message}</span>
                        </div>
                        {item.suggested_shelter && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              void handleRedirect(
                                item.bundle.bundle_id,
                                item.suggested_shelter!.shelter_id,
                              )
                            }
                            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-50 px-3 py-1.5 text-xs font-bold text-slate-950 transition"
                          >
                            <Route className="h-3.5 w-3.5" />
                            {t.redirect}: {item.suggested_shelter.name} (need{' '}
                            {item.suggested_shelter.remaining_needed})
                          </button>
                        )}
                      </div>
                    )}

                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleDeliver(item.bundle.bundle_id)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 px-3 py-1.5 text-xs font-semibold text-white transition"
                      >
                        {busy ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <CheckCircle2 className="h-3.5 w-3.5" />
                        )}
                        {t.deliver}
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleRelease(item.bundle.bundle_id)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-600 hover:bg-slate-800 disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-slate-200 transition"
                      >
                        {t.releaseClaim}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* MAIN TWO COLUMNS */}
        <main className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* COLUMN 1: COLLECTION POINTS */}
          <section className="lg:col-span-7 space-y-3" aria-label={t.collectionPoints}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                <Package className="h-5 w-5 text-amber-400" />
                {t.collectionPoints}
              </h2>
              <div className="flex flex-wrap gap-1.5">
                {(['ALL', 'AVAILABLE', 'CLAIMED', 'DELIVERED'] as const).map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setStatusFilter(st)}
                    className={`rounded-full px-2.5 py-1 text-[11px] font-semibold border transition ${
                      statusFilter === st
                        ? 'bg-amber-500 text-slate-950 border-amber-400'
                        : 'bg-slate-900 text-slate-400 border-slate-700 hover:text-white'
                    }`}
                  >
                    {st === 'ALL'
                      ? t.all
                      : st === 'AVAILABLE'
                        ? t.available
                        : st === 'CLAIMED'
                          ? t.claimed
                          : t.delivered}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {(['ALL', 'BLANKET', 'JACKET', 'THERMAL_KIT'] as const).map((it) => (
                <button
                  key={it}
                  type="button"
                  onClick={() => setTypeFilter(it)}
                  className={`rounded-lg px-2.5 py-1 text-[11px] font-medium border transition ${
                    typeFilter === it
                      ? 'bg-indigo-600 text-white border-indigo-400'
                      : 'bg-slate-950/60 text-slate-400 border-slate-800 hover:text-white'
                  }`}
                >
                  {it === 'ALL'
                    ? t.all
                    : it === 'BLANKET'
                      ? t.blanket
                      : it === 'JACKET'
                        ? t.jacket
                        : t.thermalKit}
                </button>
              ))}
            </div>

            {loading ? (
              <div className="space-y-3">
                {[1, 2, 3].map((k) => (
                  <div
                    key={k}
                    className="h-28 rounded-xl border border-slate-800 bg-slate-900/60 animate-pulse"
                  />
                ))}
              </div>
            ) : filteredBundles.length === 0 ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
                {t.noBundlesMatch}
              </div>
            ) : (
              <div className="space-y-3">
                {filteredBundles.map((b) => {
                  const busy = !!inFlight[`bundle:${b.bundle_id}`];
                  const isMine = b.status === 'CLAIMED' && b.claimed_by === volunteerId;
                  const rec = matchByBundle[b.bundle_id];
                  const defaultShelterId =
                    rec?.shelter_id ?? openShelters[0]?.shelter_id ?? shelters[0]?.shelter_id ?? '';
                  const pickedId = pickedShelters[b.bundle_id] ?? defaultShelterId;

                  return (
                    <article
                      key={b.bundle_id}
                      className="rounded-xl border border-slate-800 hover:border-slate-700 bg-slate-900/85 p-4 transition"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-xs font-bold text-amber-300">
                              {b.bundle_id}
                            </span>
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${STATUS_STYLES[b.status]}`}
                            >
                              {b.status}
                            </span>
                            <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-semibold text-slate-200">
                              {b.item_type.replace('_', ' ')}
                            </span>
                            <span className="font-mono text-[10px] text-slate-500">
                              v{b.version}
                            </span>
                          </div>
                          <h3 className="text-sm font-bold text-white mt-1.5">
                            {b.collection_point_name}
                          </h3>
                          <p className="text-xs text-slate-400 flex items-center gap-1 mt-0.5">
                            <MapPin className="h-3 w-3" />
                            {b.area}, {b.city}
                          </p>
                        </div>

                        <div className="text-right shrink-0">
                          <div className="text-lg font-extrabold text-white">
                            {b.quantity_remaining}
                            <span className="text-xs font-medium text-slate-400">
                              /{b.quantity_total}
                            </span>
                          </div>
                          {b.status === 'CLAIMED' && b.seconds_left !== null && (
                            <div className="mt-1">
                              <CountdownRing secondsLeft={b.seconds_left} totalSeconds={ttlTotal} />
                            </div>
                          )}
                        </div>
                      </div>

                      {b.status === 'CLAIMED' && (
                        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-indigo-200 bg-indigo-950/30 border border-indigo-500/25 rounded-lg px-3 py-1.5">
                          <span>
                            Claimed by <strong>{b.claimed_by_name}</strong> →{' '}
                            {b.target_shelter_id
                              ? shelterById[b.target_shelter_id]?.name ?? b.target_shelter_id
                              : 'Shelter'}
                          </span>
                          <div className="flex gap-1.5">
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => void handleDeliver(b.bundle_id)}
                              className="rounded-md bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 px-2.5 py-1 text-[11px] font-semibold text-white transition"
                            >
                              {t.deliver}
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => void handleRelease(b.bundle_id)}
                              className={`rounded-md px-2.5 py-1 text-[11px] font-medium border transition ${
                                isMine
                                  ? 'border-slate-500 text-slate-100 hover:bg-slate-800'
                                  : 'border-slate-700 text-slate-400 hover:border-red-500/50 hover:text-red-300'
                              }`}
                              title={isMine ? 'Release your claim' : 'Test non-owner 409 conflict'}
                            >
                              {t.releaseClaim}
                            </button>
                          </div>
                        </div>
                      )}

                      {b.status === 'AVAILABLE' && openShelters.length > 0 && (
                        <div className="mt-3 flex flex-col sm:flex-row sm:items-center gap-2">
                          <div className="flex-1 min-w-0">
                            <select
                              aria-label={`Select shelter for ${b.bundle_id}`}
                              value={pickedId}
                              onChange={(e) =>
                                setPickedShelters((prev) => ({
                                  ...prev,
                                  [b.bundle_id]: e.target.value,
                                }))
                              }
                              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
                            >
                              {openShelters.map((s) => (
                                <option key={s.shelter_id} value={s.shelter_id}>
                                  {s.shelter_id === rec?.shelter_id ? `★ ${t.recommended}: ` : ''}
                                  {s.name} (need {s.remaining_needed} · {s.urgency})
                                </option>
                              ))}
                            </select>
                            {rec && (
                              <p className="text-[10px] text-amber-300/90 mt-1 truncate">
                                ★ {rec.explanation}
                              </p>
                            )}
                          </div>
                          <button
                            type="button"
                            disabled={busy || !pickedId}
                            onClick={() => void handleClaim(b.bundle_id, pickedId)}
                            className="shrink-0 inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-4 py-2 text-xs font-bold text-white transition"
                          >
                            {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                            {t.claim}
                          </button>
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </section>

          {/* COLUMN 2: NEARBY SHELTERS */}
          <section className="lg:col-span-5 space-y-3" aria-label={t.nearbyShelters}>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                <Flame className="h-5 w-5 text-red-400" />
                {t.nearbyShelters}
              </h2>
              <span className="text-[11px] text-slate-400">Ranked by Cold-Wave Score</span>
            </div>

            {loading ? (
              <div className="space-y-3">
                {[1, 2, 3].map((k) => (
                  <div
                    key={k}
                    className="h-32 rounded-xl border border-slate-800 bg-slate-900/60 animate-pulse"
                  />
                ))}
              </div>
            ) : (
              <div className="space-y-3">
                {shelters.map((s) => {
                  const pct =
                    s.needed_total > 0
                      ? Math.min(100, Math.round((s.fulfilled / s.needed_total) * 100))
                      : 100;
                  const busy = !!inFlight[`shelter:${s.shelter_id}`];
                  const whyOpen = openWhyId === s.shelter_id;

                  return (
                    <article
                      key={s.shelter_id}
                      className="rounded-xl border border-slate-800 bg-slate-900/85 p-4 space-y-2.5"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-[11px] font-bold text-slate-400">
                              {s.shelter_id}
                            </span>
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${URGENCY_STYLES[s.urgency]}`}
                            >
                              {s.urgency}
                            </span>
                            <span className="inline-flex items-center gap-0.5 rounded-full bg-cyan-500/15 border border-cyan-500/30 px-2 py-0.5 text-[10px] font-mono text-cyan-200">
                              <Thermometer className="h-3 w-3" />
                              {s.temp_c}°C
                            </span>
                          </div>
                          <h3 className="text-sm font-bold text-white mt-1">{s.name}</h3>
                          <p className="text-[11px] text-slate-400">
                            {s.city} · {s.type.replace('_', ' ')}
                          </p>
                        </div>

                        <div className="text-right shrink-0">
                          <div className="rounded-lg bg-slate-950 border border-slate-700 px-2 py-1 text-center">
                            <div className="text-sm font-extrabold font-mono text-amber-300">
                              {s.priority_score.toFixed(0)}
                            </div>
                            <button
                              type="button"
                              onClick={() => setOpenWhyId(whyOpen ? null : s.shelter_id)}
                              className="inline-flex items-center gap-0.5 text-[10px] text-slate-400 hover:text-amber-300"
                            >
                              <HelpCircle className="h-2.5 w-2.5" />
                              {t.whyThisShelter}
                            </button>
                          </div>
                        </div>
                      </div>

                      {whyOpen && (
                        <div className="rounded-lg border border-amber-500/30 bg-slate-950 p-2.5 text-[11px] font-mono space-y-1 text-slate-300">
                          <div className="text-amber-300 font-semibold">
                            Cold-Wave Score: {s.priority_score.toFixed(1)} / 100
                          </div>
                          <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-[10px]">
                            <span>Cold (40%): {s.score_breakdown.cold_pts} pts</span>
                            <span>Unmet (30%): {s.score_breakdown.unmet_pts} pts</span>
                            <span>Wait (20%): {s.score_breakdown.wait_pts} pts</span>
                            <span>Scale (10%): {s.score_breakdown.scale_pts} pts</span>
                          </div>
                        </div>
                      )}

                      <div>
                        <div className="flex items-center justify-between text-xs mb-1">
                          <span className="text-slate-300">
                            <strong>{s.fulfilled}</strong>/{s.needed_total} {t.fulfilled}
                          </span>
                          <span
                            className={`font-mono font-bold ${
                              s.remaining_needed === 0 ? 'text-emerald-300' : 'text-amber-300'
                            }`}
                          >
                            {t.remaining} {s.remaining_needed}
                          </span>
                        </div>
                        <div className="h-2 w-full rounded-full bg-slate-800 overflow-hidden">
                          <div
                            className={`h-full rounded-full transition-all duration-300 ${
                              s.remaining_needed === 0
                                ? 'bg-emerald-400'
                                : s.urgency === 'CRITICAL'
                                  ? 'bg-red-500'
                                  : s.urgency === 'HIGH'
                                    ? 'bg-orange-400'
                                    : 'bg-amber-400'
                            }`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>

                      <div className="pt-1 flex flex-wrap items-center gap-1.5">
                        <span className="text-[10px] text-slate-500 mr-1">
                          {t.simulateNeedChange}:
                        </span>
                        <button
                          type="button"
                          disabled={busy || s.remaining_needed === 0}
                          onClick={() =>
                            void handlePatchShelter(s, { remaining_needed: 0 }, 'Need set to 0')
                          }
                          className="rounded-md border border-slate-700 hover:border-emerald-500/50 hover:text-emerald-300 disabled:opacity-40 px-2 py-0.5 text-[10px] font-medium text-slate-300 transition"
                        >
                          {t.setNeedZero}
                        </button>
                        <button
                          type="button"
                          disabled={busy || s.urgency === 'CRITICAL'}
                          onClick={() =>
                            void handlePatchShelter(
                              s,
                              { urgency: nextUrgency(s.urgency) },
                              'Urgency escalated',
                            )
                          }
                          className="rounded-md border border-slate-700 hover:border-orange-500/50 hover:text-orange-300 disabled:opacity-40 px-2 py-0.5 text-[10px] font-medium text-slate-300 transition"
                        >
                          {t.raiseUrgency}
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            void handlePatchShelter(s, { temp_c: 3 }, 'Cold wave 3°C')
                          }
                          className="rounded-md border border-slate-700 hover:border-cyan-500/50 hover:text-cyan-300 disabled:opacity-40 px-2 py-0.5 text-[10px] font-medium text-slate-300 transition"
                        >
                          {t.dropTemp3C}
                        </button>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        </main>
      </div>

      {/* MODALS & DRAWERS */}
      <ActivityDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        events={activity}
        mode={health?.mode ?? 'local'}
        onRefresh={() => void refreshAll()}
      />
      <DemoModal
        open={demoOpen}
        onClose={() => setDemoOpen(false)}
        bundles={bundles}
        shelters={shelters}
        onRefresh={refreshAll}
        onOpenActivity={() => setDrawerOpen(true)}
      />
      <PlanModal
        open={planOpen}
        onClose={() => setPlanOpen(false)}
        volunteerId={volunteerId}
        onClaimStep={handleClaim}
      />
      <ImpactModal open={impactOpen} onClose={() => setImpactOpen(false)} />
      <AwsProofModal open={proofOpen} onClose={() => setProofOpen(false)} health={health} />
      <ToastList
        toasts={toasts}
        onDismiss={dismissToast}
        underTheHoodLabel={t.underTheHood}
      />
    </div>
  );
}
