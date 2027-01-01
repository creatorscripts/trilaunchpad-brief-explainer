// Brief Explainer, "kallaway" style (spec: claude/brief-explainer-kallaway-spec-2026-12-16.md).
// Same props + voice + scene cuts as BriefExplainer. Differences:
//  - fixed 3-zone layout: headline (top 22%) · one visual (middle) · presenter strip (bottom)
//  - terra only on the one thing to look at; two backgrounds (light grid/halftone, dark dots/vignette)
//  - many small elements that fire on spoken word beats (props.beatTimes, absolute seconds)
import { BRAND } from "./brand";
import React from "react";
import {
  AbsoluteFill,
  Audio,
  Easing,
  Img,
  Loop,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { BriefProps, timeline } from "./BriefExplainer";

export type KProps = BriefProps & {
  beatTimes?: number[]; // seconds (absolute) of spoken key words
  presenter?: string; // listening loop file in public/ (optional)
};

const C = {
  cream: BRAND.PAPER,
  paper: "#FFFFFF",
  ink: BRAND.INK,
  muted: BRAND.MUTED,
  line: BRAND.SAND,
  coral: BRAND.CORAL, // fills, lines, and text on dark
  terra: BRAND.CORAL_DEEP, // accent text on light
  swim: BRAND.TEAL_DEEP,
  bike: BRAND.PURPLE,
  run: BRAND.CORAL_DEEP,
};
const SERIF = "Fraunces, Georgia, serif";
const SANS = "Inter, Helvetica, Arial, sans-serif";
const FPS = 30;
const XF = 10;
const R = 20; // corner radius everywhere
const TOP = 300; // headline zone starts below the brand tag
const MID_TOP = 590; // visual zone
const MID_H = 800;
const BOT = 1420; // presenter strip

type Sc = { id: string; from: number; len: number };
type SP = KProps & { sc: Sc };

const discColor = (d: string) => (d === "SWIM" ? C.swim : d === "BIKE" ? C.bike : C.run);
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

// Frames (relative to the scene) at which n elements should appear: spoken beats inside the
// scene first, padded with even spacing so a scene never stalls longer than ~0.7 s.
const useBeats = (p: SP, n: number, start = 6): number[] => {
  const { from, len } = p.sc;
  const usable = len - XF - start;
  const spoken = (p.beatTimes || [])
    .map((t) => Math.round(t * FPS) - from)
    .filter((f) => f >= start && f < len - XF - 4);
  const out: number[] = [];
  const gap = Math.max(8, Math.min(17, Math.floor(usable / Math.max(1, n))));
  let last = start - gap;
  for (let i = 0; i < n; i++) {
    const want = Math.max(last + 8, start + i * gap);
    const s = spoken.find((f) => f >= want && f <= want + gap);
    const f = Math.min(s ?? want, len - XF - 4);
    out.push(f);
    last = f;
  }
  return out;
};

// Pop-in: spring scale + 10-frame fade (never a hard pop)
const Pop: React.FC<{ at: number; children: React.ReactNode; style?: React.CSSProperties; from?: "up" | "scale" | "left" }> = ({
  at,
  children,
  style,
  from = "scale",
}) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const s = spring({ frame: f - at, fps, config: { damping: 18, mass: 0.45, stiffness: 240 } });
  const o = interpolate(f, [at, at + 10], [0, 1], clamp);
  const t =
    from === "up" ? `translateY(${(1 - s) * 50}px)` : from === "left" ? `translateX(${(1 - s) * -80}px)` : `scale(${0.6 + 0.4 * s})`;
  return <div style={{ opacity: o, transform: t, ...style }}>{children}</div>;
};

// ---- Backgrounds (two variants only) ----
const Bg: React.FC<{ dark?: boolean }> = ({ dark }) =>
  dark ? (
    <AbsoluteFill style={{ background: C.ink }}>
      <AbsoluteFill
        style={{ backgroundImage: "radial-gradient(rgba(255,255,255,.10) 2px, transparent 2.5px)", backgroundSize: "28px 28px" }}
      />
      <AbsoluteFill style={{ background: "radial-gradient(ellipse at 50% 45%, transparent 35%, rgba(0,0,0,.55) 100%)" }} />
    </AbsoluteFill>
  ) : (
    <AbsoluteFill style={{ background: C.cream }}>
      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(rgba(6,12,15,.07) 2px, transparent 2px), linear-gradient(90deg, rgba(6,12,15,.07) 2px, transparent 2px)",
          backgroundSize: "90px 90px",
          WebkitMaskImage: "radial-gradient(ellipse at 50% 50%, transparent 30%, #000 75%)",
          maskImage: "radial-gradient(ellipse at 50% 50%, transparent 30%, #000 75%)",
        }}
      />
      <AbsoluteFill
        style={{ backgroundImage: "radial-gradient(rgba(6,12,15,.06) 1.6px, transparent 2px)", backgroundSize: "14px 14px", opacity: 0.6 }}
      />
    </AbsoluteFill>
  );

// ---- Headline zone: max ~7 words, key phrase last line with a terra underline ----
const Headline: React.FC<{ lines: string[]; at: number[]; dark?: boolean }> = ({ lines, at, dark }) => {
  const f = useCurrentFrame();
  const k = lines.length - 1;
  const ul = interpolate(f, [at[k] + 6, at[k] + 22], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  return (
    <div style={{ position: "absolute", top: TOP, left: 80, right: 80, textAlign: "center" }}>
      {lines.map((l, i) => (
        <Pop key={i} at={at[i] ?? 0} from="up">
          <div
            style={{
              fontFamily: SERIF,
              fontWeight: 900,
              fontSize: Math.min(i === k ? 96 : 78, Math.floor(1750 / Math.max(8, l.length))),
              whiteSpace: "nowrap",
              lineHeight: 1.05,
              color: dark ? C.paper : C.ink,
              display: "inline-block",
              position: "relative",
            }}
          >
            {l}
            {i === k && (
              <div
                style={{
                  position: "absolute",
                  left: 0,
                  bottom: -6,
                  height: 12,
                  borderRadius: 6,
                  width: `${ul * 100}%`,
                  background: C.coral,
                }}
              />
            )}
          </div>
        </Pop>
      ))}
    </div>
  );
};

const Mid: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div
    style={{
      position: "absolute",
      top: MID_TOP,
      left: 70,
      right: 70,
      height: MID_H,
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      justifyContent: "center",
    }}
  >
    {children}
  </div>
);

const Pill: React.FC<{ text: string; color?: string; fg?: string; size?: number; outline?: boolean }> = ({
  text,
  color = C.coral,
  fg = color === C.coral ? C.ink : "#fff",
  size = 40,
  outline,
}) => (
  <div
    style={{
      display: "inline-block",
      padding: `${size * 0.35}px ${size * 0.8}px`,
      borderRadius: 999,
      background: outline ? "transparent" : color,
      border: outline ? `2px solid ${color}` : "none",
      color: outline ? color : fg,
      fontFamily: SANS,
      fontWeight: 800,
      fontSize: size,
      letterSpacing: 2,
    }}
  >
    {text}
  </div>
);

// ---- Simple line icons (thin strokes) ----
const Icon: React.FC<{ disc: string; size?: number; color?: string }> = ({ disc, size = 120, color = C.ink }) => {
  const sw = 6;
  const common = { fill: "none", stroke: color, strokeWidth: sw, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  return (
    <svg width={size} height={size} viewBox="0 0 120 120">
      {disc === "SWIM" && (
        <>
          <path d="M10 70 q 12 -12 25 0 t 25 0 t 25 0 t 25 0" {...common} />
          <path d="M10 92 q 12 -12 25 0 t 25 0 t 25 0 t 25 0" {...common} />
          <circle cx="80" cy="38" r="10" {...common} />
          <path d="M28 55 l 22 -18 l 18 14" {...common} />
        </>
      )}
      {disc === "BIKE" && (
        <>
          <circle cx="30" cy="80" r="20" {...common} />
          <circle cx="90" cy="80" r="20" {...common} />
          <path d="M30 80 l 22 -34 h 26 l 12 34 M52 46 l 16 34 h -38" {...common} />
        </>
      )}
      {disc === "RUN" && (
        <>
          <circle cx="70" cy="22" r="10" {...common} />
          <path d="M62 40 l -14 26 l 20 12 l -8 30 M56 52 l 26 6 l 12 -10 M48 66 l -22 4" {...common} />
        </>
      )}
      {disc === "PERSON" && (
        <>
          <circle cx="60" cy="38" r="20" fill={color} stroke="none" />
          <path d="M22 112 q 0 -46 38 -46 q 38 0 38 46 z" fill={color} stroke="none" />
        </>
      )}
      {disc === "PIN" && (
        <>
          <path d="M60 110 C 30 70 24 58 24 46 a 36 36 0 0 1 72 0 c 0 12 -6 24 -36 64 z" fill={color} stroke="none" />
          <circle cx="60" cy="46" r="13" fill="#fff" />
        </>
      )}
    </svg>
  );
};

const Circle: React.FC<{ children: React.ReactNode; size?: number; ring?: string; bg?: string }> = ({
  children,
  size = 200,
  ring = C.ink,
  bg = C.paper,
}) => (
  <div
    style={{
      width: size,
      height: size,
      borderRadius: "50%",
      border: `3px solid ${ring}`,
      background: bg,
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
    }}
  >
    {children}
  </div>
);

const fmtDist = (n: number) => (Math.abs(n - Math.round(n)) < 0.05 ? Math.round(n).toLocaleString("en-US") : n.toFixed(1));
const km = (l: { dist: number; unit: string }) => (l.unit === "m" ? l.dist / 1000 : l.dist);
const split = (t: string) => {
  const m = t.match(/^(.+?[.,;:!?])\s+(.+)$/);
  return m ? [m[1], m[2]] : [t];
};

// ---------------- Scenes ----------------
const Card: React.FC<SP> = (p) => {
  const f = useCurrentFrame();
  const b = useBeats(p, 2, 40);
  const z = interpolate(f, [0, 80], [2.4, 1], { ...clamp, easing: Easing.inOut(Easing.cubic) });
  const ch = 1500 * (1080 / 1000);
  const top = (1920 - ch) / 2;
  return (
    <AbsoluteFill style={{ background: C.cream, overflow: "hidden" }}>
      <div style={{ position: "absolute", left: 0, top, width: 1080, height: ch, transformOrigin: `540px ${443}px`, transform: `scale(${z})` }}>
        <Img src={staticFile(p.card)} style={{ width: 1080, height: ch }} />
      </div>
      <div style={{ position: "absolute", top: 230, left: 0, right: 0, display: "flex", justifyContent: "center", gap: 20 }}>
        <Pop at={b[0]}>
          <Pill text={(p.type || "").toUpperCase()} color={C.ink} size={38} />
        </Pop>
        <Pop at={b[1]}>
          <Pill text={p.dateLine.split("·")[0].trim()} size={38} />
        </Pop>
      </div>
    </AbsoluteFill>
  );
};

const Hook: React.FC<SP> = (p) => {
  const lines = p.hook.slice(0, 3);
  const b = useBeats(p, lines.length + 4);
  const discs = p.legs.map((l) => l.disc).slice(0, 3);
  const focus = (p.spotlightDisc || discs[0] || "SWIM").toUpperCase();
  const h = lines.length;
  return (
    <>
      <Bg />
      <Headline lines={lines} at={b.slice(0, h)} />
      <Mid>
        <div style={{ display: "flex", gap: 44 }}>
          {discs.map((d, i) => (
            <Pop key={d} at={b[h + i]}>
              <Circle size={230} ring={d === focus ? C.coral : C.ink} bg={d === focus ? "#FFE9E8" : C.paper}>
                <Icon disc={d} size={130} color={d === focus ? C.terra : C.ink} />
              </Circle>
            </Pop>
          ))}
        </div>
        <div style={{ height: 60 }} />
        <Pop at={b[h + 3]} from="up">
          <Pill text={`${p.type} · ${p.place.split("·")[0].split(",")[0].trim()}`} color={C.ink} size={36} outline />
        </Pop>
      </Mid>
    </>
  );
};

const Legs: React.FC<SP> = (p) => {
  const f = useCurrentFrame();
  const n = p.legs.length;
  // leg cues (seconds relative to the voice line) win when present
  const beats = useBeats(p, n + 2);
  const cue = (i: number) => (p.legCues?.[i] != null ? Math.max(4, Math.round(p.legCues[i] * FPS) + XF / 2 - 4) : beats[i + 1]);
  const total = p.legs.reduce((a, l) => a + km(l), 0);
  const active = p.legs.reduce((a, _l, i) => (f >= cue(i) ? i : a), -1);
  const title = p.legsTitle ? [p.legsTitle] : ["Three legs.", `${fmtDist(total)} km total.`];
  return (
    <>
      <Bg />
      <Headline lines={title} at={[beats[0], cue(n - 1) + 20].slice(0, title.length)} />
      <Mid>
        {/* proportional split bar */}
        <div style={{ display: "flex", width: 900, height: 46, borderRadius: R, overflow: "hidden", background: BRAND.SAND, marginBottom: 70 }}>
          {p.legs.map((l, i) => {
            const w = interpolate(f, [cue(i), cue(i) + 12], [0, (km(l) / total) * 900], { ...clamp, easing: Easing.out(Easing.cubic) });
            return <div key={i} style={{ width: w, height: 46, background: discColor(l.disc), opacity: i === active ? 1 : 0.35 }} />;
          })}
        </div>
        {p.legs.map((l, i) => {
          const c = cue(i);
          const prog = interpolate(f, [c, c + 14], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
          const on = i === active;
          return (
            <Pop key={i} at={c} from="left" style={{ width: 900, marginBottom: 26 }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 30,
                  padding: "22px 34px",
                  borderRadius: R,
                  border: `2px solid ${on ? discColor(l.disc) : C.line}`,
                  background: on ? C.paper : "transparent",
                  opacity: on ? 1 : 0.45,
                  filter: on ? "none" : "blur(1.5px)",
                }}
              >
                <Icon disc={l.disc} size={84} color={discColor(l.disc)} />
                <div style={{ fontFamily: SANS, fontWeight: 800, fontSize: 40, letterSpacing: 3, color: discColor(l.disc), width: 150 }}>{l.disc}</div>
                <div style={{ flex: 1, fontFamily: SANS, fontWeight: 500, fontSize: 30, color: C.muted }}>{l.note}</div>
                <div style={{ fontFamily: SERIF, fontWeight: 900, fontSize: 84, color: C.ink }}>
                  {fmtDist(l.dist * prog)}
                  <span style={{ fontSize: 40, marginLeft: 6 }}>{l.unit}</span>
                </div>
              </div>
            </Pop>
          );
        })}
      </Mid>
    </>
  );
};

const Spotlight: React.FC<SP> = (p) => {
  const f = useCurrentFrame();
  const parts = split(p.spotlightTrap);
  const t = p.spotlightTitle.slice(0, 2);
  const b = useBeats(p, t.length + 2 + parts.length);
  const disc = (p.spotlightDisc || "SWIM").toUpperCase();
  const ringAt = b[t.length + 1];
  const ring = interpolate((f - ringAt) % 40, [0, 40], [1, 1.5], clamp);
  const ringO = f < ringAt ? 0 : interpolate((f - ringAt) % 40, [0, 40], [0.6, 0], clamp);
  return (
    <>
      <Bg dark />
      <Headline lines={t} at={b.slice(0, t.length)} dark />
      <Mid>
        <div style={{ position: "relative", width: 300, height: 300, display: "flex", alignItems: "center", justifyContent: "center" }}>
          <div style={{ position: "absolute", width: 280, height: 280, borderRadius: "50%", border: `4px solid ${C.coral}`, transform: `scale(${ring})`, opacity: ringO }} />
          <Pop at={b[t.length]}>
            <Circle size={280} ring={C.coral} bg="rgba(255,107,107,.15)">
              <Icon disc={disc} size={160} color={C.coral} />
            </Circle>
          </Pop>
        </div>
        <div style={{ height: 50 }} />
        <div
          style={{
            width: 900,
            borderRadius: R,
            border: "2px solid rgba(255,255,255,.25)",
            background: "rgba(255,255,255,.06)",
            padding: "34px 40px",
          }}
        >
          <Pop at={b[t.length + 1]} from="up">
            <Pill text="WATCH OUT" size={30} />
          </Pop>
          {parts.map((s, i) => (
            <Pop key={i} at={b[t.length + 2 + i]} from="up">
              <div style={{ fontFamily: SANS, fontWeight: 700, fontSize: 44, lineHeight: 1.25, color: i === parts.length - 1 ? C.paper : "rgba(255,255,255,.7)", marginTop: 20 }}>
                {s}
              </div>
            </Pop>
          ))}
        </div>
      </Mid>
    </>
  );
};

const Fit: React.FC<SP> = (p) => {
  const f = useCurrentFrame();
  const score = Math.max(1, Math.min(5, Math.round(p.beginnerFit)));
  const lit = score * 4; // of 20
  const b = useBeats(p, 7);
  // fill the lit icons one row (5) per beat, so each row reads as its own change
  const rowAt = (r: number) => b[1 + Math.min(r, 4)];
  return (
    <>
      <Bg />
      <Headline lines={["Good first race?", `${score} out of 5.`]} at={[b[0], b[5]]} />
      <Mid>
        <Pop at={b[0] + 4}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 150px)", gap: 24 }}>
            {Array.from({ length: 20 }).map((_, i) => {
              const at = rowAt(Math.floor(i / 5)) + (i % 5);
              const on = i < lit && f >= at;
              const s = on ? interpolate(f, [at, at + 6], [1.25, 1], clamp) : 1;
              return (
                <div key={i} style={{ display: "flex", justifyContent: "center", transform: `scale(${s})` }}>
                  <Icon disc="PERSON" size={110} color={on ? C.coral : "#D3CEC6"} />
                </div>
              );
            })}
          </div>
        </Pop>
        <div style={{ height: 50 }} />
        <Pop at={b[6]} from="up">
          <Pill text={score >= 4 ? "BEGINNER-FRIENDLY" : score === 3 ? "DOABLE WITH PREP" : "BETTER AS RACE #2"} color={C.ink} size={36} />
        </Pop>
      </Mid>
    </>
  );
};

const Cost: React.FC<SP> = (p) => {
  const f = useCurrentFrame();
  const cur = p.currency || "MXN";
  const b = useBeats(p, 5);
  const count = (v: number, at: number) => Math.round(v * interpolate(f, [at, at + 14], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) }));
  const bar = interpolate(f, [b[2], b[3] + 10], [0.25, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  const box = (label: string, v: number, at: number, hi?: boolean) => (
    <Pop at={at}>
      <div style={{ width: 420, borderRadius: R, border: `2px solid ${hi ? C.terra : C.line}`, background: C.paper, padding: "30px 0", textAlign: "center" }}>
        <div style={{ fontFamily: SANS, fontWeight: 800, fontSize: 28, letterSpacing: 4, color: C.muted }}>{label}</div>
        <div style={{ fontFamily: SERIF, fontWeight: 900, fontSize: 92, color: hi ? C.terra : C.ink }}>${count(v, at).toLocaleString("en-US")}</div>
        <div style={{ fontFamily: SANS, fontWeight: 700, fontSize: 26, color: C.muted }}>{cur}</div>
      </div>
    </Pop>
  );
  return (
    <>
      <Bg />
      <Headline lines={["What it really costs.", "All in."]} at={[b[0], b[4]]} />
      <Mid>
        <div style={{ display: "flex", gap: 40 }}>
          {box("LOW", p.costLow, b[1])}
          {box("HIGH", p.costHigh, b[3], true)}
        </div>
        <div style={{ width: 880, height: 30, borderRadius: 15, background: BRAND.SAND, marginTop: 60, overflow: "hidden" }}>
          <div style={{ width: `${bar * 100}%`, height: 30, background: `linear-gradient(90deg, ${C.ink}, ${C.coral})` }} />
        </div>
        <div style={{ height: 40 }} />
        <Pop at={b[4]} from="up">
          <Pill text={p.costNote} color={C.ink} size={30} outline />
        </Pop>
      </Mid>
    </>
  );
};

const Check: React.FC<SP> = (p) => {
  const f = useCurrentFrame();
  const items = p.unverified.slice(0, 4);
  const b = useBeats(p, items.length + 1);
  const active = items.reduce((a, _x, i) => (f >= b[i + 1] ? i : a), -1);
  return (
    <>
      <Bg />
      <Headline lines={["Check before", `you sign up.`]} at={[b[0], b[0] + 8]} />
      <Mid>
        {items.map((t, i) => {
          const on = i === active;
          const done = i < active;
          return (
            <Pop key={i} at={b[i + 1]} from="left" style={{ width: 900, marginBottom: 26 }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 30,
                  padding: "30px 36px",
                  borderRadius: R,
                  border: `2px solid ${on ? C.coral : C.line}`,
                  background: on ? C.paper : "transparent",
                  opacity: on ? 1 : 0.4,
                  filter: on ? "none" : "blur(1.5px)",
                }}
              >
                <div style={{ width: 54, height: 54, borderRadius: 14, border: `3px solid ${on ? C.coral : C.ink}`, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: SANS, fontWeight: 900, fontSize: 36, color: C.terra }}>
                  {done || on ? "✓" : ""}
                </div>
                <div style={{ fontFamily: SANS, fontWeight: 700, fontSize: 48, color: C.ink }}>{t}</div>
              </div>
            </Pop>
          );
        })}
      </Mid>
    </>
  );
};

const Cta: React.FC<SP> = (p) => {
  const f = useCurrentFrame();
  const b = useBeats(p, 5);
  const pulse = f > b[4] ? 1 + 0.04 * Math.sin((f - b[4]) / 4) : 1;
  return (
    <>
      <Bg dark />
      <Headline lines={[p.ctaTitle && p.ctaTitle.split(" ").length <= 6 ? p.ctaTitle : "The full brief is free.", p.url || "triathlon.mx"]} at={[b[0], b[4]]} dark />
      <Mid>
        <Pop at={b[1]}>
          <div style={{ width: 760, borderRadius: R, background: C.paper, padding: 40, boxShadow: "0 30px 80px rgba(0,0,0,.35)" }}>
            <div style={{ fontFamily: SANS, fontWeight: 800, fontSize: 24, letterSpacing: 4, color: C.terra }}>RACE BRIEF</div>
            <div style={{ fontFamily: SERIF, fontWeight: 900, fontSize: 60, color: C.ink, lineHeight: 1.05, marginTop: 10 }}>{p.name}</div>
            <div style={{ fontFamily: SANS, fontWeight: 600, fontSize: 28, color: C.muted, marginTop: 10 }}>{p.dateLine}</div>
            <div style={{ display: "flex", gap: 14, marginTop: 26 }}>
              {p.legs.map((l, i) => (
                <Pop key={i} at={b[2] + i * 5}>
                  <Pill text={`${l.disc} ${fmtDist(l.dist)}${l.unit}`} color={discColor(l.disc)} size={24} />
                </Pop>
              ))}
            </div>
          </div>
        </Pop>
        <div style={{ height: 60 }} />
        <Pop at={b[3]}>
          <div style={{ transform: `scale(${pulse})` }}>
            <Pill text="Read it at triathlon.mx" size={44} />
          </div>
        </Pop>
      </Mid>
    </>
  );
};

const MAP: Record<string, React.FC<SP>> = {
  card: Card,
  hook: Hook,
  legs: Legs,
  spotlight: Spotlight,
  swim: Spotlight,
  fit: Fit,
  cost: Cost,
  check: Check,
  cta: Cta,
};

// Crossfade wrapper + slow push-in (same as the default style)
const Scene: React.FC<{ len: number; children: React.ReactNode }> = ({ len, children }) => {
  const f = useCurrentFrame();
  const opacity = interpolate(f, [0, XF, len - XF, len], [0, 1, 1, 0], clamp);
  const scale = interpolate(f, [0, len], [1.0, 1.03]);
  return (
    <AbsoluteFill style={{ opacity }}>
      <AbsoluteFill style={{ transform: `scale(${scale})` }}>{children}</AbsoluteFill>
    </AbsoluteFill>
  );
};

// Bottom zone: presenter listening loop, faded into the ground; hidden on the card opener
const Presenter: React.FC<{ src: string; scenes: Sc[]; total: number }> = ({ src, scenes, total }) => {
  const f = useCurrentFrame();
  const card = scenes.find((s) => s.id === "card");
  const start = card ? card.from + card.len - XF : 0;
  const o = interpolate(f, [start, start + XF], [0, 1], clamp);
  const ground = (fr: number) => {
    const s = scenes.find((x) => fr >= x.from && fr < x.from + x.len) || scenes[scenes.length - 1];
    return s.id === "spotlight" || s.id === "swim" || s.id === "cta" ? C.ink : C.cream;
  };
  return (
    <>
    <div style={{ position: "absolute", top: BOT - 34, left: 96, right: 96, height: 8, background: ground(f) === C.ink ? "rgba(255,255,255,.2)" : "rgba(6,12,15,.15)", borderRadius: 4, opacity: o }}>
      <div style={{ width: `${(f / total) * 100}%`, height: 8, background: C.coral, borderRadius: 4 }} />
    </div>
    <div style={{ position: "absolute", left: 0, right: 0, top: BOT, height: 1920 - BOT, opacity: o, overflow: "hidden" }}>
      <div style={{ position: "absolute", left: 240, width: 600, height: 600, top: 0, borderRadius: R, overflow: "hidden" }}>
        <Loop durationInFrames={150}>
          <OffthreadVideo src={staticFile(src)} muted style={{ width: 600, height: 600, objectFit: "cover" }} />
        </Loop>
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 120, background: `linear-gradient(${ground(f)}, transparent)` }} />
    </div>
    </>
  );
};

export const BriefKallaway: React.FC<KProps> = (props) => {
  const { total, scenes } = timeline(props);
  const f = useCurrentFrame();
  const first = scenes[0];
  const tagO = interpolate(f, [first.len - XF, first.len], [0, 1], clamp);
  const dark = (() => {
    const s = scenes.find((x) => f >= x.from && f < x.from + x.len);
    return s && (s.id === "spotlight" || s.id === "swim" || s.id === "cta");
  })();
  return (
    <AbsoluteFill style={{ background: C.cream }}>
      {scenes.map((s) => {
        const Comp = MAP[s.id];
        return (
          <Sequence key={s.id} from={s.from} durationInFrames={s.len}>
            <Scene len={s.len}>
              <Comp {...props} sc={s} />
            </Scene>
          </Sequence>
        );
      })}
      {props.presenter && <Presenter src={props.presenter} scenes={scenes} total={total} />}
      <div style={{ position: "absolute", top: 150, left: 0, right: 0, textAlign: "center", opacity: tagO, fontFamily: SANS, fontWeight: 800, fontSize: 30, letterSpacing: 6, color: dark ? C.paper : C.ink }}>
        TRILAUNCHPAD · RACE BRIEF
      </div>
      <Audio src={staticFile(props.vo)} />
      <Audio src={staticFile("bed.wav")} volume={0.3} />
    </AbsoluteFill>
  );
};
