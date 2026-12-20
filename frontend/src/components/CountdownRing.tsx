interface Props {
  secondsLeft: number;
  totalSeconds: number;
}

export function CountdownRing({ secondsLeft, totalSeconds }: Props) {
  const safeTotal = Math.max(1, totalSeconds);
  const ratio = Math.max(0, Math.min(1, secondsLeft / safeTotal));
  const radius = 12;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - ratio);
  const urgent = secondsLeft <= 30;
  const mins = Math.floor(secondsLeft / 60);
  const secs = secondsLeft % 60;
  const label = mins > 0 ? `${mins}:${secs.toString().padStart(2, '0')}` : `${secs}s`;

  return (
    <div
      className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-mono font-medium ${
        urgent
          ? 'bg-red-500/15 text-red-300 border border-red-500/30'
          : 'bg-indigo-500/15 text-indigo-200 border border-indigo-500/30'
      }`}
      title={`Claim auto-releases in ${label}`}
      aria-label={`Claim expires in ${label}`}
    >
      <svg className="h-5 w-5 -rotate-90" viewBox="0 0 32 32" aria-hidden="true">
        <circle
          cx="16"
          cy="16"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeOpacity="0.2"
          strokeWidth="3"
        />
        <circle
          cx="16"
          cy="16"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          className="transition-all duration-500"
        />
      </svg>
      <span>{label}</span>
    </div>
  );
}
