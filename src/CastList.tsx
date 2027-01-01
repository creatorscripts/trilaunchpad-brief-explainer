import { BRAND } from "./brand";
import React from "react";
import {
  AbsoluteFill,
  Easing,
  Audio,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import "@fontsource/inter/800.css";
import "@fontsource/inter/900.css";

// Cartoon cast-list reel ("8 Triathletes in Every ...").
// One animated clip per scene; a numbered label on top, a subtitle at the bottom,
// one voice track per language. Scene 0 is the silent cover with the hook title.

export type CastScene = {
  clip: string; // file in public/ (clip-0.mp4 …)
  label: string; // top label, e.g. "1. THE TOWEL TERRITORY CLAIMER" ("" = none)
  sub: string; // bottom subtitle = the spoken line ("" = none)
  words?: [string, number, number][]; // spoken words with start/end in voice seconds (from the ElevenLabs timestamps)
};
export type CastListProps = {
  lang: string;
  title: string; // cover hook title
  subline: string; // cover subline
  scenes: CastScene[]; // scenes[0] is the cover
  vo: string; // voice file in public/
  coverSec: number; // length of the silent cover
  cuts: number[]; // voice-time seconds where scenes[2..] begin (length = scenes.length - 2)
  voSec: number; // voice length incl. tail
  clipSec: number; // native clip length (Luma 5 s)
  bed?: string;
  captions?: "chunks"; // "chunks" = 1-4 words at a time in a box, on the voice (single-character episodes)
  motion?: "classic" | "shotcraft"; // "shotcraft" = test motion pack (ShotCraft recipes, Apache-2.0, re-implemented)
};

const FPS = 30;
const XF = 8;
const SANS = "Inter, Helvetica, Arial, sans-serif";

export const castTimeline = (p: CastListProps) => {
  const cover = Math.round(p.coverSec * FPS);
  const total = cover + Math.round(p.voSec * FPS);
  // scene 1 starts with the voice; later scenes start at their voice cuts
  const starts = [0, cover, ...p.cuts.map((c) => cover + Math.round(c * FPS) - XF / 2)];
  const scenes = p.scenes.map((s, i) => {
    const end = i < p.scenes.length - 1 ? starts[i + 1] + XF : total;
    return { ...s, from: starts[i], len: Math.max(end - starts[i], FPS) };
  });
  return { total, cover, scenes };
};

const outline = (px: number) =>
  `${px}px ${px}px 0 #000, -${px}px ${px}px 0 #000, ${px}px -${px}px 0 #000, -${px}px -${px}px 0 #000, 0 ${px * 2}px ${px * 3}px rgba(0,0,0,.45)`;

const Clip: React.FC<{ src: string; len: number; clipSec: number; whip?: { in: boolean; out: boolean } }> = ({ src, len, clipSec, whip }) => {
  const frame = useCurrentFrame();
  // stretch or squeeze the clip to fill the scene, within limits that still look natural
  const rate = Math.min(1.35, Math.max(0.6, (clipSec * FPS) / len));
  const fade = interpolate(frame, [0, XF, len - XF, len], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  let style: React.CSSProperties = { opacity: fade };
  if (whip) {
    // ShotCraft "whip-pan, hard brake": fast blurred travel, then a long soft settle.
    const pIn = whip.in ? Easing.out(Easing.exp)(Math.min(1, frame / XF)) : 1;
    const pOut = whip.out ? Easing.in(Easing.cubic)(Math.max(0, (frame - (len - XF)) / XF)) : 0;
    const x = (1 - pIn) * 100 - pOut * 100;
    const blur = (1 - pIn) * 28 + pOut * 28;
    style = { transform: `translateX(${x}%)`, filter: blur > 0.5 ? `blur(${blur}px)` : undefined };
  }
  return (
    <AbsoluteFill style={style}>
      <OffthreadVideo
        src={staticFile(src)}
        muted
        playbackRate={rate}
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
      />
    </AbsoluteFill>
  );
};

const Label: React.FC<{ text: string }> = ({ text }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (!text) return null;
  const s = spring({ frame: frame - 4, fps, config: { damping: 14 } });
  return (
    <div
      style={{
        position: "absolute",
        top: 250,
        left: 60,
        right: 60,
        textAlign: "center",
        transform: `scale(${0.8 + 0.2 * s})`,
        opacity: s,
      }}
    >
      <span
        style={{
          fontFamily: SANS,
          fontWeight: 900,
          fontSize: text.length > 30 ? 52 : 60,
          letterSpacing: 1,
          lineHeight: 1.15,
          color: BRAND.TEAL,
          textShadow: outline(4),
        }}
      >
        {text}
      </span>
    </div>
  );
};

const Subtitle: React.FC<{ text: string; len: number }> = ({ text, len }) => {
  const frame = useCurrentFrame();
  if (!text) return null;
  const o = interpolate(frame, [XF, XF + 6, len - XF - 4, len - XF], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <div
      style={{
        position: "absolute",
        bottom: 470,
        left: 90,
        right: 90,
        textAlign: "center",
        opacity: o,
        fontFamily: SANS,
        fontWeight: 800,
        fontSize: 50,
        lineHeight: 1.25,
        color: "#fff",
        textShadow: outline(3),
      }}
    >
      {text}
    </div>
  );
};

const Cover: React.FC<{ title: string; subline: string }> = ({ title, subline }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const s = spring({ frame, fps, config: { damping: 12 } });
  return (
    <div style={{ position: "absolute", top: 210, left: 50, right: 50, textAlign: "center" }}>
      <div
        style={{
          fontFamily: SANS,
          fontWeight: 900,
          fontSize: title.length > 40 ? 88 : 100,
          lineHeight: 1.02,
          color: "#fff",
          textTransform: "uppercase",
          textShadow: outline(6),
          transform: `scale(${0.85 + 0.15 * s})`,
        }}
      >
        {title}
      </div>
      <div
        style={{
          marginTop: 22,
          fontFamily: SANS,
          fontWeight: 800,
          fontSize: 54,
          color: BRAND.TEAL,
          textShadow: outline(4),
          opacity: interpolate(frame, [6, 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
        }}
      >
        {subline}
      </div>
    </div>
  );
};

// ---------- ShotCraft motion pack (test) ----------
// Recipes re-implemented from video-shotcraft (Apache-2.0): blur-slide (titles/labels),
// letter-drop-physics (closing question), karaoke-fill-sync (subtitles), whip-pan transitions.

const wordP = (frame: number, start: number, dur: number) =>
  Easing.out(Easing.poly(5))(Math.min(1, Math.max(0, (frame - start) / dur)));

const BlurWords: React.FC<{ text: string; start: number; stagger: number; dur: number; dy: number; blur: number; style: React.CSSProperties }> = ({ text, start, stagger, dur, dy, blur, style }) => {
  const frame = useCurrentFrame();
  return (
    <span style={{ ...style, display: "inline-flex", flexWrap: "wrap", justifyContent: "center", columnGap: "0.28em" }}>
      {text.split(" ").map((w, i) => {
        const p = wordP(frame, start + i * stagger, dur);
        return (
          <span key={i} style={{ display: "inline-block", opacity: p, transform: `translateY(${(1 - p) * dy}px)`, filter: p < 0.99 ? `blur(${(1 - p) * blur}px)` : undefined }}>
            {w}
          </span>
        );
      })}
    </span>
  );
};

const LabelSC: React.FC<{ text: string; top?: number }> = ({ text, top = 250 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (!text) return null;
  const m = text.match(/^(\d+\.)\s+(.*)$/);
  const num = m ? m[1] : "";
  const name = m ? m[2] : text;
  const size = name.length > 30 ? 52 : 60;
  const base: React.CSSProperties = { fontFamily: SANS, fontWeight: 900, letterSpacing: 1, lineHeight: 1.15, color: BRAND.TEAL, textShadow: outline(4) };
  if (!num) {
    // closing question: letter-drop-physics (letters fall, bounce, land crooked, then stand up together)
    const chars = [...name];
    const n = chars.length;
    const settle = interpolate(frame, [44, 50], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
    return (
      <div style={{ position: "absolute", top, left: 40, right: 40, textAlign: "center" }}>
        <span style={{ ...base, fontSize: 76 }}>
          {chars.map((c, i) => {
            const t0 = 3 + 24 * (1 - Math.pow(1 - i / Math.max(1, n - 1), 1.5));
            const t = frame - t0;
            let y = -700;
            if (t >= 0 && t < 10) y = -700 + 700 * (t / 10) ** 2;
            else if (t >= 10) { const u = Math.min(1, (t - 10) / 8); y = -60 * 4 * u * (1 - u) * Math.exp(-(t - 10) / 12); }
            const seed = Math.sin((i + 1) * 12.9898) * 43758.5453;
            const rot = t >= 10 ? (seed - Math.floor(seed) - 0.5) * 12 * settle : 0;
            return (
              <span key={i} style={{ display: "inline-block", whiteSpace: "pre", opacity: t >= 0 ? 1 : 0, transform: `translateY(${y}px) rotate(${rot}deg) scale(${1 + 0.06 * settle * (frame > 44 ? 1 : 0)})` }}>
                {c}
              </span>
            );
          })}
        </span>
      </div>
    );
  }
  // number slams in with overshoot, then the name blur-slides in word by word
  const s = spring({ frame: frame - 2, fps, config: { damping: 9, stiffness: 180 } });
  return (
    <div style={{ position: "absolute", top: 230, left: 60, right: 60, textAlign: "center" }}>
      <div style={{ ...base, fontSize: 120, lineHeight: 1, transform: `scale(${0.3 + 0.7 * s})`, opacity: Math.min(1, s * 1.5) }}>{num.replace(".", "")}</div>
      <BlurWords text={name} start={6} stagger={3} dur={14} dy={34} blur={14} style={{ ...base, fontSize: size }} />
    </div>
  );
};

const NUMBERED = /^(\d+\.)\s+(.*)$/;

// Numbered name on one line, sitting right above the caption (since 2026-12-29).
// At the top of the frame it covered the characters' faces.
const LabelInline: React.FC<{ text: string }> = ({ text }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const m = text.match(NUMBERED);
  if (!m) return null;
  const s = spring({ frame: frame - 2, fps, config: { damping: 9, stiffness: 180 } });
  const base: React.CSSProperties = { fontFamily: SANS, fontWeight: 900, letterSpacing: 1, lineHeight: 1.12, color: BRAND.TEAL, textShadow: outline(4), fontSize: 58 };
  return (
    <div style={{ ...base, textAlign: "center", textWrap: "balance", marginBottom: 18 } as React.CSSProperties}>
      {m[0].split(" ").map((w, i) => {
        const p = i === 0 ? Math.min(1, Math.max(0, s * 1.5)) : wordP(frame, 3 + i * 3, 14);
        return (
          <React.Fragment key={i}>
          <span style={{ display: "inline-block", opacity: p, transform: i === 0 ? `scale(${0.3 + 0.7 * s})` : `translateY(${(1 - p) * 34}px)`, filter: i > 0 && p < 0.99 ? `blur(${(1 - p) * 14}px)` : undefined }}>
            {w}
          </span>{" "}
          </React.Fragment>
        );
      })}
    </div>
  );
};

const SubtitleSC: React.FC<{ text: string; len: number; label?: string }> = ({ text, len, label }) => {
  const frame = useCurrentFrame();
  if (!text) return null;
  // karaoke-fill-sync: words light up as they are spoken (timing spread by word length)
  const o = interpolate(frame, [XF, XF + 6, len - XF - 4, len - XF], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const words = text.split(" ");
  const total = words.reduce((a, w) => a + w.length + 1, 0);
  const t0 = XF / 2 + 2;
  const span = Math.max(FPS, len - XF - 14 - t0);
  let acc = 0;
  return (
    <div style={{ position: "absolute", bottom: 470, left: 60, right: 60, textAlign: "center" }}>
      {label ? <LabelInline text={label} /> : null}
      <div style={{ padding: "0 30px", opacity: o, fontFamily: SANS, fontWeight: 800, fontSize: 50, lineHeight: 1.25, textShadow: outline(3) }}>
      {words.map((w, i) => {
        const a = t0 + (acc / total) * span;
        acc += w.length + 1;
        const b = t0 + (acc / total) * span;
        const active = frame >= a && frame < b;
        const done = frame >= b;
        const pop = active ? 1 + 0.08 * Math.sin(Math.min(1, (frame - a) / 5) * Math.PI) : 1;
        return (
          <span key={i} style={{ display: "inline-block", marginRight: "0.28em", color: active ? BRAND.TEAL : "#fff", opacity: done || active ? 1 : 0.45, transform: `scale(${pop})` }}>
            {w}
          </span>
        );
      })}
      </div>
    </div>
  );
};

// ---------- Chunk captions (single-character "roast" episodes) ----------
// 1-4 words at a time, shown only when spoken, so the punch line cannot be read early.
// A sentence always ends its chunk; the box disappears in the pauses.

type Chunk = { text: string; s: number; e: number; end: boolean };

const estimateWords = (text: string, from: number, to: number): [string, number, number][] => {
  const words = text.split(/\s+/).filter(Boolean);
  const total = words.reduce((a, w) => a + w.length + 1, 0) || 1;
  let acc = 0;
  return words.map((w) => {
    const a = from + (acc / total) * (to - from);
    acc += w.length + 1;
    return [w, a, from + (acc / total) * (to - from)];
  });
};

export const buildChunks = (words: [string, number, number][]): Chunk[] => {
  const out: Chunk[] = [];
  let cur: [string, number, number][] = [];
  const flush = (end: boolean) => {
    if (cur.length) out.push({ text: cur.map((w) => w[0]).join(" "), s: cur[0][1], e: cur[cur.length - 1][2], end });
    cur = [];
  };
  for (const w of words) {
    if (cur.length && (cur.length >= 4 || [...cur.map((x) => x[0]), w[0]].join(" ").length > 20)) flush(false);
    cur.push(w);
    if (/[.!?…:;][”"’')]*$/.test(w[0])) flush(true);
    else if (/,$/.test(w[0]) && cur.length > 1) flush(false);
  }
  flush(true);
  return out;
};

const ChunkCaptions: React.FC<{ chunks: Chunk[]; startSec: number }> = ({ chunks, startSec }) => {
  const frame = useCurrentFrame();
  const t = startSec + frame / FPS;
  const LEAD = 0.05; // appear a hair before the word, never earlier
  let i = -1;
  for (let k = 0; k < chunks.length; k++) if (t >= chunks[k].s - LEAD) i = k;
  if (i < 0) return null;
  const c = chunks[i];
  if (t > c.e + (c.end ? 0.12 : 0.3)) return null;
  const p = Math.min(1, (t - (c.s - LEAD)) / 0.1);
  const size = c.text.length > 16 ? 66 : 78;
  return (
    <div style={{ position: "absolute", top: 1130, left: 50, right: 50, height: 150, display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div style={{ backgroundColor: BRAND.CORAL, color: BRAND.INK, borderRadius: 16, padding: "18px 32px 20px", fontFamily: SANS, fontWeight: 900, fontSize: size, lineHeight: 1.05, textTransform: "uppercase", whiteSpace: "nowrap", transform: `scale(${0.92 + 0.08 * Easing.out(Easing.cubic)(p)})` }}>
        {c.text}
      </div>
    </div>
  );
};

const CoverSC: React.FC<{ title: string; subline: string }> = ({ title, subline }) => {
  const base: React.CSSProperties = { fontFamily: SANS, textShadow: outline(6) };
  return (
    <div style={{ position: "absolute", top: 210, left: 50, right: 50, textAlign: "center" }}>
      <BlurWords text={title.toUpperCase()} start={0} stagger={3} dur={14} dy={60} blur={18} style={{ ...base, fontWeight: 900, fontSize: title.length > 40 ? 88 : 100, lineHeight: 1.02, color: "#fff" }} />
      <div style={{ marginTop: 22 }}>
        <BlurWords text={subline} start={14} stagger={2} dur={12} dy={24} blur={9} style={{ ...base, fontWeight: 800, fontSize: 54, color: BRAND.TEAL, textShadow: outline(4) }} />
      </div>
    </div>
  );
};

export const CastList: React.FC<CastListProps> = (p) => {
  const t = castTimeline(p);
  const sc = p.motion === "shotcraft";
  const chunked = p.captions === "chunks";
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {t.scenes.map((s, i) => (
        <Sequence key={i} from={s.from} durationInFrames={s.len}>
          <Clip src={s.clip} len={s.len} clipSec={p.clipSec} whip={sc ? { in: i > 0, out: i < t.scenes.length - 1 } : undefined} />
          {chunked && i > 0 ? (
            (() => {
              const startSec = (s.from - t.cover) / FPS; // voice time at the scene's first frame
              const from = i > 1 ? p.cuts[i - 2] : 0;
              const to = i - 1 < p.cuts.length ? p.cuts[i - 1] : p.voSec - 1.6;
              const chunks = buildChunks(s.words && s.words.length ? s.words : estimateWords(s.sub, from + 0.15, to - 0.15));
              // the closing question drops in below the caption, after the verdict (the first two sentences)
              const ends = chunks.filter((c) => c.end);
              const at = ends.length > 2 ? ends[1].e : from;
              return (
                <>
                  <ChunkCaptions chunks={chunks} startSec={startSec} />
                  {s.label ? (
                    <Sequence from={Math.max(0, Math.round((at - startSec) * FPS))} layout="none">
                      <LabelSC text={s.label} top={1330} />
                    </Sequence>
                  ) : null}
                </>
              );
            })()
          ) : sc ? (
            <>
              {i === 0 ? <CoverSC title={p.title} subline={p.subline} /> : s.sub && NUMBERED.test(s.label) ? null : <LabelSC text={s.label} />}
              {i > 0 && <SubtitleSC text={s.sub} len={s.len} label={NUMBERED.test(s.label) ? s.label : undefined} />}
            </>
          ) : (
            <>
              {i === 0 ? <Cover title={p.title} subline={p.subline} /> : <Label text={s.label} />}
              {i > 0 && <Subtitle text={s.sub} len={s.len} />}
            </>
          )}
        </Sequence>
      ))}
      <Sequence from={t.cover}>
        <Audio src={staticFile(p.vo)} />
      </Sequence>
      {p.bed ? <Audio src={staticFile(p.bed)} volume={0.16} /> : null}
    </AbsoluteFill>
  );
};
