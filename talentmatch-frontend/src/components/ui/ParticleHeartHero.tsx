export default function ParticleHeartHero() {
  return (
    <div
      style={{
        width: "100%",
        height: "95dvh",
        position: "relative",
        overflow: "hidden",
        background: "#000",
        flexShrink: 0,
        zIndex: 1,
      }}
    >
      <img
        src="/hero/home-hero-bg.jpg"
        alt=""
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          objectPosition: "center",
          display: "block",
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          zIndex: 2,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: "clamp(25px, 4.8vw, 84px)",
          pointerEvents: "none",
          userSelect: "none",
          padding: "0 clamp(16px, 4vw, 80px)",
        }}
      >
        <span style={{
          fontFamily: '"Noto Sans SC", sans-serif',
          fontSize: "clamp(42px, 8vw, 140px)",
          fontWeight: 900,
          color: "#164072",
          lineHeight: 1,
          letterSpacing: "-0.04em",
          textShadow: "0 2px 8px rgba(22,64,114,0.08)",
        }}>
          TalentMatch
        </span>
        <span style={{
          fontFamily: '"Noto Sans SC", sans-serif',
          fontSize: "clamp(23px, 3.9vw, 62px)",
          fontWeight: 500,
          color: "#335780",
          lineHeight: 1,
          letterSpacing: "0.06em",
          textShadow: "0 1px 6px rgba(51,87,128,0.08)",
        }}>
          智能人才评估系统
        </span>
      </div>
    </div>
  );
}
