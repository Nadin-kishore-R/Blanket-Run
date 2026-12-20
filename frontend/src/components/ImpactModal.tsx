import { useEffect, useRef, useState } from 'react';
import { Award, Download, Loader2, X } from 'lucide-react';
import { api } from '../api';
import type { ImpactData } from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
}

export function ImpactModal({ open, onClose }: Props) {
  const [impact, setImpact] = useState<ImpactData | null>(null);
  const [loading, setLoading] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    api
      .impact()
      .then((res) => setImpact(res))
      .finally(() => setLoading(false));
  }, [open]);

  const handleDownload = () => {
    if (!impact || !canvasRef.current) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const w = 960;
    const h = 500;
    canvas.width = w;
    canvas.height = h;

    // Background gradient
    const grad = ctx.createLinearGradient(0, 0, w, h);
    grad.addColorStop(0, '#0f172a');
    grad.addColorStop(0.6, '#1e1b4b');
    grad.addColorStop(1, '#0f172a');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    // Accent border
    ctx.strokeStyle = 'rgba(251, 191, 36, 0.45)';
    ctx.lineWidth = 4;
    ctx.strokeRect(20, 20, w - 40, h - 40);

    // Title
    ctx.fillStyle = '#fbbf24';
    ctx.font = 'bold 20px system-ui, sans-serif';
    ctx.fillText('BLANKET RUN  ·  AWS WINTER HACKS', 60, 82);

    ctx.fillStyle = '#f8fafc';
    ctx.font = 'bold 44px system-ui, sans-serif';
    ctx.fillText('Winter Relief Impact Card', 60, 140);

    // Metrics
    const metrics = [
      { label: 'ITEMS DELIVERED', value: String(impact.total_delivered), color: '#fbbf24' },
      { label: 'WARMTH NIGHTS', value: String(impact.warmth_nights), color: '#34d399' },
      { label: 'SHELTERS HELPED', value: `${impact.shelters_helped}/${impact.total_shelters}`, color: '#818cf8' },
      { label: 'CITIES REACHED', value: String(impact.cities_count), color: '#38bdf8' },
    ];
    metrics.forEach((m, i) => {
      const x = 60 + i * 215;
      ctx.fillStyle = 'rgba(15, 23, 42, 0.72)';
      ctx.fillRect(x, 200, 195, 140);
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.25)';
      ctx.lineWidth = 1.5;
      ctx.strokeRect(x, 200, 195, 140);

      ctx.fillStyle = m.color;
      ctx.font = 'bold 46px system-ui, sans-serif';
      ctx.fillText(m.value, x + 22, 272);

      ctx.fillStyle = '#cbd5e1';
      ctx.font = '600 14px system-ui, sans-serif';
      ctx.fillText(m.label, x + 22, 310);
    });

    ctx.fillStyle = '#cbd5e1';
    ctx.font = '18px system-ui, sans-serif';
    ctx.fillText(`Cities: ${impact.cities.join(' · ')}`, 60, 405);

    ctx.fillStyle = '#94a3b8';
    ctx.font = '14px ui-monospace, monospace';
    ctx.fillText(
      `Zero double-claims · Atomic DynamoDB transactions · ${new Date().toISOString().slice(0, 10)}`,
      60,
      442,
    );

    const url = canvas.toDataURL('image/png');
    const a = document.createElement('a');
    a.href = url;
    a.download = `blanket-run-impact-${new Date().toISOString().slice(0, 10)}.png`;
    a.click();
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 backdrop-blur-sm p-4">
      <div
        className="w-full max-w-xl rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden"
        role="dialog"
        aria-modal="true"
        aria-label="Impact Dashboard"
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <Award className="h-5 w-5 text-amber-400" />
            <h2 className="text-base font-bold text-white">Winter Relief Impact</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
            aria-label="Close impact modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          {loading || !impact ? (
            <div className="flex items-center justify-center gap-2 py-10 text-slate-400 text-sm">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading impact metrics...
            </div>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4">
                  <p className="text-xs text-amber-200">Total Delivered</p>
                  <p className="text-3xl font-extrabold text-amber-300 mt-1">
                    {impact.total_delivered}
                  </p>
                </div>
                <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
                  <p className="text-xs text-emerald-200">Warmth Nights</p>
                  <p className="text-3xl font-extrabold text-emerald-300 mt-1">
                    {impact.warmth_nights}
                  </p>
                </div>
                <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-4">
                  <p className="text-xs text-indigo-200">Shelters Helped</p>
                  <p className="text-3xl font-extrabold text-indigo-300 mt-1">
                    {impact.shelters_helped}/{impact.total_shelters}
                  </p>
                </div>
                <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 p-4">
                  <p className="text-xs text-cyan-200">Cities Covered</p>
                  <p className="text-3xl font-extrabold text-cyan-300 mt-1">
                    {impact.cities_count}
                  </p>
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-300">
                <span className="text-slate-500">Cities:</span> {impact.cities.join(', ')}
                <div className="mt-1 text-slate-400">
                  {impact.available_items} items ready for pickup · {impact.total_remaining_needed} still needed across shelters.
                </div>
              </div>
              <canvas ref={canvasRef} className="hidden" aria-hidden="true" />
              <button
                type="button"
                onClick={handleDownload}
                className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm py-2.5 transition"
              >
                <Download className="h-4 w-4" />
                Download Impact Card (PNG)
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
