import React, { useId } from 'react';

export function AazhiLogo({ size = 20, className = '' }) {
  const uid = useId().replace(/:/g, '');
  const gradPrimary = `aazhi-grad-${uid}`;
  const gradAccent = `aazhi-accent-${uid}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradPrimary} x1="4" y1="4" x2="28" y2="28" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#FF9E64" />
          <stop offset="55%" stopColor="#FF6B2C" />
          <stop offset="100%" stopColor="#E54D14" />
        </linearGradient>
        <linearGradient id={gradAccent} x1="8" y1="16" x2="25" y2="24" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#FFD2B3" />
          <stop offset="100%" stopColor="#FF6B2C" />
        </linearGradient>
      </defs>

      {/* Precision A-frame document prism */}
      <path
        d="M7.5 24.5L15.1 6.4C15.46 5.54 16.54 5.54 16.9 6.4L24.5 24.5"
        stroke={`url(#${gradPrimary})`}
        strokeWidth="2.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Aazhi wave arc (flowing knowledge horizon) */}
      <path
        d="M5.5 20.8C8.8 17.6 12.1 17.6 15.3 20.1C18.5 22.6 22.1 22.3 26.5 18.6"
        stroke={`url(#${gradAccent})`}
        strokeWidth="2.4"
        strokeLinecap="round"
      />

      {/* Luminous AI core node */}
      <path
        d="M16 11.3L17.15 13.7L19.55 14.85L17.15 16L16 18.4L14.85 16L12.45 14.85L14.85 13.7L16 11.3Z"
        fill={`url(#${gradPrimary})`}
      />
    </svg>
  );
}

export default AazhiLogo;
