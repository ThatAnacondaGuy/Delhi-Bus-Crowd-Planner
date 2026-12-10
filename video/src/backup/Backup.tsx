// 60-second backup demo (captions only, English). Rider app in a phone frame, operator view in a laptop frame.
// Every screen is a screenshot of the running app (scripts/capture_backup.mjs -> public/backup, src/backup/captures.json).
import React from "react";
import { AbsoluteFill, Audio, Easing, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT, FontGate } from "../fonts";
import { Qr } from "../components/Qr";
import CAP from "./captures.json";

export const TOTAL = 1800; // 60 s at 30 fps

const K = {
  cream: "#FBF3E4",
  saffron: "#F4B400",
  maroon: "#8C1515",
  dim: "rgba(251,243,228,0.74)",
  faint: "rgba(251,243,228,0.5)",
};
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const ease = Easing.bezier(0.45, 0, 0.25, 1);

type R = { x: number; y: number; w: number; h: number };
type KF = [number, number][];

/** Value at frame f from keyframes [[frame, value], ...], eased between keys. */
const kf = (f: number, keys: KF) => {
  if (f <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i++) {
    if (f <= keys[i][0]) return interpolate(f, [keys[i - 1][0], keys[i][0]], [keys[i - 1][1], keys[i][1]], { ...clamp, easing: ease });
  }
  return keys[keys.length - 1][1];
};

/* ------------------------------------------------------------------ overlays drawn in page coordinates */

const Highlight: React.FC<{ r: R; f0: number; f1: number; s: number }> = ({ r, f0, f1, s }) => {
  const f = useCurrentFrame();
  if (f < f0 || f > f1) return null;
  const o = interpolate(f, [f0, f0 + 8, f1 - 8, f1], [0, 1, 1, 0], clamp);
  const pulse = 0.5 + 0.5 * Math.sin((f - f0) / 6);
  const pad = 6;
  return (
    <div
      style={{
        position: "absolute",
        left: r.x * s - pad,
        top: r.y * s - pad,
        width: r.w * s + 2 * pad,
        height: r.h * s + 2 * pad,
        border: `4px solid ${K.saffron}`,
        borderRadius: 16,
        boxShadow: `0 0 0 ${6 + 6 * pulse}px rgba(244,180,0,${0.22 - 0.1 * pulse})`,
        opacity: o,
      }}
    />
  );
};

const Tap: React.FC<{ r: R; at: number; s: number }> = ({ r, at, s }) => {
  const f = useCurrentFrame();
  if (f < at - 14 || f > at + 20) return null;
  const cx = (r.x + r.w / 2) * s;
  const cy = (r.y + r.h / 2) * s;
  const dotIn = interpolate(f, [at - 14, at - 6], [0, 1], clamp);
  const dotOut = interpolate(f, [at + 10, at + 20], [1, 0], clamp);
  const press = f >= at && f < at + 5 ? 0.82 : 1;
  const ring = interpolate(f, [at, at + 18], [0, 1], clamp);
  return (
    <>
      <div
        style={{
          position: "absolute",
          left: cx - 24,
          top: cy - 24,
          width: 48,
          height: 48,
          borderRadius: 999,
          background: "rgba(255,255,255,0.78)",
          border: `4px solid ${K.saffron}`,
          boxShadow: "0 6px 18px rgba(0,0,0,0.35)",
          opacity: dotIn * dotOut,
          transform: `scale(${(0.6 + 0.4 * dotIn) * press})`,
        }}
      />
      {f >= at && (
        <div
          style={{
            position: "absolute",
            left: cx - 70 * ring,
            top: cy - 70 * ring,
            width: 140 * ring,
            height: 140 * ring,
            borderRadius: 999,
            border: `4px solid ${K.saffron}`,
            opacity: 0.8 * (1 - ring),
          }}
        />
      )}
    </>
  );
};

type Seg = {
  img: string;
  f0: number;
  f1: number;
  scroll: KF;
  marks?: { r: R; f0: number; f1: number }[];
  taps?: { r: R; at: number }[];
  cssW: number;
};

/** The pages shown inside a device screen: each segment cross-fades in over the one before. */
const Pages: React.FC<{ segs: Seg[]; s: number }> = ({ segs, s }) => {
  const f = useCurrentFrame();
  return (
    <>
      {segs.map((g, i) => {
        if (f < g.f0 - 1 || f > g.f1 + 10) return null;
        const o = i === 0 ? 1 : interpolate(f, [g.f0, g.f0 + 8], [0, 1], clamp);
        const y = kf(f, g.scroll);
        return (
          <div key={g.img + i} style={{ position: "absolute", left: 0, top: 0, width: g.cssW * s, opacity: o, transform: `translateY(${-y * s}px)` }}>
            <Img src={staticFile(`backup/${g.img}.png`)} style={{ width: g.cssW * s, display: "block" }} />
            {(g.marks || []).map((m, j) => (
              <Highlight key={"m" + j} r={m.r} f0={m.f0} f1={m.f1} s={s} />
            ))}
            {(g.taps || []).map((t, j) => (
              <Tap key={"t" + j} r={t.r} at={t.at} s={s} />
            ))}
          </div>
        );
      })}
    </>
  );
};

/* ------------------------------------------------------------------ devices */

const PH = { s: 1, w: 390, h: 844, bezel: 16, left: 250, top: 86 };
const Phone: React.FC<{ segs: Seg[]; f0: number; f1: number }> = ({ segs, f0, f1 }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (f < f0 || f > f1) return null;
  const inn = spring({ frame: f - f0, fps, config: { damping: 200 } });
  const out = interpolate(f, [f1 - 14, f1], [1, 0], clamp);
  const W = PH.w * PH.s;
  const Hh = PH.h * PH.s;
  return (
    <div
      style={{
        position: "absolute",
        left: PH.left,
        top: PH.top,
        width: W + 2 * PH.bezel,
        height: Hh + 2 * PH.bezel + 24,
        borderRadius: 64,
        background: "linear-gradient(160deg,#2a2a2e,#0d0d0f)",
        boxShadow: "0 50px 100px rgba(0,0,0,0.55), inset 0 0 0 2px rgba(255,255,255,0.08)",
        opacity: inn * out,
        transform: `translateY(${(1 - inn) * 60}px) scale(${0.96 + 0.04 * inn})`,
      }}
    >
      <div style={{ position: "absolute", left: "50%", top: 11, width: 70, height: 6, marginLeft: -35, borderRadius: 9, background: "#3a3a40" }} />
      <div
        style={{
          position: "absolute",
          left: PH.bezel,
          top: PH.bezel + 12,
          width: W,
          height: Hh,
          borderRadius: 40,
          overflow: "hidden",
          background: K.cream,
        }}
      >
        <Pages segs={segs} s={PH.s} />
      </div>
    </div>
  );
};

const LP = { s: 0.74, w: 1440, h: 900, bezel: 18, left: 70, top: 150 };
const Laptop: React.FC<{ segs: Seg[]; f0: number; f1: number }> = ({ segs, f0, f1 }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (f < f0 || f > f1) return null;
  const inn = spring({ frame: f - f0, fps, config: { damping: 200 } });
  const out = interpolate(f, [f1 - 14, f1], [1, 0], clamp);
  const W = LP.w * LP.s;
  const Hh = LP.h * LP.s;
  return (
    <div style={{ position: "absolute", left: LP.left, top: LP.top, opacity: inn * out, transform: `translateX(${(1 - inn) * 80}px)` }}>
      <div
        style={{
          width: W + 2 * LP.bezel,
          height: Hh + 2 * LP.bezel,
          borderRadius: 22,
          background: "linear-gradient(160deg,#2a2a2e,#0d0d0f)",
          boxShadow: "0 40px 90px rgba(0,0,0,0.5), inset 0 0 0 2px rgba(255,255,255,0.08)",
          position: "relative",
        }}
      >
        <div style={{ position: "absolute", left: LP.bezel, top: LP.bezel, width: W, height: Hh, overflow: "hidden", borderRadius: 6, background: K.cream }}>
          <Pages segs={segs} s={LP.s} />
        </div>
      </div>
      <div
        style={{
          width: W + 2 * LP.bezel + 80,
          marginLeft: -40,
          height: 26,
          borderRadius: "0 0 26px 26px",
          background: "linear-gradient(180deg,#3a3a40,#1b1b1f)",
          boxShadow: "0 18px 40px rgba(0,0,0,0.45)",
        }}
      />
    </div>
  );
};

/* ------------------------------------------------------------------ captions */

const Caption: React.FC<{
  f0: number;
  f1: number;
  step: string;
  title: string;
  body: string;
  note?: string;
  left: number;
  width: number;
  big?: boolean;
}> = ({ f0, f1, step, title, body, note, left, width, big = true }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (f < f0 || f > f1) return null;
  const a = (d: number) => spring({ frame: f - f0 - d, fps, config: { damping: 200 } });
  const out = interpolate(f, [f1 - 10, f1], [1, 0], clamp);
  const line = (d: number): React.CSSProperties => ({ opacity: a(d) * out, transform: `translateX(${(1 - a(d)) * 36}px)` });
  return (
    <div style={{ position: "absolute", left, top: 0, height: 1080, width, display: "flex", flexDirection: "column", justifyContent: "center" }}>
      <div style={{ ...line(0), fontSize: 28, fontWeight: 700, letterSpacing: 3, color: K.saffron, textTransform: "uppercase", marginBottom: 18 }}>{step}</div>
      <div style={{ ...line(3), fontSize: big ? 66 : 56, fontWeight: 800, lineHeight: 1.08, color: K.cream, marginBottom: 26 }}>{title}</div>
      <div style={{ ...line(7), fontSize: big ? 38 : 34, fontWeight: 500, lineHeight: 1.38, color: K.dim }}>{body}</div>
      {note && (
        <div
          style={{
            ...line(12),
            marginTop: 30,
            fontSize: 26,
            lineHeight: 1.4,
            color: K.cream,
            padding: "14px 20px",
            borderLeft: `5px solid ${K.saffron}`,
            background: "rgba(244,180,0,0.10)",
            borderRadius: 8,
          }}
        >
          {note}
        </div>
      )}
    </div>
  );
};

/* ------------------------------------------------------------------ the film */

const c = CAP as any;
const RIDER_CAP_LEFT = 820;
const RIDER_CAP_W = 960;
const OP_CAP_LEFT = 1250;
const OP_CAP_W = 600;

const rider: Seg[] = [
  { img: "r0-lang", f0: 120, f1: 250, cssW: 390, scroll: [[0, 0]], marks: [{ r: c["r0-lang"].card, f0: 140, f1: 200 }], taps: [{ r: c["r0-lang"].tap, at: 215 }] },
  { img: "r1-home", f0: 250, f1: 340, cssW: 390, scroll: [[0, 0]], taps: [{ r: c["r1-home"].tap, at: 318 }] },
  {
    img: "r2-stop",
    f0: 340,
    f1: 560,
    cssW: 390,
    scroll: [
      [415, 0],
      [455, 470],
    ],
    marks: [
      { r: c["r2-stop"].banner, f0: 360, f1: 415 },
      { r: c["r2-stop"].chip, f0: 470, f1: 532 },
    ],
    taps: [{ r: c["r2-stop"].tap, at: 542 }],
  },
  {
    img: "r3-open",
    f0: 560,
    f1: 820,
    cssW: 390,
    scroll: [
      [565, 470],
      [595, 560],
      [705, 560],
      [745, 1744],
    ],
    marks: [
      { r: c["r3-open"].more, f0: 600, f1: 695 },
      { r: c["r3-open"].chips, f0: 752, f1: 815 },
    ],
  },
  {
    img: "r5-plan",
    f0: 820,
    f1: 1020,
    cssW: 390,
    scroll: [
      [820, 480],
      [895, 480],
      [925, 700],
    ],
    marks: [
      { r: c["r5-plan"].fastChip, f0: 835, f1: 895 },
      { r: c["r5-plan"].lessChip, f0: 930, f1: 990 },
    ],
    taps: [{ r: c["r5-plan"].tap, at: 1004 }],
  },
  { img: "r6-sheet", f0: 1020, f1: 1110, cssW: 390, scroll: [[0, 0]] },
  { img: "r7-hindi", f0: 1110, f1: 1200, cssW: 390, scroll: [[0, 0]], marks: [{ r: c["r7-hindi"].tap, f0: 1122, f1: 1192 }] },
];

const op: Seg[] = [
  {
    img: "o-full",
    f0: 1200,
    f1: 1590,
    cssW: 1440,
    scroll: [
      [1345, 0],
      [1385, 1560],
      [1465, 1560],
      [1497, 2240],
    ],
    marks: [
      { r: c["o-full"].trips, f0: 1232, f1: 1340 },
      { r: c["o-full"].pop, f0: 1392, f1: 1460 },
      { r: c["o-full"].spItems.rain, f0: 1505, f1: 1584 },
      { r: c["o-full"].spItems.festival, f0: 1522, f1: 1584 },
    ],
  },
];

const Background: React.FC = () => {
  const f = useCurrentFrame();
  const gx = 30 + 25 * Math.sin(f / 240);
  const gy = 40 + 20 * Math.cos(f / 300);
  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at ${gx}% ${gy}%, rgba(244,180,0,0.16), transparent 42%), linear-gradient(135deg,#1c0606 0%,#3d0d0d 55%,#5e1515 100%)`,
      }}
    />
  );
};

const Title: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (f > 125) return null;
  const a = (d: number) => spring({ frame: f - d, fps, config: { damping: 200 } });
  const out = interpolate(f, [108, 125], [1, 0], clamp);
  const st = (d: number): React.CSSProperties => ({ opacity: a(d) * out, transform: `translateY(${(1 - a(d)) * 30}px)` });
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", textAlign: "center" }}>
      <div style={{ ...st(0), fontSize: 30, fontWeight: 700, letterSpacing: 4, color: K.saffron, textTransform: "uppercase" }}>Team Kshama · 60-second walk-through</div>
      <div style={{ ...st(5), fontSize: 96, fontWeight: 800, color: K.cream, marginTop: 24, lineHeight: 1.05 }}>Delhi Bus Crowding Planner</div>
      <div style={{ ...st(11), fontSize: 40, fontWeight: 500, color: K.dim, marginTop: 28 }}>See how crowded your bus usually is, before you board.</div>
      <div style={{ ...st(17), display: "flex", gap: 20, marginTop: 44 }}>
        {["Rider app", "Operator view", "Hindi + English"].map((t) => (
          <div key={t} style={{ fontSize: 30, fontWeight: 600, color: K.cream, border: `3px solid ${K.saffron}`, borderRadius: 999, padding: "10px 28px" }}>
            {t}
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};

const URL = "https://thatanacondaguy-delhi-bus-crowd-planner.hf.space";
const Close: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (f < 1590) return null;
  const a = (d: number) => spring({ frame: f - 1590 - d, fps, config: { damping: 200 } });
  const st = (d: number): React.CSSProperties => ({ opacity: a(d), transform: `translateX(${(1 - a(d)) * 40}px)` });
  const points = ["Real app tickets, bus GPS and Delhi's timetable", "Says “No data” instead of guessing a crowd", "Hindi first, and keeps your last results on a weak connection"];
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 150, top: 0, height: 1080, width: 1020, display: "flex", flexDirection: "column", justifyContent: "center" }}>
        <div style={{ ...st(0), fontSize: 30, fontWeight: 700, letterSpacing: 4, color: K.saffron, textTransform: "uppercase" }}>Delhi Bus Crowding Planner</div>
        <div style={{ ...st(4), fontSize: 62, fontWeight: 800, color: K.cream, marginTop: 20, marginBottom: 40, lineHeight: 1.08, whiteSpace: "nowrap" }}>Honest crowding at every stop</div>
        {points.map((p, i) => (
          <div key={p} style={{ ...st(12 + i * 10), display: "flex", alignItems: "flex-start", gap: 20, fontSize: 38, fontWeight: 500, color: K.dim, marginBottom: 22, lineHeight: 1.3 }}>
            <div style={{ width: 16, height: 16, borderRadius: 999, background: K.saffron, marginTop: 15, flex: "none" }} />
            <div>{p}</div>
          </div>
        ))}
        <div style={{ ...st(48), fontSize: 30, fontWeight: 700, color: K.cream, marginTop: 34 }}>Team Kshama · Transport Stack Hackathon 2026 · Problem 2</div>
      </div>
      <div style={{ position: "absolute", left: 1250, top: 0, height: 1080, width: 580, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", ...st(20) }}>
        <div style={{ padding: 18, background: K.cream, borderRadius: 24, boxShadow: "0 30px 70px rgba(0,0,0,0.45)" }}>
          <Qr text={URL} size={330} fg="#3d0d0d" bg={K.cream} />
        </div>
        <div style={{ fontSize: 34, fontWeight: 700, color: K.cream, marginTop: 28 }}>Try it on your phone</div>
        <div style={{ fontSize: 20, fontWeight: 500, color: K.faint, marginTop: 10, textAlign: "center", whiteSpace: "nowrap" }}>
          thatanacondaguy-delhi-bus-crowd-planner.hf.space
        </div>
      </div>
    </AbsoluteFill>
  );
};

const Chrome: React.FC = () => {
  const f = useCurrentFrame();
  const show = interpolate(f, [120, 140, 1575, 1590], [0, 1, 1, 0], clamp);
  return (
    <>
      <div style={{ position: "absolute", left: 0, bottom: 0, height: 6, width: (f / TOTAL) * 1920, background: K.saffron }} />
      <div style={{ position: "absolute", right: 60, bottom: 26, fontSize: 22, fontWeight: 500, color: K.faint, opacity: show }}>
        Real screens from the running app · Team Kshama
      </div>
    </>
  );
};

export const Backup: React.FC = () => {
  return (
    <FontGate>
      <AbsoluteFill style={{ fontFamily: FONT }}>
        <Background />
        <Audio
          src={staticFile("music-1.mp3")}
          volume={(fr) => interpolate(fr, [0, 30, TOTAL - 60, TOTAL], [0, 0.32, 0.32, 0], clamp)}
        />
        <Title />

        <Phone segs={rider} f0={110} f1={1208} />
        <Caption f0={128} f1={250} step="1 · Language" title="Hindi or English" body="The first screen asks once. Hindi comes first; English is one tap away." left={RIDER_CAP_LEFT} width={RIDER_CAP_W} />
        <Caption f0={250} f1={340} step="2 · Home" title="Three simple doors" body="At my stop · Plan a trip · Saved" left={RIDER_CAP_LEFT} width={RIDER_CAP_W} />
        <Caption
          f0={340}
          f1={560}
          step="3 · At my stop"
          title="Next buses at your stop"
          body="Which bus comes next, which side to wait on, and how crowded the ride from here usually is."
          note="Arrival times here replay real buses recorded on 22 Oct 2026, because Delhi's live feed is locked right now."
          left={RIDER_CAP_LEFT}
          width={RIDER_CAP_W}
        />
        <Caption f0={560} f1={700} step="4 · Tap a bus" title="How sure, and what's nearby" body="Each bus shows how sure we are, the places near its route and its next stops." left={RIDER_CAP_LEFT} width={RIDER_CAP_W} />
        <Caption f0={700} f1={820} step="5 · Where to?" title="Places one bus away" body="Big hubs one bus reaches from this stop. Tap one to plan the trip." left={RIDER_CAP_LEFT} width={RIDER_CAP_W} />
        <Caption
          f0={820}
          f1={1020}
          step="6 · Plan a trip"
          title="Fastest, or less crowded"
          body="Anand Vihar to Connaught Place at 6 pm: the fastest bus is usually standing. Two minutes more, and no crowd seen."
          left={RIDER_CAP_LEFT}
          width={RIDER_CAP_W}
        />
        <Caption f0={1020} f1={1110} step="7 · Each stretch" title="Stop by stop" body="Tap the colour bar to see the crowding between every two stops." left={RIDER_CAP_LEFT} width={RIDER_CAP_W} />
        <Caption f0={1110} f1={1200} step="8 · हिन्दी" title="All of it in Hindi" body="One tap switches every screen, label and note." left={RIDER_CAP_LEFT} width={RIDER_CAP_W} />

        <Laptop segs={op} f0={1196} f1={1592} />
        <Caption
          f0={1210}
          f1={1345}
          step="Operator view"
          title="Where one extra bus helps most"
          body="Ranks the departures where one more bus takes the most people out of crowded buses."
          left={OP_CAP_LEFT}
          width={OP_CAP_W}
          big={false}
        />
        <Caption
          f0={1345}
          f1={1465}
          step="Operator view"
          title="Residents per bus"
          body="1 km squares of Delhi: where each bus that ran serves the most people. Population from WorldPop."
          left={OP_CAP_LEFT}
          width={OP_CAP_W}
          big={false}
        />
        <Caption
          f0={1465}
          f1={1588}
          step="Operator view"
          title="Surprising findings"
          body="Festival days: about half the app riders. Rain: barely any change. Every result says clear, weak or no effect."
          left={OP_CAP_LEFT}
          width={OP_CAP_W}
          big={false}
        />

        <Close />
        <Chrome />
      </AbsoluteFill>
    </FontGate>
  );
};
