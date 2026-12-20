import { useMemo } from 'react';

interface Props {
  enabled: boolean;
}

export function SnowOverlay({ enabled }: Props) {
  const flakes = useMemo(
    () =>
      Array.from({ length: 24 }, (_, i) => ({
        id: i,
        left: (i * 4.3 + (i % 5) * 3) % 100,
        size: 2 + (i % 3) * 1.5,
        duration: 11 + (i % 7) * 2.5,
        delay: -(i * 1.7),
        opacity: 0.25 + (i % 4) * 0.12,
      })),
    [],
  );

  if (!enabled) return null;

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden z-0">
      {flakes.map((f) => (
        <span
          key={f.id}
          className="snowflake"
          style={{
            left: `${f.left}%`,
            width: `${f.size}px`,
            height: `${f.size}px`,
            animationDuration: `${f.duration}s`,
            animationDelay: `${f.delay}s`,
            opacity: f.opacity,
          }}
        />
      ))}
    </div>
  );
}
