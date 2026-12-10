// Still showcase images for the README (transparent background): the rider app in phone frames, the operator view in
// laptop frames, and a thumbnail for the 60-second demo film. Same captures as the film (public/backup).
import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { FONT, FontGate } from "../fonts";

const PhoneStill: React.FC<{ img: string; scroll: number; left: number; top: number }> = ({ img, scroll, left, top }) => (
  <div
    style={{
      position: "absolute",
      left,
      top,
      width: 390 + 32,
      height: 844 + 32 + 24,
      borderRadius: 64,
      background: "linear-gradient(160deg,#2a2a2e,#0d0d0f)",
      boxShadow: "0 24px 50px rgba(0,0,0,0.35)",
    }}
  >
    <div style={{ position: "absolute", left: "50%", top: 11, width: 70, height: 6, marginLeft: -35, borderRadius: 9, background: "#3a3a40" }} />
    <div style={{ position: "absolute", left: 16, top: 28, width: 390, height: 844, borderRadius: 40, overflow: "hidden", background: "#FBF3E4" }}>
      <Img src={staticFile(`backup/${img}.png`)} style={{ width: 390, display: "block", transform: `translateY(${-scroll}px)` }} />
    </div>
  </div>
);

export const ShotRider: React.FC = () => (
  <AbsoluteFill>
    {[
      { img: "r2-stop", scroll: 280 },
      { img: "r3-open", scroll: 560 },
      { img: "r5-plan", scroll: 500 },
      { img: "r7-hindi", scroll: 0 },
    ].map((p, i) => (
      <PhoneStill key={p.img} img={p.img} scroll={p.scroll} left={40 + i * 482} top={20} />
    ))}
  </AbsoluteFill>
);

const LaptopStill: React.FC<{ scroll: number; left: number; top: number; s: number }> = ({ scroll, left, top, s }) => {
  const W = 1440 * s;
  const H = 900 * s;
  return (
    <div style={{ position: "absolute", left, top }}>
      <div style={{ width: W + 36, height: H + 36, borderRadius: 22, background: "linear-gradient(160deg,#2a2a2e,#0d0d0f)", boxShadow: "0 24px 50px rgba(0,0,0,0.35)", position: "relative" }}>
        <div style={{ position: "absolute", left: 18, top: 18, width: W, height: H, overflow: "hidden", borderRadius: 6, background: "#FBF3E4" }}>
          <Img src={staticFile("backup/o-full.png")} style={{ width: W, display: "block", transform: `translateY(${-scroll * s}px)` }} />
        </div>
      </div>
      <div style={{ width: W + 36 + 70, marginLeft: -35, height: 22, borderRadius: "0 0 22px 22px", background: "linear-gradient(180deg,#3a3a40,#1b1b1f)" }} />
    </div>
  );
};

export const ShotOperator: React.FC = () => (
  <AbsoluteFill>
    <LaptopStill scroll={0} left={55} top={20} s={0.76} />
    <LaptopStill scroll={1560} left={55 + 1440 * 0.76 + 36 + 80} top={20} s={0.76} />
  </AbsoluteFill>
);

/** Play badge for the video thumbnail (transparent); composited over a frame of the film with ffmpeg. */
export const Thumb: React.FC = () => (
  <FontGate>
    <AbsoluteFill style={{ fontFamily: FONT }}>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "flex-end", paddingBottom: 150, pointerEvents: "none" }}>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 26,
            padding: "26px 48px 26px 36px",
            borderRadius: 999,
            background: "rgba(20,4,4,0.78)",
            border: "4px solid #F4B400",
            boxShadow: "0 30px 70px rgba(0,0,0,0.5)",
            marginLeft: 520,
          }}
        >
          <div style={{ width: 0, height: 0, borderTop: "34px solid transparent", borderBottom: "34px solid transparent", borderLeft: "56px solid #F4B400", marginLeft: 10 }} />
          <div style={{ fontSize: 48, fontWeight: 800, color: "#FBF3E4" }}>Watch the 60-second demo</div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  </FontGate>
);
