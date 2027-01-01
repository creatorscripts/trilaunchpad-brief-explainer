// Reads the render payload (repository_dispatch client_payload or workflow_dispatch input),
// downloads the race card + voiceover into public/, writes props.json and exports env vars.
import fs from "node:fs";

// Read from the event file, not from env: GitHub prints every env value of a step in the public log.
const ev = process.env.GITHUB_EVENT_PATH ? JSON.parse(fs.readFileSync(process.env.GITHUB_EVENT_PATH, "utf8")) : {};
const raw = ev.client_payload && Object.keys(ev.client_payload).length ? ev.client_payload : ev.inputs?.payload || process.env.WD;
if (!raw) throw new Error("No payload: send client_payload or workflow input 'payload'");
let payload = typeof raw === "string" ? JSON.parse(raw) : raw;
if (typeof payload === "string") payload = JSON.parse(payload);
let props = payload.props;
if (typeof props === "string") props = JSON.parse(props);

const need = ["run_key", "vo_url", "card_url"];
for (const k of need) if (!payload[k]) throw new Error(`payload.${k} missing`);
const runKey = String(payload.run_key).replace(/[^a-z0-9-]/gi, "-").toLowerCase();

async function download(url, dest) {
  const r = await fetch(url, { redirect: "follow" });
  if (!r.ok) throw new Error(`Download failed ${r.status} for ${url}`);
  const buf = Buffer.from(await r.arrayBuffer());
  if (buf.length < 1000) throw new Error(`Downloaded file too small (${buf.length} B) from ${url}`);
  fs.writeFileSync(dest, buf);
  console.log(`saved ${dest} (${buf.length} B)`);
}

fs.mkdirSync("public", { recursive: true });
await download(payload.card_url, "public/card.png");
await download(payload.vo_url, "public/vo.mp3");

props.card = "card.png";
props.vo = "vo.mp3";
if (!Array.isArray(props.scenes) || props.cuts.length !== props.scenes.length - 1)
  throw new Error(`scenes/cuts mismatch: ${props.scenes?.length} scenes, ${props.cuts?.length} cuts`);
fs.writeFileSync("props.json", JSON.stringify(props, null, 2));
fs.writeFileSync("payload.json", JSON.stringify(payload, null, 2));

const frames = Math.round(props.totalSec * 30);
const cuts = props.cuts.map((c) => Math.round(c * 30)).join(",");
const env = [
  `RUN_KEY=${runKey}`,
  `FRAMES=${frames}`,
  `CUTS=${cuts}`,
  `CALLBACK=${payload.callback || ""}`,
  `LIPSYNC=${/^https:\/\/hook\.us1\.make\.com\/\w+$/.test(payload.lipsync || "") ? payload.lipsync : ""}`, // Make 5142457
  `FILE=${runKey}.mp4`,
].join("\n");
// Never print the Make addresses in public logs.
for (const u of [payload.callback, payload.lipsync]) if (u) console.log(`::add-mask::${u}`);
fs.appendFileSync(process.env.GITHUB_ENV, env + "\n");
console.log(env.split("\n").filter((l) => !/^(CALLBACK|LIPSYNC)=/.test(l)).join("\n"));
