import React from 'react';

interface HealthGaugeProps {
  score: number;
  isDemo?: boolean;
  compact?: boolean;
}

export const HealthGauge: React.FC<HealthGaugeProps> = ({
  score,
  isDemo = true,
  compact = false,
}) => {
  const clampedScore = Math.max(0, Math.min(100, score));
  const radius = compact ? 74 : 84;
  const circumference = 2 * Math.PI * radius;
  const arcLength = circumference * 0.75;
  const filledLength = arcLength * (clampedScore / 100);

  const ticks = Array.from({ length: 49 }, (_, idx) => {
    const angleDeg = -225 + (idx / 48) * 270;
    const rad = (angleDeg * Math.PI) / 180;
    const isMajor = idx % 8 === 0;
    const rOuter = compact ? 92 : 104;
    const rInner = isMajor ? (compact ? 84 : 95) : compact ? 87 : 99;
    return {
      x1: 120 + Math.cos(rad) * rInner,
      y1: 120 + Math.sin(rad) * rInner,
      x2: 120 + Math.cos(rad) * rOuter,
      y2: 120 + Math.sin(rad) * rOuter,
      isMajor,
    };
  });

  const subMetrics = [
    { label: 'Modularity', value: '91/100', state: 'Healthy' },
    { label: 'Coupling', value: '0.24', state: 'Nominal' },
    { label: 'Cycles', value: '1 flagged', state: 'Warning' },
  ];

  return (
    <div
      className={
        compact
          ? 'glass-surface rounded-[24px] p-4 flex flex-col justify-between'
          : 'glass-panel rounded-[28px] p-6 flex flex-col justify-between h-full'
      }
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-white">Repository Health</span>
        {isDemo && (
          <span className="font-mono text-[10px] tracking-wider text-[#e2e0dd] shrink-0">
            DEMO
          </span>
        )}
      </div>

      {/* Circular Radial Dial */}
      <div className={compact ? 'my-2.5 flex items-center justify-center' : 'my-4 flex items-center justify-center'}>
        <div
          className={`relative flex items-center justify-center ${
            compact ? 'w-[172px] h-[172px]' : 'w-[228px] h-[228px]'
          }`}
        >
          <div
            className="absolute inset-6 rounded-full pointer-events-none"
            style={{
              background:
                'radial-gradient(circle, rgba(255,255,255,0.2) 0%, rgba(255,255,255,0) 70%)',
            }}
          />

          <svg viewBox="0 0 240 240" className="w-full h-full overflow-visible">
            <defs>
              <linearGradient id="vision-gauge-arc" x1="0%" y1="100%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="#9e9c99" />
                <stop offset="55%" stopColor="#c7c5c2" />
                <stop offset="100%" stopColor="#e2e0dd" />
              </linearGradient>
              <linearGradient id="vision-gauge-bezel" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="rgba(255,255,255,0.35)" />
                <stop offset="50%" stopColor="rgba(255,255,255,0.1)" />
                <stop offset="100%" stopColor="rgba(226,224,221,0.28)" />
              </linearGradient>
              <filter id="vision-arc-glow" x="-20%" y="-20%" width="140%" height="140%">
                <feGaussianBlur stdDeviation="4" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>

            <circle
              cx="120"
              cy="120"
              r={compact ? 100 : 112}
              fill="rgba(45, 47, 52, 0.58)"
              stroke="url(#vision-gauge-bezel)"
              strokeWidth="1.2"
            />

            {ticks.map((t, i) => (
              <line
                key={i}
                x1={t.x1}
                y1={t.y1}
                x2={t.x2}
                y2={t.y2}
                stroke={t.isMajor ? 'rgba(255, 255, 255, 0.5)' : 'rgba(255, 255, 255, 0.16)'}
                strokeWidth={t.isMajor ? '1.4' : '1'}
                strokeLinecap="round"
              />
            ))}

            <circle
              cx="120"
              cy="120"
              r={radius}
              fill="none"
              stroke="rgba(255, 255, 255, 0.12)"
              strokeWidth={compact ? '9' : '10'}
              strokeLinecap="round"
              strokeDasharray={`${arcLength} ${circumference}`}
              transform="rotate(135 120 120)"
            />

            <circle
              cx="120"
              cy="120"
              r={radius}
              fill="none"
              stroke="url(#vision-gauge-arc)"
              strokeWidth={compact ? '9' : '10'}
              strokeLinecap="round"
              strokeDasharray={`${filledLength} ${circumference}`}
              transform="rotate(135 120 120)"
              filter="url(#vision-arc-glow)"
              className="transition-all duration-700 ease-out"
            />

            <circle
              cx="120"
              cy="120"
              r={compact ? 56 : 66}
              fill="rgba(45, 47, 52, 0.65)"
              stroke="rgba(255, 255, 255, 0.18)"
              strokeWidth="1"
            />
          </svg>

          <div className="absolute inset-0 flex flex-col items-center justify-center text-center pt-1">
            <div
              className={`font-display font-bold tracking-tight text-white tabular-nums ${
                compact ? 'text-3xl' : 'text-4xl'
              }`}
            >
              {clampedScore}
              <span className="text-sm font-medium text-white/60">/100</span>
            </div>
            <div className="mt-0.5 text-[10px] text-white/75">Health Score</div>
          </div>
        </div>
      </div>

      {/* Sub-metrics */}
      <div className="pt-2.5 border-t border-white/15 space-y-1.5">
        {subMetrics.map((m) => (
          <div key={m.label} className="flex items-center justify-between text-[11px]">
            <span className="text-white/75">{m.label}</span>
            <div className="flex items-center gap-2 font-mono tabular-nums">
              <span className="text-white">{m.value}</span>
              <span className={m.state === 'Warning' ? 'text-[#e2e0dd]' : 'text-[#6FD195]'}>
                {m.state}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
