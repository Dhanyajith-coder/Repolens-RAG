import React from 'react';

interface EtchedCornersProps {
  size?: 'sm' | 'md';
  tone?: 'crimson' | 'monochrome';
}

export const EtchedCorners: React.FC<EtchedCornersProps> = ({
  size = 'md',
  tone = 'monochrome',
}) => {
  const dim = size === 'sm' ? 'w-2 h-2' : 'w-2.5 h-2.5';
  const color =
    tone === 'crimson'
      ? 'border-slate-900/25'
      : 'border-slate-400/35';

  return (
    <span aria-hidden="true" className="pointer-events-none">
      <span className={`absolute top-2.5 left-2.5 ${dim} border-t border-l rounded-tl-sm ${color}`} />
      <span className={`absolute top-2.5 right-2.5 ${dim} border-t border-r rounded-tr-sm ${color}`} />
      <span className={`absolute bottom-2.5 left-2.5 ${dim} border-b border-l rounded-bl-sm ${color}`} />
      <span className={`absolute bottom-2.5 right-2.5 ${dim} border-b border-r rounded-br-sm ${color}`} />
    </span>
  );
};
