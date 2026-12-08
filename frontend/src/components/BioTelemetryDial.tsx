import React from 'react';

interface BioTelemetryDialProps {
  score: number;
  telemetryBars: { label: string; pct: number }[];
}

export const BioTelemetryDial: React.FC<BioTelemetryDialProps> = ({
  score,
  telemetryBars,
}) => {
  return (
    <div className="space-y-5">
      {/* Concentric Silver Ripple Radar & Telemetry Score */}
      <div className="relative flex items-center justify-between gap-4 py-1">
        <div className="relative w-28 h-28 shrink-0 flex items-center justify-center">
          <svg
            viewBox="0 0 120 120"
            className="w-full h-full"
            role="img"
            aria-label={`Codebase telemetry dial showing index ${score} out of 100`}
          >
            <defs>
              <radialGradient id="dialChromeOrb" cx="38%" cy="32%" r="65%">
                <stop offset="0%" stopColor="#FFFFFF" />
                <stop offset="48%" stopColor="#94A3B8" />
                <stop offset="100%" stopColor="#0F172A" />
              </radialGradient>
            </defs>
            {/* Outer measurement ring & ripple rings */}
            <circle
              cx="60"
              cy="60"
              r="54"
              fill="none"
              stroke="rgba(15, 23, 42, 0.14)"
              strokeWidth="1"
              strokeDasharray="2 4"
            />
            <circle
              cx="60"
              cy="60"
              r="42"
              fill="none"
              stroke="rgba(37, 99, 235, 0.35)"
              strokeWidth="1.1"
              className="bio-ring-pulse"
            />
            <circle
              cx="60"
              cy="60"
              r="31"
              fill="rgba(255, 255, 255, 0.72)"
              stroke="rgba(15, 23, 42, 0.25)"
              strokeWidth="1.2"
            />
            {/* Signal wave curve */}
            <path
              d="M 22 60 Q 41 42, 60 60 T 98 60"
              fill="none"
              stroke="#0F172A"
              strokeWidth="1.2"
              strokeOpacity="0.6"
            />
            <path
              d="M 22 60 Q 41 78, 60 60 T 98 60"
              fill="none"
              stroke="#2563EB"
              strokeWidth="1"
              strokeOpacity="0.45"
            />
            {/* Axis ticks */}
            <line x1="60" y1="2" x2="60" y2="11" stroke="#0F172A" strokeOpacity="0.5" strokeWidth="1" />
            <line x1="60" y1="109" x2="60" y2="118" stroke="#0F172A" strokeOpacity="0.5" strokeWidth="1" />
            <line x1="2" y1="60" x2="11" y2="60" stroke="#0F172A" strokeOpacity="0.35" strokeWidth="1" />
            <line x1="109" y1="60" x2="118" y2="60" stroke="#0F172A" strokeOpacity="0.35" strokeWidth="1" />
          </svg>

          {/* Center Score Readout */}
          <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
            <span className="font-sans font-light text-xl tracking-[0.06em] text-[#0F172A] tabular-nums leading-none">
              {score}
            </span>
          </div>
        </div>

        <div className="min-w-0 flex-1 space-y-1.5 text-right">
          <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-[#64748B]">
            Health Index
          </div>
          <div className="font-sans font-light text-2xl tracking-[0.06em] text-[#0F172A] tabular-nums leading-none">
            {score}
            <span className="text-xs text-[#64748B] ml-0.5">/100</span>
          </div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-slate-900/5 border border-slate-900/10 text-[10px] font-mono uppercase tracking-[0.14em] text-[#0F172A]">
            <span className="w-1.5 h-1.5 rounded-full bg-[#2563EB]" />
            <span>Active Sync</span>
          </div>
        </div>
      </div>

      {/* Crisp Slate & Steel Telemetry Bars */}
      <div className="pt-3 border-t border-slate-900/10 space-y-2.5">
        <div
          className="grid grid-cols-6 gap-2.5 h-16 items-end"
          role="img"
          aria-label={`Architecture module telemetry bars showing score ${score} out of 100`}
        >
          {telemetryBars.map((bar) => (
            <div key={bar.label} className="h-full flex flex-col justify-end items-center gap-1.5">
              <div className="w-full flex-1 flex items-end justify-center">
                <div
                  className="w-1.5 rounded-full bg-gradient-to-t from-[#0F172A] to-[#475569] bio-pulse-line transition-all duration-700 ease-out"
                  style={{ height: `${bar.pct}%` }}
                />
              </div>
              <span className="text-[9px] font-mono uppercase tracking-[0.12em] text-[#475569]">
                {bar.label}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
