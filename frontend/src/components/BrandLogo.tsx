import React from 'react';

interface BrandLogoProps {
  className?: string;
}

export const BrandLogo: React.FC<BrandLogoProps> = ({ className = 'w-8 h-8' }) => {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="chromeLogoGrad" x1="4" y1="2" x2="32" y2="34" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0F172A" />
          <stop offset="55%" stopColor="#334155" />
          <stop offset="100%" stopColor="#0B0F17" />
        </linearGradient>
      </defs>
      {/* Crisp Chrome-Slate Hexagonal Frame */}
      <polygon
        points="18,2.5 31.5,10.2 31.5,25.8 18,33.5 4.5,25.8 4.5,10.2"
        stroke="url(#chromeLogoGrad)"
        strokeWidth="1.4"
        fill="rgba(255, 255, 255, 0.72)"
      />
      {/* Internal Precision Vector Chevron */}
      <path
        d="M11.5 23.5L18 9.5L24.5 23.5"
        stroke="#0F172A"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M13.5 19.5H22.5"
        stroke="#2563EB"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      <circle cx="18" cy="15.5" r="1.7" fill="#0B0F17" />
    </svg>
  );
};
