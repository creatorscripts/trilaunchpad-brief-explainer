// prints the country id when lon/lat lies in (or within ~50 km of) the named country, else nothing
import fs from "node:fs";
import { geoContains } from "d3-geo";
import { feature } from "topojson-client";
const [, , lon, lat, name] = process.argv;
const w = JSON.parse(fs.readFileSync("node_modules/world-atlas/countries-50m.json", "utf8"));
const alias = { usa: "united states of america", "united states": "united states of america", us: "united states of america", uk: "united kingdom", england: "united kingdom", scotland: "united kingdom", wales: "united kingdom", "czech republic": "czechia", "south korea": "south korea", uae: "united arab emirates" };
const n = (s) => String(s || "").trim().toLowerCase(), want = alias[n(name)] || n(name), x = +lon, y = +lat;
const f = feature(w, w.objects.countries).features.find((c) => n(c.properties.name) === want);
if (f && Number.isFinite(x) && Number.isFinite(y))
  for (const [a, b] of [[0, 0], [0.4, 0], [-0.4, 0], [0, 0.4], [0, -0.4], [0.3, 0.3], [-0.3, 0.3], [0.3, -0.3], [-0.3, -0.3]])
    if (geoContains(f, [x + a, y + b])) { console.log(f.id); break; }
