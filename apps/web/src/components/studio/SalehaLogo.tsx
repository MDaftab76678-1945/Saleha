"use client";

import React from "react";
import { useTheme } from "./ui";

interface SalehaLogoProps {
  size?: "sm" | "md" | "lg";
  style?: React.CSSProperties;
}

export function SalehaLogo({ size = "md", style }: SalehaLogoProps) {
  const t = useTheme();

  const scale = size === "sm" ? 0.8 : size === "lg" ? 1.3 : 1;
  const height = size === "sm" ? 32 : size === "lg" ? 52 : 40;

  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 8,
        cursor: "pointer",
        userSelect: "none",
        ...style,
      }}
      title="The Saleha Studio"
    >
      <svg
        width={160 * scale}
        height={height}
        viewBox="0 0 200 50"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        style={{ flex: "none" }}
      >
        <defs>
          <linearGradient id="salehaGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor={t.accent || "#2563eb"} />
            <stop offset="100%" stopColor={t.text || "#0f172a"} />
          </linearGradient>
          <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
            <feDropShadow dx="0" dy="1" stdDeviation="1.5" floodColor={t.accent} floodOpacity="0.25" />
          </filter>
        </defs>

        {/* Decorative upper flourish curve */}
        <path
          d="M 12 16 Q 28 8, 48 12 Q 38 6, 22 10"
          stroke={t.accent || "#2563eb"}
          strokeWidth="1.5"
          fill="none"
          strokeLinecap="round"
        />

        {/* "The" in arched vintage serif script */}
        <text
          x="30"
          y="15"
          fontFamily="'Playfair Display', 'Newsreader', Georgia, serif"
          fontSize="11"
          fontWeight="600"
          letterSpacing="2"
          fill={t.textDim}
          textAnchor="middle"
        >
          THE
        </text>

        {/* "Saleha" in bold majestic flowing cursive */}
        <text
          x="12"
          y="35"
          fontFamily="'Alex Brush', 'Great Vibes', 'Brush Script MT', cursive, serif"
          fontSize="31"
          fontWeight="700"
          fill={t.text}
          filter="url(#glow)"
        >
          Saleha
        </text>

        {/* "Studio" in delicate ornate script below with flourishes */}
        <text
          x="108"
          y="42"
          fontFamily="'Playfair Display', 'Newsreader', 'Inter', serif"
          fontSize="12"
          fontWeight="500"
          letterSpacing="3"
          fill={t.accent || "#2563eb"}
        >
          STUDIO
        </text>

        {/* Ornamental lower swash */}
        <path
          d="M 104 46 Q 140 47, 182 44 Q 155 49, 115 47"
          stroke={t.accent || "#2563eb"}
          strokeWidth="1.2"
          fill="none"
          strokeLinecap="round"
          opacity="0.85"
        />
        <circle cx="184" cy="44" r="1.5" fill={t.accent} />
      </svg>
    </div>
  );
}
