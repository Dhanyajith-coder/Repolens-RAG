import React from 'react';

interface TopologyBackdropProps {
  variant?: 'overview' | 'explorer';
}

export const TopologyBackdrop: React.FC<TopologyBackdropProps> = ({
  variant = 'overview',
}) => {
  const isExplorer = variant === 'explorer';

  return (
    <div
      className="absolute inset-0 pointer-events-none overflow-hidden select-none bg-transparent"
      aria-hidden="true"
    >
      {/* Frosted Ice-Silver Radial Glow */}
      <div
        className="absolute inset-0"
        style={{
          background: isExplorer
            ? 'radial-gradient(circle at 50% 50%, rgba(255, 255, 255, 0.55) 0%, rgba(220, 229, 240, 0.25) 80%)'
            : 'radial-gradient(circle at 50% 45%, rgba(255, 255, 255, 0.65) 0%, rgba(220, 229, 240, 0.28) 76%)',
        }}
      />

      {/* Subtle Concentric Alignment Reticle */}
      <svg
        viewBox="0 0 1000 620"
        preserveAspectRatio="xMidYMid slice"
        className={`w-full h-full ${isExplorer ? 'opacity-35' : 'opacity-55'}`}
      >
        <g stroke="rgba(15, 23, 42, 0.05)" strokeWidth="1" fill="none">
          <line x1="0" y1="310" x2="1000" y2="310" />
          <line x1="500" y1="0" x2="500" y2="620" />
          <circle cx="500" cy="310" r="140" />
          <circle cx="500" cy="310" r="240" />
          <circle cx="500" cy="310" r="350" />
        </g>
        <g stroke="rgba(15, 23, 42, 0.14)" strokeWidth="1">
          <line x1="492" y1="310" x2="508" y2="310" />
          <line x1="500" y1="302" x2="500" y2="318" />
        </g>
      </svg>
    </div>
  );
};
