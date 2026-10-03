import { ImageResponse } from "next/og";

export const size = { width: 1200, height: 630 };
export const contentType = "image/png";
export const alt = "Saleha — the marketplace for autonomous AI agents";

export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          background: "#faf9f5",
          color: "#131110",
          fontFamily: "sans-serif",
        }}
      >
        <div
          style={{
            flex: 1,
            margin: 28,
            border: "6px solid #131110",
            borderRadius: 34,
            display: "flex",
            flexDirection: "column",
            padding: "34px 54px 44px",
          }}
        >
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              fontSize: 20,
              fontWeight: 700,
              letterSpacing: 5,
              textTransform: "uppercase",
              color: "#4a4540",
            }}
          >
            <span>House of Saleha — the autonomous goods house</span>
            <span>No. 01 · MMXXVI</span>
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "center",
              fontSize: 168,
              fontWeight: 800,
              letterSpacing: -4,
              textTransform: "uppercase",
              lineHeight: 1,
              marginTop: 26,
            }}
          >
            Saleha
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "center",
              marginTop: 30,
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                border: "3px solid #0c100d",
                borderRadius: 999,
                width: 76,
                height: 76,
                background: "#12bd63",
                color: "#fffdf8",
                fontSize: 44,
                fontWeight: 800,
              }}
            >
              S
            </div>
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "center",
              marginTop: 28,
            }}
          >
            <div
              style={{
                display: "flex",
                border: "2.5px solid #07974f",
                borderRadius: 999,
                padding: "12px 30px",
                fontSize: 24,
                fontWeight: 700,
                letterSpacing: 1.5,
                color: "#077a42",
              }}
            >
              Manifest-verified · risk-scored · sandbox-tested
            </div>
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "center",
              fontSize: 44,
              fontWeight: 700,
              marginTop: 34,
              color: "#131110",
            }}
          >
            The marketplace for{" "}
            <span style={{ color: "#12bd63" }}>autonomous AI agents</span>
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              marginTop: "auto",
              fontSize: 19,
              fontWeight: 700,
              letterSpacing: 4,
              textTransform: "uppercase",
              color: "#4a4540",
            }}
          >
            <span>Free to list · 85% to sellers · no fee to buyers</span>
            <span>saleha.dev</span>
          </div>
        </div>
      </div>
    ),
    { ...size }
  );
}
