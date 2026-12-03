import React from 'react';

/**
 * Lightweight SVG + CSS animated AI Orb
 * States: 'idle' | 'uploading' | 'processing' | 'generating'
 * Sizes: 'sm' (28px) | 'md' (42px) | 'lg' (92px)
 */
export function AIOrb({ state = 'idle', size = 'lg' }) {
  const px = size === 'sm' ? 28 : size === 'md' ? 42 : 92;
  const isBusy = state === 'generating' || state === 'processing' || state === 'uploading';

  return (
    <div
      className={`ai-orb-wrapper ${state}`}
      style={{ width: px, height: px }}
      aria-hidden="true"
    >
      <div className="ai-orb-glow" />
      <svg
        width={px}
        height={px}
        viewBox="0 0 100 100"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <radialGradient id={`orbCore-${size}`} cx="38%" cy="34%" r="65%">
            <stop offset="0%" stopColor="#FFAA70" stopOpacity="0.95" />
            <stop offset="42%" stopColor="#FF6B2C" stopOpacity="0.82" />
            <stop offset="85%" stopColor="#1B1D24" stopOpacity="0.98" />
            <stop offset="100%" stopColor="#0C0D10" stopOpacity="1" />
          </radialGradient>
          <linearGradient id={`orbRing-${size}`} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#FF6B2C" stopOpacity="0.9" />
            <stop offset="50%" stopColor="#FFAA70" stopOpacity="0.25" />
            <stop offset="100%" stopColor="#FF6B2C" stopOpacity="0" />
          </linearGradient>
        </defs>

        {/* Outer orbital ring */}
        <circle
          cx="50"
          cy="50"
          r="45"
          stroke={`url(#orbRing-${size})`}
          strokeWidth={size === 'sm' ? '3.5' : '1.75'}
          strokeDasharray={isBusy ? '68 28' : '46 40'}
          strokeLinecap="round"
          className="ai-orb-ring-outer"
        />

        {/* Inner counter-rotating ring */}
        <circle
          cx="50"
          cy="50"
          r="35"
          stroke="#FFAA70"
          strokeOpacity={isBusy ? '0.55' : '0.28'}
          strokeWidth={size === 'sm' ? '2.5' : '1.25'}
          strokeDasharray="24 22"
          strokeLinecap="round"
          className="ai-orb-ring-inner"
        />

        {/* Dark spherical core with warm orange subsurface glow */}
        <circle
          cx="50"
          cy="50"
          r="24"
          fill={`url(#orbCore-${size})`}
          stroke="rgba(255, 170, 112, 0.35)"
          strokeWidth={size === 'sm' ? '2' : '1'}
        />

        {/* Minimal floating particles for large orb */}
        {size === 'lg' && (
          <>
            <circle
              cx="19"
              cy="28"
              r="1.8"
              fill="#FFAA70"
              className="ai-orb-particle"
              style={{ animationDelay: '0s' }}
            />
            <circle
              cx="83"
              cy="68"
              r="1.6"
              fill="#FF6B2C"
              className="ai-orb-particle"
              style={{ animationDelay: '1.1s' }}
            />
            <circle
              cx="74"
              cy="20"
              r="1.3"
              fill="#FFAA70"
              className="ai-orb-particle"
              style={{ animationDelay: '2.1s' }}
            />
          </>
        )}
      </svg>
    </div>
  );
}
