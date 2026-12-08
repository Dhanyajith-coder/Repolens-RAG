import React from 'react';
import { RippleSphereCanvas } from './RippleSphereCanvas';

export const AtmosphericBackground: React.FC = () => {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#DCE5F0]"
    >
      {/* Continuous 60fps Global Wavy Liquid Surface */}
      <RippleSphereCanvas mode="waves-only" subtle />

      {/* Minimal Edge Softness Preserving Wave Crest/Trough Contrast */}
      <div
        className="absolute inset-0"
        style={{
          background:
            'radial-gradient(ellipse 95% 75% at 50% 45%, rgba(255, 255, 255, 0) 45%, rgba(203, 217, 234, 0.14) 100%)',
        }}
      />
    </div>
  );
};
