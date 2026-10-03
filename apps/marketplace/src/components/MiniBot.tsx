import { useId } from "react";

type MiniBotProps = {
  size?: number;
  pose?: "wave" | "idle";
  signal?: boolean;
  className?: string;
};

/** Friendly floating robot — waves, blinks and hovers. For heroes, 404s and empty states. */
export function MiniBot({ size = 96, pose = "wave", signal = false, className = "" }: MiniBotProps) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const body = `minibot-body-${uid}`;
  const screen = `minibot-screen-${uid}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 120 120"
      className={className}
      role="img"
      aria-label="Saleha robot"
    >
      <defs>
        <linearGradient id={body} x1="0" y1="0" x2="120" y2="120" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#32d97f" />
          <stop offset="1" stopColor="#38bdf8" />
        </linearGradient>
        <linearGradient id={screen} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#101a15" />
          <stop offset="1" stopColor="#0b120f" />
        </linearGradient>
      </defs>

      <ellipse className="robo-shadow" cx="60" cy="108" rx="22" ry="5" fill="#0b120f" />

      <g className="robo-float">
        {/* antenna */}
        <line x1="60" y1="22" x2="60" y2="12" stroke="#0b1512" strokeWidth="3" strokeLinecap="round" />
        <circle className="robo-light" cx="60" cy="9" r="4" fill="#7dffb0" />
        {signal && (
          <g stroke="#7dd3fc" strokeWidth="2" strokeLinecap="round" fill="none" opacity="0.85">
            <path d="M48 16 A16 16 0 0 1 46 8" />
            <path d="M72 16 A16 16 0 0 0 74 8" />
          </g>
        )}
        {/* arms */}
        <rect x="26" y="58" width="9" height="24" rx="4.5" fill="#0b1512" opacity="0.9" transform="rotate(14 30 60)" />
        {pose === "wave" ? (
          <g className="robo-arm-wave">
            <rect x="85" y="52" width="9" height="26" rx="4.5" fill="#0b1512" opacity="0.9" />
            <circle cx="89.5" cy="50" r="5" fill="#7dffb0" />
          </g>
        ) : (
          <rect x="85" y="58" width="9" height="24" rx="4.5" fill="#0b1512" opacity="0.9" transform="rotate(-14 89 60)" />
        )}
        {/* legs */}
        <rect x="48" y="94" width="9" height="10" rx="4" fill="#0b1512" opacity="0.9" />
        <rect x="63" y="94" width="9" height="10" rx="4" fill="#0b1512" opacity="0.9" />
        {/* body */}
        <rect x="36" y="26" width="48" height="70" rx="15" fill={`url(#${body})`} />
        <path d="M36 41 A15 15 0 0 1 51 26 L62 26 L36 52 Z" fill="#ffffff" opacity="0.22" />
        {/* face screen */}
        <rect x="43" y="36" width="34" height="28" rx="9" fill={`url(#${screen})`} />
        <rect className="robo-eye" x="49" y="44" width="6" height="8.5" rx="3" fill="#7dffb0" />
        <rect className="robo-eye" x="65" y="44" width="6" height="8.5" rx="3" fill="#7dffb0" />
        <path
          d="M52 58 Q60 63 68 58"
          stroke="#7dffb0"
          strokeWidth="2.2"
          strokeLinecap="round"
          fill="none"
        />
        {/* chest light */}
        <circle className="robo-light" cx="60" cy="80" r="4.5" fill="#eafff3" />
        <circle cx="60" cy="80" r="7.5" fill="none" stroke="#eafff3" strokeWidth="1.6" opacity="0.5" />
      </g>

      {/* sparkles */}
      <g stroke="#7dd3fc" strokeWidth="2.2" strokeLinecap="round">
        <path className="anim-float" d="M22 30 v8 M18 34 h8" />
        <path className="anim-float-slow" d="M98 78 v7 M94.5 81.5 h7" />
      </g>
    </svg>
  );
}
