import React from 'react';
import { RippleSphereCanvas } from './RippleSphereCanvas';

export const HeroStage: React.FC = () => {
  return (
    <section
      aria-label="RepoLens Interactive Stage"
      className="relative w-full min-h-[100svh] flex flex-col items-center justify-start pt-[70svh] sm:pt-[72svh] pb-12 px-6 overflow-hidden select-none"
    >
      {/* Transparent Floating Raytraced Chrome Sphere Layered Over Global Wavy Canvas */}
      <div className="absolute inset-0 z-0 pointer-events-none">
        <RippleSphereCanvas mode="sphere-only" />
      </div>

      {/* Wide-Tracked Core Display Wordmark Centered Below the Metallic Sphere */}
      <div className="relative z-10 flex flex-col items-center text-center max-w-4xl mx-auto">
        <h1 className="font-sans font-extralight uppercase text-3xl sm:text-5xl lg:text-[54px] tracking-[0.52em] sm:tracking-[0.68em] text-[#0F172A] leading-none pl-[0.52em] sm:pl-[0.68em] drop-shadow-[0_1px_14px_rgba(255,255,255,0.72)]">
          RepoLens
        </h1>
      </div>
    </section>
  );
};
