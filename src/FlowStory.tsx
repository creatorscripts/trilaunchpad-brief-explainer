import { BRAND } from "./brand";
import React from "react";
import { AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame } from "remotion";
import { geoInterpolate, geoOrthographic, geoPath } from "d3-geo";
import { feature } from "topojson-client";
import "@fontsource/inter/500.css";
import "@fontsource/inter/900.css";
import "@fontsource/fraunces/600-italic.css";
import world from "world-atlas/countries-50m.json";

// FLOW story reel: one continuous camera. A scene plan (Make "SCENE DIRECTOR") picks a scene type per shot;
// each scene becomes an object in the next one, graphics sit behind the cut-out subject / presenter, and
// every element lands on its spoken word. Props are built by scripts/prepare_flow.py.
// Scene types: photo number strike route map compare split list talk chat close

export type Word = [string, number, number]; // word, start, end (s, whole reel)
export type FlowScene = {
  type: "photo" | "number" | "strike" | "route" | "map" | "compare" | "split" | "list" | "talk" | "chat" | "close";
  s: number; e: number; // start of the line, start of the next line
  words: Word[];
  img: string; clip?: string; cut?: string; // still, moving clip, subject cut-out (same framing as still)
  band?: "top" | "low"; tx?: number; tw?: number; ty?: number; // where the title is readable: centre x, max width, y
  topY?: number; bottomY?: number; // split: picture offset that keeps the face in view
  title?: string; titleAt: number;
  plate?: string; plateAt: number;
  value?: number; unit?: string; decimals?: number; prefix?: string; suffix?: string; qual?: string; // qual: "under", "almost"
  steps?: string[]; // route: steps already done
  place?: string; country?: string; lon?: number; lat?: number; countryId?: string;
  left?: number; leftTag?: string; leftAt?: number; rightTag?: string; rightAt?: number; // compare
  top?: number; bottom?: number; topTitle?: string; topPlate?: string; topAt?: number; topPlateAt?: number;
  bottomTitle?: string; bottomPlate?: string; bottomAt?: number; bottomPlateAt?: number; topNot?: boolean; bottomNot?: boolean; // split; Not = crossed out
  items?: { text: string; at: number }[]; // list
  message?: string; reply?: string; sendAt?: number; replyAt?: number; // chat
  presenter?: { dir: string; n: number; synced: boolean; top?: number; chin?: number }; // head top and chin, y in the frame
  text?: string; text2?: string; text2At?: number; plate2?: string; low?: boolean; // number: a time such as 7:47:27; low: a face stands where the words would go
  hook?: boolean; // opening: title + plate are one sentence and always stand together
  looks?: { at: number; z: number }[]; clearAt?: number; cue?: { x: number; y: number; r: number }; // two-second rule: extra camera moves; words leave and the camera goes in; coral ring on the thing to watch
  punchAt?: number; fx?: number; fy?: number; pipFrom?: number; pipTo?: number; splitAt?: number; pipY?: number; topImg?: string; room?: string; botImg?: string; // second look inside one line
};
export type FlowProps = { total: number; scenes: FlowScene[]; vo: string; bed?: string };

const W = 1080, H = 1920;
const { PAPER: CREAM, INK, CORAL, TEAL, TEAL_DEEP } = BRAND;
const SANS = "Inter, sans-serif", SERIF = "Fraunces, serif";
export const flowFrames = (p: FlowProps) => Math.max(30, Math.round(p.total * 30));

const cl = (x: number) => Math.min(1, Math.max(0, x));
const io = (x: number) => { x = cl(x); return x < 0.5 ? 16 * x ** 5 : 1 - Math.pow(-2 * x + 2, 5) / 2; };
const out = (x: number) => { x = cl(x); return x >= 1 ? 1 : 1 - Math.pow(2, -10 * x); };
const back = (x: number) => { x = cl(x); const c = 1.4; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
const ease = (x: number) => { x = cl(x); return x * x * (3 - 2 * x); };
const mx = (a: number, b: number, p: number) => a + (b - a) * p;
const LEAD = 0.32, DUR = 0.74; // hand-off starts LEAD before the line
const prog = (t: number, s: number, d = DUR) => io((t - (s - LEAD)) / d);
const blurAt = (t: number, s: number, k: number, d = DUR) => { const v = Math.abs(prog(t + 0.017, s, d) - prog(t - 0.017, s, d)) * 30 * d * k; return v > 0.6 ? `blur(${v.toFixed(1)}px)` : undefined; };
const IO4 = (t: number, a: number) => io((t - a + 0.12) / 0.42);
const look = (t: number, z0: number, looks?: { at: number; z: number }[]) => { let z = z0; for (const l of looks || []) z = mx(z, l.z, IO4(t, l.at)); return z; };
// first second: a ring drawn around the one thing to watch, gone before the camera moves on
const Cue: React.FC<{ t: number; c?: { x: number; y: number; r: number } }> = ({ t, c }) => {
  if (!c || t > 1.75) return null;
  const p = out((t - 0.12) / 0.45), o = 1 - cl((t - 1.4) / 0.3), L = 2 * Math.PI * c.r;
  return <svg width={W} height={H} style={{ position: "absolute", left: 0, top: 0, opacity: o }}><circle cx={c.x} cy={c.y} r={c.r * (1 + 0.04 * Math.sin(t * 9))} fill="none" stroke={CORAL} strokeWidth={17} strokeLinecap="round" strokeDasharray={`${L * p} ${L * 1.2}`} transform={`rotate(-110 ${c.x} ${c.y})`} style={{ filter: "drop-shadow(0 3px 10px rgba(6,12,15,.5))" }} /></svg>;
};
const fit = (s: string, base: number, w = 940) => Math.min(base, w / Math.max(1, s.length * 0.575));

type R = { x: number; y: number; w: number; h: number; r: number; rot?: number };
const FULL: R = { x: 0, y: 0, w: W, h: H, r: 0 };
const lerpR = (a: R, b: R, p: number): R => ({ x: mx(a.x, b.x, p), y: mx(a.y, b.y, p), w: mx(a.w, b.w, p), h: mx(a.h, b.h, p), r: mx(a.r, b.r, p), rot: mx(a.rot || 0, b.rot || 0, p) });

const Card: React.FC<{ r: R; focus?: number; shadow?: number; blur?: string; children: React.ReactNode }> = ({ r, focus = 0.5, shadow = 1, blur, children }) => {
  const s = Math.max(r.w / W, r.h / H);
  return (
    <div style={{ position: "absolute", left: r.x, top: r.y, width: r.w, height: r.h, borderRadius: r.r, overflow: "hidden", transform: `rotate(${r.rot || 0}deg)`, filter: blur, boxShadow: shadow > 0.02 ? `0 ${30 * shadow}px ${70 * shadow}px rgba(20,28,30,${0.38 * shadow})` : undefined }}>
      <div style={{ position: "absolute", width: W, height: H, transformOrigin: "0 0", transform: `translate(${(r.w - W * s) / 2}px, ${(r.h - H * s) * focus}px) scale(${s})` }}>{children}</div>
    </div>
  );
};

// ---- type system
const Title: React.FC<{ t: number; at: number; text: string; x?: number; y: number; size: number; color?: string; align?: "left" | "center" }> = ({ t, at, text, x = 0, y, size, color = "#fff", align = "center" }) => (
  <div style={{ position: "absolute", left: x, right: 0, top: y, textAlign: align, fontFamily: SANS, fontWeight: 900, fontSize: size, lineHeight: 0.95, letterSpacing: -size * 0.045, color, whiteSpace: "nowrap" }}>
    {text.split("").map((c, i) => { const p = out((t - at - i * 0.025) / 0.45); return <span key={i} style={{ display: "inline-block", whiteSpace: "pre", transform: `translateY(${(1 - p) * size * 0.7}px)`, opacity: cl(p * 1.6), filter: p < 0.7 ? `blur(${(0.7 - p) * 12}px)` : undefined }}>{c}</span>; })}
  </div>
);
const Plate: React.FC<{ t: number; at: number; text: string; x?: number; cx?: number; y: number; size?: number; bg?: string; rot?: number }> = ({ t, at, text, x, cx, y, size = 92, bg = CORAL, rot = -2 }) => {
  if (!text || t < at) return null;
  const p = out((t - at) / 0.4), s = Math.min(size, 900 / Math.max(1, text.length * 0.5 + 0.6));
  return (
    <div style={{ position: "absolute", left: cx !== undefined ? cx : x, top: y, transform: `${cx !== undefined ? "translateX(-50%) " : ""}rotate(${rot}deg)`, clipPath: `inset(-10% ${(1 - p) * 100}% -10% 0)` }}>
      <span style={{ display: "inline-block", padding: `${s * 0.05}px ${s * 0.26}px ${s * 0.16}px`, background: bg, color: INK, fontFamily: SERIF, fontStyle: "italic", fontWeight: 600, fontSize: s, lineHeight: 1.05, letterSpacing: -s * 0.02, whiteSpace: "nowrap" }}>{text}</span>
    </div>
  );
};
const capWord = (w: string) => { const c = w.replace(/[.,;:!?]+$/, ""); return /^[A-Z][a-z]+$/.test(c) ? c : c; };
const Cap: React.FC<{ t: number; words: Word[]; x?: number; y?: number; w?: number; size?: number; color?: string; align?: "left" | "center" }> = ({ t, words, x = 90, y = 1500, w = 900, size = 58, color = "#fff", align = "center" }) => {
  const chunks: Word[][] = []; let cur: Word[] = [];
  words.forEach((q, i) => {
    const len = cur.reduce((a, z) => a + z[0].length + 1, 0);
    if (cur.length && (cur.length >= 5 || len + q[0].length > 26 || (/[,.;:!?]$/.test(words[i - 1][0]) && cur.length > 1))) { chunks.push(cur); cur = []; }
    cur.push(q);
  });
  if (cur.length) chunks.push(cur);
  const k = chunks.findIndex((c, i) => t < (i + 1 < chunks.length ? chunks[i + 1][0][1] : c[c.length - 1][2] + 0.35));
  if (k < 0 || t < chunks[k][0][1] - 0.02) return null;
  return (
    <div style={{ position: "absolute", left: x, top: y, width: w, textAlign: align, fontFamily: SANS, fontWeight: 500, fontSize: size, lineHeight: 1.18, letterSpacing: -1, color, textShadow: color === "#fff" ? "0 0 3px rgba(0,0,0,.45), 0 2px 18px rgba(0,0,0,.7)" : undefined }}>
      {chunks[k].map((q, i) => { const p = out((t - q[1] + 0.03) / 0.22); return <span key={i} style={{ display: "inline-block", marginRight: "0.26em", opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>{capWord(q[0])}</span>; })}
    </div>
  );
};

// ---- worlds
const Paper: React.FC = () => <AbsoluteFill style={{ background: CREAM, backgroundImage: "radial-gradient(rgba(30,43,47,.16) 2px, transparent 2.4px)", backgroundSize: "54px 54px" }} />;
const full: React.CSSProperties = { position: "absolute", left: 0, top: 0, width: W, height: H, objectFit: "cover" };
// presenter: alpha frames, 24 fps. Synced clips start with the line; loops ping-pong.
const Presenter: React.FC<{ t: number; sc: FlowScene; style?: React.CSSProperties }> = ({ t, sc, style }) => {
  const p = sc.presenter; if (!p) return null;
  const f = Math.max(0, Math.floor((t - sc.s) * 24)), k = f % (2 * p.n - 2), i = k < p.n ? k : 2 * p.n - 2 - k;
  return <Img src={staticFile(`${p.dir}/${String(i).padStart(3, "0")}.webp`)} style={{ ...full, ...style }} />;
};
// the presenter stands inside the story: that shot's own picture, out of focus
const Room: React.FC<{ sc: FlowScene; z?: number; dim?: number }> = ({ sc, z = 1, dim = 0.4 }) => (
  <><Img src={staticFile(sc.room || sc.img)} style={{ ...full, filter: "blur(16px)", transform: `scale(${1.1 * z})` }} /><AbsoluteFill style={{ background: `linear-gradient(rgba(24,34,38,${dim + 0.12}), rgba(24,34,38,${dim - 0.1}))` }} /></>
);

// where the presenter stands so that the words above the head stay readable
const stand = (sc: FlowScene, target: number, maxHead: number, maxS: number) => {
  const top = sc.presenter?.top ?? 200, chin = sc.presenter?.chin ?? 1000, h = Math.max(200, chin - top);
  const s = Math.max(((1920 - target) / (1920 - top)) * 1.02, Math.min(maxS, maxHead / h));
  return { s, a: target - 768 - s * (top - 768), chinY: target + s * h, h, mid: (top + chin) / 2 };
};
const tf = (a: number, s: number): React.CSSProperties => ({ transformOrigin: "50% 768px", transform: `translateY(${a}px) scale(${s})` });

type Ctx = { t: number; i: number; sc: FlowScene; all: FlowScene[]; depth: number };
const SCap: React.FC<Ctx & { y?: number; color?: string; size?: number }> = ({ t, sc, y, color, size, depth }) => (depth > 0 ? null : <Cap t={t} words={sc.words} y={y} color={color} size={size} />);

// picture with optional title behind the subject
const Photo: React.FC<Ctx> = (c) => {
  const { t, sc } = c, q = ease((t - sc.s + LEAD) / (sc.e - sc.s + 1)), moving = sc.clip && c.depth === 0 && !sc.cut;
  const top = sc.band !== "low", cx = sc.tx ?? 540, tw = sc.tw ?? 940, ts = sc.title ? fit(sc.title, top ? 230 : 190, tw) : 0, y = sc.ty ?? (top ? 300 : 1130);
  // quick push in on a spoken word: one picture gives two looks. With a cut-out the whole picture moves, so no letter gets covered.
  const pu = sc.punchAt ? io((t - sc.punchAt + 0.12) / 0.42) : 0, zo = look(t, 1 + pu * (sc.cut ? 0.1 : 0.34), sc.looks), cz = sc.clearAt ? IO4(t, sc.clearAt) : 0, org = `${sc.fx ?? 540}px ${sc.fy ?? 960}px`;
  const inner = <>
      <AbsoluteFill style={{ background: top ? "linear-gradient(rgba(12,18,22,.58), rgba(12,18,22,0) 42%, rgba(12,18,22,0) 66%, rgba(12,18,22,.5))" : "linear-gradient(rgba(12,18,22,.12), rgba(12,18,22,0) 40%, rgba(12,18,22,.68))" }} />
      {sc.title && <div style={{ opacity: 1 - cz }}><Title t={t} at={sc.titleAt} text={sc.title} x={2 * cx - 1080} y={y} size={ts} /></div>}
      {sc.cut && <Img src={staticFile(sc.cut)} style={{ ...full, transformOrigin: "50% 80%", transform: `scale(${1.035 + 0.075 * q})` }} />}
      {sc.plate && <div style={{ opacity: 1 - cz }}><Plate t={t} at={sc.plateAt} text={sc.plate} cx={cx} y={sc.title ? y + ts * 1.02 + 8 : top ? 330 : 1290} size={Math.min(100, tw / Math.max(1, sc.plate.length * 0.5 + 0.6), top ? 100 : 88)} /></div>}
  </>;
  return (
    <AbsoluteFill style={{ overflow: "hidden", background: INK }}>
      <AbsoluteFill style={{ transformOrigin: org, transform: cz > 0 ? `scale(${1 + 0.3 * cz})` : undefined, filter: sc.clearAt ? blurAt(t, sc.clearAt + 0.2, 1.4, 0.42) : undefined }}>
      <AbsoluteFill style={sc.cut ? { transformOrigin: `${cx}px 700px`, transform: `scale(${zo})` } : { transformOrigin: org, transform: `scale(${zo})`, filter: sc.punchAt ? blurAt(t, sc.punchAt + 0.2, 1.6, 0.42) : undefined }}>
      <Img src={staticFile(sc.img)} style={{ ...full, transform: `scale(${1.03 + 0.04 * q})` }} />
      {moving && <Sequence from={Math.round((sc.s - LEAD) * 30)} layout="none"><OffthreadVideo src={staticFile(sc.clip!)} muted style={{ ...full, transform: `scale(${1.02 + 0.03 * q})` }} /></Sequence>}
      {sc.cut ? inner : null}
      {c.i === 0 && c.depth === 0 && <Cue t={t} c={sc.cue} />}
      </AbsoluteFill>
      </AbsoluteFill>
      {sc.cut ? null : inner}
      <SCap {...c} />
    </AbsoluteFill>
  );
};
const fmt = (n: number, d: number) => n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const BigNumber: React.FC<Ctx> = (c) => {
  const { t } = c, second = c.sc.text2 && t >= c.sc.text2At! - 0.35, S = c.sc;
  const sc: FlowScene = second ? { ...S, text: S.text2, titleAt: S.text2At!, qual: undefined, unit: undefined, plate: S.plate2, plateAt: S.text2At! + 0.5 } : S;
  const look = S.text2At ?? S.punchAt, zo = 1 + (look ? io((t - look + 0.12) / 0.42) * 0.1 : 0);
  const q = ease((t - sc.s + LEAD) / (sc.e - sc.s + 1)), a = sc.titleAt, v = sc.value || 0, d = sc.decimals || 0;
  const n = v * out((t - a + 0.35) / 0.95), final = sc.text || `${sc.prefix || ""}${fmt(v, d)}${sc.suffix || ""}`, cx = sc.tx ?? 540, tw = Math.min(sc.tw ?? 940, 2 * Math.min(cx, W - cx) - 110), size = Math.min(sc.band === "low" ? 300 : 560, tw / (final.replace(/[.,:]/g, "").length * 0.6 + (final.match(/[.,:]/g) || []).length * 0.28));
  const top = sc.band !== "low", y = top ? 330 + (560 - size) * 0.25 : (sc.ty ?? 1060);
  return (
    <AbsoluteFill style={{ overflow: "hidden", background: INK }}>
      <AbsoluteFill style={{ transformOrigin: `${S.tx ?? 540}px 700px`, transform: `scale(${zo})` }}>
      <Img src={staticFile(sc.img)} style={{ ...full, transform: `scale(${1.03 + 0.03 * q})` }} />
      <AbsoluteFill style={{ background: top ? "linear-gradient(rgba(12,18,22,.55), rgba(12,18,22,.05) 50%, rgba(12,18,22,.45))" : "linear-gradient(rgba(12,18,22,.1), rgba(12,18,22,.72) 75%)" }} />
      {t > a - 0.35 && <div style={{ position: "absolute", left: 2 * cx - 1080, right: 0, top: y, textAlign: "center", fontFamily: SANS, fontWeight: 900, fontSize: size, lineHeight: 0.9, letterSpacing: -size * 0.065, color: "#fff", fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", transform: `translateY(${(1 - out((t - a + 0.35) / 0.5)) * 220}px) scale(${1 + 0.05 * ease((t - a) / 3)})`, opacity: cl((t - a + 0.35) / 0.15) }}>{sc.text || <>{sc.prefix}{fmt(d ? n : Math.round(n), d)}{sc.suffix}</>}</div>}
      {sc.cut && <Img src={staticFile(sc.cut)} style={{ ...full, transformOrigin: "50% 80%", transform: `scale(${1.035 + 0.075 * q})` }} />}
      {sc.qual && <Plate t={t} at={a - 0.2} text={sc.qual} cx={cx} y={y - 128} size={92} bg={TEAL} />}
      {sc.unit && <Plate t={t} at={a + 0.25} text={sc.unit} cx={cx} y={y + size * 0.86 + 10} size={top ? 104 : 84} />}
      {sc.plate && (top || !sc.unit) && <Plate t={t} at={sc.plateAt} text={sc.plate} cx={cx} y={y + size * 0.86 + (sc.unit ? 150 : 10)} size={78} bg={sc.unit ? TEAL : CORAL} rot={2} />}
      </AbsoluteFill>
      <SCap {...c} />
    </AbsoluteFill>
  );
};
const Strike: React.FC<Ctx> = (c) => {
  const { t, sc } = c, q = ease((t - sc.s + LEAD) / (sc.e - sc.s + 1)), top = sc.band !== "low", cx = sc.tx ?? 540, size = fit(sc.title || "", top ? 350 : 220, sc.tw ?? 940), st = out((t - sc.plateAt) / 0.35), y = top ? 310 + (350 - size) * 0.3 : (sc.ty ?? 1100);
  const wpx = Math.min(960, (sc.title || "").length * size * 0.6);
  return (
    <AbsoluteFill style={{ overflow: "hidden", background: INK }}>
      <Img src={staticFile(sc.img)} style={{ ...full, transform: `scale(${1.03 + 0.03 * q})` }} />
      <AbsoluteFill style={{ background: "linear-gradient(rgba(12,18,22,.6), rgba(12,18,22,0) 50%, rgba(12,18,22,.4))" }} />
      <Title t={t} at={sc.titleAt} text={sc.title || ""} x={2 * cx - 1080} y={y} size={size} />
      <div style={{ position: "absolute", left: cx - wpx / 2, top: y + size * 0.44, width: wpx * st, height: Math.max(16, size * 0.085), background: CORAL, transform: "rotate(-3deg)", transformOrigin: "0 50%" }} />
      {sc.cut && <Img src={staticFile(sc.cut)} style={{ ...full, transformOrigin: "50% 100%", transform: `scale(${1.035 + 0.08 * q})` }} />}
      {sc.plate && <Plate t={t} at={sc.plateAt + 0.15} text={sc.plate} cx={cx} y={y + size * 0.95 + 14} size={top ? 104 : 84} rot={-3} />}
      <SCap {...c} />
    </AbsoluteFill>
  );
};

// course line with the previous scene pinned to it
const RC: R = { x: 400, y: 440, w: 460, h: 600, r: 34, rot: 3 };
const Route: React.FC<Ctx> = (c) => {
  const { t, sc, i } = c, p = i ? prog(t, sc.s) : 1, a0 = sc.s + 0.05, done = (sc.steps || []).slice(0, 3), gap = 190, y0 = 320, now = 1130;
  const val = sc.value !== undefined ? `${sc.qual ? sc.qual + " " : ""}${sc.prefix || ""}${fmt(sc.value, sc.decimals || 0)}` : sc.title || "";
  const grow = out((t - sc.titleAt) / 0.6), vs = Math.min(190, 760 / Math.max(1, (val.length + (sc.unit || "").length * 0.45) * 0.6));
  return (
    <AbsoluteFill>
      <Paper />
      <svg width={W} height={H} style={{ position: "absolute" }}>
        <line x1={170} x2={170} y1={y0} y2={mx(y0, now - 36, ease((t - a0) / 0.5))} stroke={TEAL_DEEP} strokeWidth={12} />
        <line x1={170} x2={170} y1={now + 40} y2={mx(now + 40, H + 60, ease((t - sc.titleAt) / 0.9))} stroke={INK} strokeWidth={9} strokeDasharray="4 30" strokeLinecap="round" />
        {done.map((s, k) => { const y = y0 + k * gap, a = a0 + 0.15 + k * 0.14; return (
          <g key={k} opacity={cl((t - a) / 0.2)}><circle cx={170} cy={y} r={34 * back((t - a) / 0.4)} fill={TEAL} /><path d={`M154 ${y} l11 12 l21 -24`} fill="none" stroke={INK} strokeWidth={8} strokeLinecap="round" /><text x={228} y={y + 19} fontFamily={SANS} fontWeight={900} fontSize={Math.min(56, 1500 / Math.max(6, s.length) / 3)} letterSpacing={-2} fill={INK}>{s}</text></g>); })}
        <circle cx={170} cy={now} r={36 * back((t - a0 - 0.5) / 0.4)} fill={CREAM} stroke={INK} strokeWidth={8} />
      </svg>
      {i > 0 && <Card r={lerpR(FULL, RC, p)} focus={0.4} shadow={p} blur={blurAt(t, sc.s, 3)}><Scene all={c.all} i={i - 1} t={sc.s - 0.1} depth={c.depth + 1} /></Card>}
      <div style={{ position: "absolute", left: 232, top: 1090, opacity: cl(grow * 1.5), transform: `translateX(${(1 - grow) * 90}px)`, fontFamily: SANS, fontWeight: 900, color: INK, fontSize: vs, letterSpacing: -vs * 0.05, lineHeight: 1, whiteSpace: "nowrap" }}>{val}{sc.unit && <span style={{ fontSize: vs * 0.45, letterSpacing: -2 }}> {sc.unit}</span>}</div>
      {sc.plate && <Plate t={t} at={sc.plateAt} text={sc.plate} x={234} y={1100 + vs} size={88} />}
      {c.depth === 0 && <Cap t={t} words={sc.words} y={1500} color={INK} />}
    </AbsoluteFill>
  );
};

// globe: the previous scene drops into the pin, then the camera flies
const land = (feature as any)(world, (world as any).objects.countries);
const PIN = { x: 540, y: 960 };
const _iso: Record<string, boolean> = {};
const isolated = (to: [number, number]) => {
  const k = to.join(); if (k in _iso) return _iso[k];
  const pr = geoOrthographic().scale(2300).translate([PIN.x, PIN.y]).rotate([-to[0], -to[1]]).clipAngle(90).clipExtent([[0, 0], [W, H]]);
  return (_iso[k] = Math.abs(geoPath(pr).area(land)) < 0.06 * W * H);
};
const PINR: R = { x: PIN.x - 24, y: PIN.y - 24, w: 48, h: 48, r: 24 };
const Globe: React.FC<Ctx> = (c) => {
  const { t, sc, i, all } = c;
  let prev: FlowScene | undefined; for (let k = i - 1; k >= 0; k--) if (all[k].type === "map") { prev = all[k]; break; }
  const to: [number, number] = [sc.lon || 0, sc.lat || 0], from: [number, number] = prev ? [prev.lon!, prev.lat!] : [to[0] - 38, to[1] * 0.45];
  const start = sc.s - LEAD + (i ? 0.35 : 0), fly = ease((t - start) / Math.min(1.5, Math.max(0.9, sc.titleAt - start + 0.3)));
  const gi = geoInterpolate(from, to), cc = gi(fly), hop = prev ? Math.sin(Math.PI * fly) : 1 - fly;
  const end = isolated(to) ? 780 : 2300; // a small island alone in the sea: stay further out so the nearest coast is in the picture
  const scale = Math.exp(mx(Math.log(end), Math.log(Math.min(600, end * 0.7)), hop)) * (1 + 0.12 * out((t - start - 1) / 3));
  const proj = geoOrthographic().scale(scale).translate([PIN.x, PIN.y]).rotate([-cc[0], -cc[1]]).clipAngle(90).clipExtent([[-60, -60], [W + 60, H + 60]]);
  const path = geoPath(proj), pin = back((t - sc.titleAt + 0.15) / 0.4), hot = land.features.filter((f: any) => f.id === sc.countryId);
  const arc: any = { type: "LineString", coordinates: Array.from({ length: 40 }, (_, k) => gi((k / 39) * fly)) }, pk = prev && proj(from), ring = (t * 1.3) % 1;
  return (
    <AbsoluteFill>
      <Paper />
      <svg width={W} height={H} style={{ position: "absolute" }}>
        <circle cx={PIN.x} cy={PIN.y} r={scale} fill="#cfdcd8" />
        <path d={path(land) || ""} fill="#fbf7ef" stroke="#b9b3a4" strokeWidth={1.6} />
        {hot.map((f: any, k: number) => <path key={k} d={path(f) || ""} fill={CORAL} opacity={cl((t - Math.min(sc.plateAt, sc.titleAt + 0.6)) / 0.3)} />)}
        {prev && fly > 0.01 && <path d={path(arc) || ""} fill="none" stroke={INK} strokeWidth={8} strokeDasharray="4 20" strokeLinecap="round" />}
        {pk && fly < 0.85 && <g transform={`translate(${pk[0]} ${pk[1]})`}><circle r={22} fill={INK} /><circle r={9} fill={CREAM} /></g>}
        {(t > sc.titleAt - 0.15 || prev) && <g transform={`translate(${PIN.x} ${PIN.y}) scale(${prev ? 1 : pin})`}><circle r={mx(40, 90, ring)} fill="none" stroke={INK} strokeWidth={5} opacity={1 - ring} /><circle r={26} fill={INK} /><circle r={10} fill={CREAM} /></g>}
      </svg>
      <Title t={t} at={sc.titleAt} text={sc.place || ""} y={360} size={fit(sc.place || "", 210)} color={INK} />
      {sc.country && sc.country !== sc.place && <Plate t={t} at={sc.plateAt} text={sc.country} cx={540} y={360 + fit(sc.place || "", 210) + 14} size={88} bg={TEAL} />}
      {i > 0 && t < sc.s - LEAD + 0.62 && <Card r={lerpR(FULL, PINR, io((t - sc.s + LEAD) / 0.6))} shadow={0.6}><Scene all={all} i={i - 1} t={Math.min(t, sc.s)} depth={c.depth + 1} /></Card>}
      {c.depth === 0 && <Cap t={t} words={sc.words} color={INK} />}
    </AbsoluteFill>
  );
};

const CA: R = { x: 56, y: 330, w: 456, h: 610, r: 34, rot: -5 }, CB: R = { x: 568, y: 330, w: 456, h: 610, r: 34, rot: 5 };
const Compare: React.FC<Ctx> = (c) => {
  const { t, sc, i, all } = c, p = prog(t, sc.s), q = ease((t - sc.s) / 6), pa = back((t - sc.s - 0.05) / 0.55), l = Math.min(sc.left ?? 0, i - 1);
  return (
    <AbsoluteFill>
      <Room sc={sc} z={1 + 0.05 * q} />
      <Card r={{ ...CA, y: CA.y + (1 - pa) * 700 }} focus={0.4}><Scene all={all} i={l} t={all[l].e - 0.35} depth={c.depth + 1} /></Card>
      <Card r={lerpR(FULL, CB, p)} focus={0.4} blur={blurAt(t, sc.s, 3)}><Scene all={all} i={i - 1} t={sc.s - 0.05} depth={c.depth + 1} /></Card>
      <Plate t={t} at={sc.leftAt!} text={sc.leftTag || ""} cx={284} y={258} size={Math.min(62, 900 / Math.max(8, (sc.leftTag || "").length))} bg={TEAL} rot={-4} />
      <Plate t={t} at={sc.rightAt!} text={sc.rightTag || ""} cx={796} y={258} size={Math.min(62, 900 / Math.max(8, (sc.rightTag || "").length))} rot={3} />
      <Presenter t={t} sc={sc} style={{ transformOrigin: "50% 100%", transform: `translateY(${mx(1500, 330, out((t - sc.s + 0.05) / 0.8))}px) scale(${1.06 + 0.04 * q})` }} />
      <SCap {...c} y={1540} />
    </AbsoluteFill>
  );
};
const Split: React.FC<Ctx & { open?: number }> = (c) => {
  const { t, sc, i, all } = c, o = c.open || 0, two = sc.splitAt !== undefined && sc.splitAt > sc.s + 0.5; // two = the first picture is full screen until its half of the sentence is over
  const p = i ? prog(t, sc.s) : 1, p2 = two ? prog(t, sc.splitAt! + 0.2) : 1, q = ease((t - sc.s) / 5), h = H / 2 - 5;
  const half = (k: number, top: boolean) => { const src = { img: (top ? sc.topImg : sc.botImg) || all[k].img }, y0 = -((top ? sc.topY : sc.bottomY) ?? 400); return (
    <div style={{ position: "absolute", left: 0, top: top ? 0 : H / 2 + 5, width: W, height: top ? mx(H, h, p2) : h, overflow: "hidden", transform: `translateY(${top ? -((1 - p) + o) * (mx(H, h, p2) + 40) : (Math.max(two ? 0 : 1 - p, 1 - p2) + o) * (h + 40)}px)` }}>
      <Img src={staticFile(src.img)} style={{ position: "absolute", left: 0, top: top ? y0 * p2 : y0, width: W, height: H, objectFit: "cover", transform: `scale(${1.03 + 0.05 * q})` }} />
      <AbsoluteFill style={{ background: "linear-gradient(rgba(12,18,22,.08) 40%, rgba(12,18,22,.62))" }} />
    </div>); };
  const A = sc.topTitle || "", B = sc.bottomTitle || "", ya = mx(1130, 560, p2);
  const X = (s: string, y: number, at: number) => { const z = fit(s, 150, 900); return <div style={{ position: "absolute", left: 60, top: y + z * 0.44, width: Math.min(930, s.length * z * 0.56 + 20) * out((t - at - 0.35) / 0.35), height: Math.max(14, z * 0.1), background: CORAL, transform: "rotate(-3deg)", transformOrigin: "0 50%" }} />; };
  const live = c.depth === 0 && o < 0.05 && p > 0.9 && sc.words.length > 0 && t < sc.words[sc.words.length - 1][2] + 0.35;
  return (
    <AbsoluteFill>
      {half(sc.top ?? i, true)}{half(sc.bottom ?? i, false)}
      <div style={{ transform: `translateY(${-o * 1100}px)` }}><Title t={t} at={sc.topAt!} text={A} x={70} y={ya} size={fit(A, 150, 900)} align="left" />{sc.topNot && X(A, ya, sc.topAt!)}<Plate t={t} at={sc.topPlateAt!} text={sc.topPlate || ""} x={74} y={ya + fit(A, 150, 900) + 14} size={92} bg={TEAL} /></div>
      <div style={{ transform: `translateY(${o * 1100}px)` }}><Title t={t} at={sc.bottomAt!} text={B} x={70} y={1400} size={fit(B, 150, 900)} align="left" />{sc.bottomNot && X(B, 1400, sc.bottomAt!)}<Plate t={t} at={sc.bottomPlateAt!} text={sc.bottomPlate || ""} x={74} y={1400 + fit(B, 150, 900) + 14} size={92} /></div>
      {live && p2 < 0.1 && <Cap t={t} words={sc.words} />}
      {live && p2 > 0.9 && <><div style={{ position: "absolute", left: 60, right: 60, top: H / 2 - 52, height: 104, borderRadius: 52, background: CREAM }} /><Cap t={t} words={sc.words} y={H / 2 - 31} color={INK} size={50} /></>}
    </AbsoluteFill>
  );
};
const List: React.FC<Ctx> = (c) => {
  const { t, sc } = c, q = ease((t - sc.s) / 6), items = (sc.items || []).slice(0, 3), act = items.filter((r) => t >= r.at).length - 1, st = stand(sc, 290 + items.length * 192 - 6, 640, 0.94);
  return (
    <AbsoluteFill>
      <Room sc={sc} z={1.05 + 0.06 * q} />
      {items.map((r, k) => { const p = back((t - r.at + 0.08) / 0.5), on = k === act; return t < r.at - 0.08 ? null : (
        <div key={k} style={{ position: "absolute", left: 70, top: 290 + k * 192, width: 940, height: 168, borderRadius: 30, background: on ? CREAM : "rgba(249,246,241,.66)", display: "flex", alignItems: "center", transform: `translateX(${(1 - p) * (k % 2 ? 900 : -900)}px) scale(${on ? 1.02 : 1})`, boxShadow: "0 18px 50px rgba(0,0,0,.28)" }}>
          <div style={{ width: 168, height: 168, flexShrink: 0, borderRadius: 30, background: on ? CORAL : INK, color: on ? INK : "#fff", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: SERIF, fontStyle: "italic", fontWeight: 600, fontSize: 116 }}>{k + 1}</div>
          <div style={{ marginLeft: 40, fontFamily: SANS, fontWeight: 900, fontSize: r.text.length > 24 ? 64 : Math.min(100, 720 / Math.max(1, r.text.length * 0.56)), lineHeight: 1.05, letterSpacing: r.text.length > 24 ? -2.5 : -4, color: INK, whiteSpace: r.text.length > 24 ? "normal" : "nowrap", width: 720 }}>{r.text}</div>
        </div>); })}
      <Presenter t={t} sc={sc} style={tf(st.a, st.s * (1 + 0.02 * q))} />
      <SCap {...c} y={1540} />
    </AbsoluteFill>
  );
};
// presenter close-up with the words above the head; for part of the line the shot's own picture takes over and the presenter becomes a circle
const PIP0: R = { x: 700, y: 1080, w: 310, h: 310, r: 155 };
const Talk: React.FC<Ctx & { close?: boolean }> = (c) => {
  const { t, sc, close } = c, PIP = { ...PIP0, y: sc.pipY ?? PIP0.y }, q = ease((t - sc.s + LEAD) / (sc.e - sc.s + 1)), title = close ? "triathlon" : sc.title || "", ts = fit(title, 240);
  const st = stand(sc, title ? 320 + ts * (close ? 0.95 : 0.84) + (close ? 90 : 0) : 330, 800, 1.14), k = sc.pipFrom ? io((t - sc.pipFrom + 0.2) / 0.5) : sc.pipTo ? 1 - io((t - sc.pipTo + 0.1) / 0.5) : 0;
  const s2 = 900 / st.h, a2 = 192 - s2 * (st.mid - 768), z = fit(sc.plate || "", 200);
  return (
    <AbsoluteFill>
      <Room sc={sc} z={1.02 + 0.06 * q} />
      {k > 0.01 && <AbsoluteFill style={{ opacity: cl(k * 1.4), overflow: "hidden" }}><Img src={staticFile(sc.img)} style={{ ...full, transform: `scale(${1.16 - 0.1 * k + 0.05 * q})` }} /><AbsoluteFill style={{ background: "linear-gradient(rgba(12,18,22,.5), rgba(12,18,22,0) 45%, rgba(12,18,22,.5))" }} /></AbsoluteFill>}
      <div style={{ opacity: 1 - cl(k * 2.5) }}><Title t={t} at={sc.titleAt} text={title} y={320} size={ts} /></div>
      {close && sc.title && k > 0.02 && <div style={{ opacity: cl(k * 2 - 1) }}><Title t={t} at={sc.s + 0.15} text={sc.title} y={320} size={fit(sc.title, 210)} /></div>}
      {k > 0.02 && <div style={{ position: "absolute", left: PIP.x - 9, top: PIP.y - 9, width: PIP.w + 18, height: PIP.h + 18, borderRadius: 200, background: CORAL, opacity: cl((k - 0.75) * 4) }} />}
      <Card r={lerpR(FULL, PIP, k)} shadow={k * 0.6}>
        {k > 0.02 && <AbsoluteFill style={{ background: TEAL, opacity: cl((k - 0.3) * 2) }} />}
        <Presenter t={t} sc={sc} style={tf(mx(st.a, a2, k), mx(st.s * (1 + 0.03 * q), s2, k))} />
      </Card>
      {close ? <Plate t={t} at={sc.titleAt + 0.35} text=".mx" x={735} y={320 + ts * 0.9} size={130} rot={-3} />
        : sc.hook ? <>
          <div style={{ opacity: 1 - cl(k * 2.5) }}><Plate t={t} at={sc.plateAt} text={sc.plate || ""} cx={540} y={Math.min(1350, Math.max(1290, st.chinY + 36))} size={110} /></div>
          {k > 0.4 && <div style={{ opacity: cl((k - 0.4) * 2.5) }}><Title t={9} at={0} text={title} y={sc.low ? 800 : 320} size={fit(title, 170)} /><Plate t={9} at={0} text={sc.plate || ""} cx={540} y={(sc.low ? 800 : 320) + fit(title, 170) + 10} size={110} /></div>}
        </>
        : sc.pipFrom && t > sc.pipFrom - 0.1 ? <Plate t={t} at={Math.max(sc.plateAt, sc.pipFrom + 0.1)} text={sc.plate || ""} cx={540} y={sc.low ? 860 : 330} size={Math.min(130, z)} />
        : sc.pipFrom ? null : <Plate t={t} at={sc.plateAt} text={sc.plate || ""} cx={540} y={Math.min(1350, Math.max(1290, st.chinY + 36))} size={96} />}
      {!(close && t > sc.titleAt - 0.05) && <SCap {...c} y={mx(Math.min(1590, Math.max(1500, st.chinY + 45)), 1500, k)} />}
    </AbsoluteFill>
  );
};
const TH: R = { x: 452, y: 520, w: 520, h: 700, r: 40 };
const Chat: React.FC<Ctx> = (c) => {
  const { t, sc, i, all } = c, p = i ? prog(t, sc.s) : 1, sent = sc.sendAt!, r1 = sc.replyAt!, msg = sc.message || "", n = Math.floor(cl((t - sc.s - 0.4) / Math.max(0.5, sent - sc.s - 0.6)) * msg.length);
  const bub = (txt: string, mine: boolean, y: number, k: number) => <div style={{ position: "absolute", top: y, maxWidth: 800, ...(mine ? { right: 108 } : { left: 108 }), transform: `scale(${k})`, transformOrigin: mine ? "100% 0" : "0 0", background: mine ? TEAL : "#fff", color: INK, borderRadius: 44, padding: "28px 42px", fontFamily: SANS, fontWeight: 500, fontSize: Math.min(48, 1250 / Math.max(20, txt.length)), letterSpacing: -1, whiteSpace: "nowrap" }}>{txt}</div>;
  return (
    <AbsoluteFill>
      <Paper />
      <div style={{ position: "absolute", left: 60, right: 60, top: 300, height: 1330, borderRadius: 60, background: "#E9E4DC", boxShadow: "0 30px 80px rgba(30,43,47,.22)", overflow: "hidden" }}>
        <div style={{ height: 160, background: CREAM, display: "flex", alignItems: "center", paddingLeft: 48, fontFamily: SANS, fontWeight: 900, fontSize: 52, letterSpacing: -2, color: INK }}><div style={{ width: 92, height: 92, borderRadius: 46, background: CORAL, color: INK, display: "flex", alignItems: "center", justifyContent: "center", marginRight: 28, fontFamily: SERIF, fontStyle: "italic", fontSize: 58 }}>T</div>training buddy</div>
      </div>
      {t > sent && bub(msg, true, 1250, out((t - sent) / 0.4))}
      {sc.reply && t > r1 && bub(t < r1 + 0.45 ? "• • •" : sc.reply, false, 1390, out((t - r1) / 0.3))}
      <div style={{ position: "absolute", left: 108, right: 108, top: 1512, height: 92, borderRadius: 46, background: "#fff", fontFamily: SANS, fontWeight: 500, fontSize: 42, lineHeight: "92px", paddingLeft: 40, color: INK, overflow: "hidden", whiteSpace: "nowrap" }}>{t < sent ? msg.slice(0, n) : ""}{t < sent && (t * 2.5) % 1 < 0.6 ? "|" : ""}</div>
      {i > 0 && <Card r={lerpR(FULL, TH, p)} shadow={p * 0.6} blur={blurAt(t, sc.s, 3)}><Scene all={all} i={i - 1} t={sc.s - 0.05} depth={c.depth + 1} /></Card>}
      {c.depth === 0 && <Cap t={t} words={sc.words} y={205} color={INK} size={50} />}
    </AbsoluteFill>
  );
};

const Scene: React.FC<{ all: FlowScene[]; i: number; t: number; depth: number }> = (p) => {
  const sc = p.all[p.i], z = sc.type === "photo" ? 1 : look(p.t, 1, sc.looks);
  return z === 1 ? <Scene0 {...p} /> : <AbsoluteFill style={{ transformOrigin: "50% 45%", transform: `scale(${z})` }}><Scene0 {...p} /></AbsoluteFill>;
};
const Scene0: React.FC<{ all: FlowScene[]; i: number; t: number; depth: number }> = ({ all, i, t, depth }) => {
  const sc = all[i], c = { all, i, t, depth, sc };
  if (depth > 2) return <Img src={staticFile(sc.img)} style={full} />;
  switch (sc.type) {
    case "number": return <BigNumber {...c} />;
    case "strike": return <Strike {...c} />;
    case "route": return <Route {...c} />;
    case "map": return <Globe {...c} />;
    case "compare": return <Compare {...c} />;
    case "split": return <Split {...c} />;
    case "list": return <List {...c} />;
    case "talk": return <Talk {...c} />;
    case "close": return <Talk {...c} close />;
    case "chat": return <Chat {...c} />;
    default: return <Photo {...c} />;
  }
};
const SLOT = new Set(["route", "map", "compare", "chat"]); // these swallow the previous scene themselves

export const FlowStory: React.FC<FlowProps> = (p) => {
  const t = useCurrentFrame() / 30, all = p.scenes;
  let i = 0; while (i + 1 < all.length && t >= all[i + 1].s - LEAD) i++;
  const sc = all[i], k = i ? prog(t, sc.s) : 1, prev = i ? all[i - 1] : undefined;
  const A = (n: number, tt = t) => <Scene all={all} i={n} t={tt} depth={0} />;
  let body: React.ReactNode;
  if (!prev || SLOT.has(sc.type) || k >= 1) body = A(i);
  else if (sc.type === "split") body = <>{A(i - 1)}{A(i)}</>;
  else if (prev.type === "split") body = <>{A(i)}<Split all={all} i={i - 1} sc={prev} t={t} depth={0} open={k} /></>;
  else if (prev.type === "map") body = <>{A(i - 1)}<Card r={lerpR(PINR, FULL, k)} shadow={0.6} blur={blurAt(t, sc.s, 2)}>{A(i)}</Card></>;
  else if (prev.type === "chat") body = <>{A(i - 1)}<Card r={lerpR(TH, FULL, k)} shadow={0.6} blur={blurAt(t, sc.s, 2)}>{A(i)}</Card></>;
  else if (prev.type === "route" || i % 3 === 0) { // whip pan: up, or sideways
    const up = prev.type === "route", d = up ? H : W, tr = (v: number) => (up ? `translateY(${v}px)` : `translateX(${v}px)`);
    body = <AbsoluteFill style={{ filter: blurAt(t, sc.s, 6) }}><AbsoluteFill style={{ transform: tr(-k * d) }}>{A(i - 1)}</AbsoluteFill><AbsoluteFill style={{ transform: tr((1 - k) * d) }}>{A(i)}</AbsoluteFill></AbsoluteFill>;
  } else if (i % 3 === 1) // push through: the old shot rushes past the camera
    body = <>{A(i)}<AbsoluteFill style={{ transform: `scale(${1 + k * 1.6})`, opacity: 1 - ease((k - 0.25) / 0.6), filter: blurAt(t, sc.s, 5) }}>{A(i - 1)}</AbsoluteFill></>;
  else // the old shot is a card that is pulled away, the new one is already behind it
    body = <><AbsoluteFill style={{ transform: `scale(${mx(1.18, 1, k)})` }}>{A(i)}</AbsoluteFill><Card r={lerpR(FULL, { x: -620, y: 420, w: 520, h: 924, r: 60, rot: -16 }, k)} blur={blurAt(t, sc.s, 3)}>{A(i - 1)}</Card></>;
  return (
    <AbsoluteFill style={{ background: CREAM, overflow: "hidden" }}>
      {body}
      <Audio src={staticFile(p.vo)} />
      {p.bed ? <Audio src={staticFile(p.bed)} volume={0.3} /> : null}
    </AbsoluteFill>
  );
};

// Instagram cover: the opening picture with the full hook, inside the 3:4 area the profile grid shows (y 240 to 1680)
export type CoverProps = { scene: FlowScene; line1: string; line2: string; band: "top" | "low" };
export const FlowCover: React.FC<CoverProps> = ({ scene, line1, line2, band }) => {
  const a = fit(line1, 210, 960), b = Math.min(170, 900 / Math.max(1, line2.length * 0.5 + 0.6)), y = band === "top" ? 300 : 1610 - a - b * 1.3;
  return (
    <AbsoluteFill style={{ background: CREAM, overflow: "hidden" }}>
      <Scene all={[{ ...scene, band }]} i={0} t={scene.type === "talk" ? 0.9 : 0.5} depth={0} />
      <AbsoluteFill style={{ background: band === "top" ? "linear-gradient(rgba(12,18,22,.25) 25%, rgba(12,18,22,0) 45%)" : "linear-gradient(rgba(12,18,22,0) 55%, rgba(12,18,22,.3) 75%)" }} />
      <Title t={9} at={0} text={line1} y={y} size={a} />
      {line2 && <Plate t={9} at={0} text={line2} cx={540} y={y + a + 14} size={b} />}
    </AbsoluteFill>
  );
};
