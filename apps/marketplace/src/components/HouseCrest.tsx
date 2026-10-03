export function HouseCrest({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 240 240" className={className} aria-hidden="true">
      {Array.from({ length: 12 }, (_, i) => (
        <rect
          key={i}
          x="112.5"
          y="3"
          width="15"
          height="21"
          rx="3.5"
          fill="currentColor"
          transform={`rotate(${i * 30} 120 120)`}
        />
      ))}
      <circle cx="120" cy="120" r="96" fill="none" stroke="currentColor" strokeWidth="7" />
      <circle cx="120" cy="120" r="84" fill="none" stroke="currentColor" strokeWidth="1.75" />
      <circle cx="120" cy="120" r="75" fill="currentColor" />
      <text
        x="120"
        y="108"
        textAnchor="middle"
        dominantBaseline="central"
        fill="var(--poster-bg)"
        style={{
          fontFamily: "var(--font-fraunces), Georgia, serif",
          fontWeight: 600,
          fontSize: "108px",
          letterSpacing: "-0.03em",
        }}
      >
        S
      </text>
      <text
        x="120"
        y="170"
        textAnchor="middle"
        fill="var(--poster-bg)"
        opacity="0.75"
        style={{
          fontFamily: "var(--font-geist-sans), ui-sans-serif, sans-serif",
          fontWeight: 600,
          fontSize: "13px",
          letterSpacing: "0.3em",
        }}
      >
        MMXXVI
      </text>
    </svg>
  );
}
