import React, { useState } from "react";
import { Sparkles, ShieldCheck, Heart, Zap, Cpu } from "lucide-react";
import { BackendStatus } from "../types";

interface CompanionPetProps {
  status: BackendStatus | null;
  isProcessing?: boolean;
}

export function CompanionPet({ status, isProcessing }: CompanionPetProps) {
  const [showBubble, setShowBubble] = useState(false);
  const [pokes, setPokes] = useState(0);

  const getPetMood = () => {
    if (isProcessing) return { text: "Working on your request…", icon: "⚡", color: "#38bdf8" };
    if (!status?.isHealthy) return { text: "The Saleha engine is not connected.", icon: "💤", color: "#94a3b8" };
    const models = status.ollamaRunning ? "Ollama is running" : "Ollama is not running";
    if (pokes > 5) return { text: `Still here! Engine v${status.version}. ${models}.`, icon: "🚀", color: "#a855f7" };
    return { text: `Engine v${status.version} connected. ${models}.`, icon: "🦉", color: "#10b981" };
  };

  const mood = getPetMood();

  return (
    <div style={{ position: "relative", display: "inline-block" }}>
      {/* Speech Bubble */}
      {showBubble && (
        <div
          style={{
            position: "absolute",
            bottom: "100%",
            left: "50%",
            transform: "translateX(-50%) translateY(-8px)",
            background: "rgba(15, 23, 42, 0.95)",
            backdropFilter: "blur(12px)",
            border: "1px solid rgba(56, 189, 248, 0.3)",
            borderRadius: 10,
            padding: "8px 12px",
            fontSize: 11,
            color: "#f8fafc",
            whiteSpace: "nowrap",
            boxShadow: "0 10px 25px -5px rgba(0,0,0,0.5)",
            zIndex: 100,
            display: "flex",
            alignItems: "center",
            gap: 6,
          }}
        >
          <span>{mood.icon}</span>
          <span>{mood.text}</span>
          <div
            style={{
              position: "absolute",
              top: "100%",
              left: "50%",
              transform: "translateX(-50%)",
              width: 0,
              height: 0,
              borderLeft: "6px solid transparent",
              borderRight: "6px solid transparent",
              borderTop: "6px solid rgba(15, 23, 42, 0.95)",
            }}
          />
        </div>
      )}

      {/* Pet Mascot Avatar */}
      <button
        onClick={() => {
          setPokes(prev => prev + 1);
          setShowBubble(true);
          setTimeout(() => setShowBubble(false), 3500);
        }}
        onMouseEnter={() => setShowBubble(true)}
        onMouseLeave={() => setShowBubble(false)}
        style={{
          background: "transparent",
          border: "none",
          cursor: "pointer",
          padding: 2,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          transition: "transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1)",
        }}
        className="pet-mascot-btn"
        title="Saleha Companion (Autonomous Mascot)"
      >
        <svg width="28" height="28" viewBox="0 0 40 40" fill="none">
          {/* Outer glow ring */}
          <circle 
            cx="20" 
            cy="20" 
            r="18" 
            stroke={mood.color} 
            strokeWidth="1.5" 
            strokeDasharray={isProcessing ? "4 4" : "none"}
            className={isProcessing ? "pet-ring-spin" : ""}
            opacity="0.6"
          />

          {/* Body shape */}
          <path
            d="M12 28 C 12 18, 16 12, 20 12 C 24 12, 28 18, 28 28 C 28 32, 24 34, 20 34 C 16 34, 12 32, 12 28 Z"
            fill="url(#petGradient)"
          />

          {/* Ears / Antennas */}
          <polygon points="13,14 16,9 18,14" fill="#38bdf8" />
          <polygon points="27,14 24,9 22,14" fill="#38bdf8" />

          {/* Expressive Eyes */}
          <circle cx="17" cy="20" r="2.2" fill={isProcessing ? "#38bdf8" : "#ffffff"} />
          <circle cx="23" cy="20" r="2.2" fill={isProcessing ? "#38bdf8" : "#ffffff"} />

          {/* Eye pupils */}
          <circle cx="17.5" cy="19.8" r="0.9" fill="#0b0f19" />
          <circle cx="23.5" cy="19.8" r="0.9" fill="#0b0f19" />

          {/* Core crystal */}
          <polygon points="20,24 22,27 20,30 18,27" fill={mood.color} />

          <defs>
            <linearGradient id="petGradient" x1="12" y1="12" x2="28" y2="34" gradientUnits="userSpaceOnUse">
              <stop stopColor="#1e293b" />
              <stop offset="1" stopColor="#0f172a" />
            </linearGradient>
          </defs>
        </svg>
      </button>
    </div>
  );
}
