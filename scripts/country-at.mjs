// prints "id|name" of the country at lon lat (or within ~30 km of it), else nothing
import fs from "node:fs";
import { geoContains } from "d3-geo";
import { feature } from "topojson-client";
const [x, y] = process.argv.slice(2).map(Number), w = JSON.parse(fs.readFileSync("node_modules/world-atlas/countries-50m.json", "utf8")), F = feature(w, w.objects.countries).features;
for (const [a, b] of [[0, 0], [0.3, 0], [-0.3, 0], [0, 0.3], [0, -0.3]]) { const f = F.find((c) => geoContains(c, [x + a, y + b])); if (f) { console.log(`${f.id}|${f.properties.name}`); break; } }
