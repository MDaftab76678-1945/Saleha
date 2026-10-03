import { useId } from "react";

/** Animated robot badge — the Saleha mark. Eyes blink, the antenna light pulses. */
export function RoboLogo({ size = 32, className = "" }: { size?: number; className?: string }) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const badge = `robo-badge-${uid}`;
  const shine = `robo-shine-${uid}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      className={className}
      role="img"
      aria-label="Saleha"
    >
      <defs>
        <linearGradient id={badge} x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#32d97f" />
          <stop offset="1" stopColor="#38bdf8" />
        </linearGradient>
        <linearGradient id={shine} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.55" />
          <stop offset="0.5" stopColor="#ffffff" stopOpacity="0.08" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="8.5" fill={`url(#${badge})`} />
      {/* antenna */}
      <line x1="16" y1="8.5" x2="16" y2="4.6" stroke="#0b1512" strokeWidth="1.7" strokeLinecap="round" />
      <circle className="robo-light" cx="16" cy="3.6" r="1.9" fill="#eafff3" />
      {/* ears */}
      <rect x="4.4" y="14" width="2.6" height="6.5" rx="1.3" fill="#0b1512" />
      <rect x="25" y="14" width="2.6" height="6.5" rx="1.3" fill="#0b1512" />
      {/* head */}
      <rect x="7" y="8.5" width="18" height="14.5" rx="4.6" fill="#0b1512" opacity="0.94" />
      {/* eyes */}
      <rect className="robo-eye" x="10.6" y="13.4" width="3.4" height="4.6" rx="1.7" fill="#7dffb0" />
      <rect className="robo-eye" x="18" y="13.4" width="3.4" height="4.6" rx="1.7" fill="#7dffb0" />
      {/* smile */}
      <path
        d="M12.6 19.6 Q16 21.6 19.4 19.6"
        stroke="#7dffb0"
        strokeWidth="1.5"
        strokeLinecap="round"
        fill="none"
      />
      {/* glossy shine */}
      <path d="M1 9.5 A8.5 8.5 0 0 1 9.5 1 L14 1 L4 11 Z" fill={`url(#${shine})`} />
    </svg>
  );
}
