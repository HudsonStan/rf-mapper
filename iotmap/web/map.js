"use strict";

const byId = id => document.getElementById(id);
const data = JSON.parse(byId("map-data").textContent);
let locale = data.language || "cs";
const tx = (cs, en) => locale === "en" ? en : cs;
const tagLabel = tag => locale === "en" ? (data.tagLabels?.[tag] ?? tag) : tag;
const controls = Object.fromEntries(["mode", "rat", "metric", "operator", "ssid", "network", "layer", "reach", "band"]
  .map(id => [id, byId(id)]));
const makeLabels = () => ({
  RSRP: ["RSRP", "dBm"], SINR: ["SINR", "dB"], ECL: ["ECL", ""], TA: ["TA", ""],
  RSSI: ["RSSI", "dBm"], RSRQ: ["RSRQ", "dB"], Meas_Dur: [tx("Doba měření", "Duration"), ""],
  Noise: [tx("Šum", "Noise"), "dBm"], SNR: ["SNR", "dB"],
  DownloadSpeed: [tx("Rychlost stahování", "Download speed"), ""], UploadSpeed: [tx("Rychlost odesílání", "Upload speed"), ""],
  WirelessTransmitRate: [tx("Přenosová rychlost WiFi", "WiFi transmit rate"), ""],
  IperfTCPDownloadSpeed: [tx("iPerf TCP stahování", "iPerf TCP download"), ""], IperfTCPUploadSpeed: [tx("iPerf TCP odesílání", "iPerf TCP upload"), ""],
  IperfUDPDownloadSpeed: [tx("iPerf UDP stahování", "iPerf UDP download"), ""], IperfUDPUploadSpeed: [tx("iPerf UDP odesílání", "iPerf UDP upload"), ""],
  IperfUDPJitter: ["iPerf UDP jitter", ""], IperfUDPDownloadRate: [tx("iPerf UDP příjem", "iPerf UDP receive rate"), ""],
  IperfUDPUploadRate: [tx("iPerf UDP přenos", "iPerf UDP transmit rate"), ""],
});
let metricLabels = makeLabels();
const qualityColors = ["#cb353b", "#f0b824", "#24834a"];
// Equally spaced stops at -80, -70, -60 and -50 dBm.
const wifiColors = [qualityColors[0], "#ed791e", "#f5a623", qualityColors[2]];
const undetectedRssi = -100;
const redRssi = -80;
const wifiRssi = () => controls.mode.value === "WiFi" && controls.metric.value === "RSSI";

// Equally spaced stops starting at fully opaque red.
const signalScales = {
  RSSI: {clear: undetectedRssi, red: redRssi, green: -50, colors: wifiColors},
  RSRP: {clear: -140, red: -120, green: -90,
    colors: [qualityColors[0], "#df521f", "#ed791e", "#f4ce25", "#b4ce39", "#72bd53", qualityColors[2]]},
  SINR: {clear: -10, red: -5, green: 15,
    colors: [qualityColors[0], "#ed791e", "#f4ce25", "#72bd53", qualityColors[2]]}
};
let signalScale;
function signalOpacity(value) {
  const {clear, red} = signalScale;
  return Math.max(0, Math.min(1, (value - clear) / (red - clear)));
}
const lowerIsBetter = new Set(["Noise", "IperfUDPJitter", "Meas_Dur", "TA"]);
const mobileRats = ["NB-IoT", "LTE-M"];
const opName = code => data.operators[code] || code || tx("Neuvedený operátor", "Unknown operator");
const camera = {};
const panels = [];
const apsBySsid = new Map();
const missingColor = "#7b8985";
let activeMap, measurements, cellSize, raster;
let plans = [];
let groups = [];
let operators = [];
let surfaces = new Map();
let scale = [0, 0];
let framePending = false;
let shownKey = null;

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (className) element.className = className;
  return element;
}

function setOptions(select, values, preferred = select.value) {
  select.replaceChildren(...values.map(([value, name]) => {
    const option = node("option", name);
    option.value = value;
    return option;
  }));
  if (values.some(([value]) => value === preferred)) select.value = preferred;
}

function resetCamera() {
  Object.assign(camera, { x: activeMap.width / 2, y: activeMap.height / 2, zoom: 1 });
  drawSoon();
}

function selectMap(index, preferredMode = controls.mode.value) {
  activeMap = data.maps[index];
  byId("calibration-warning").hidden = !!activeMap.metricAxes;
  measurements = activeMap.points.flatMap(point => point.measurements);
  cellSize = Math.max(activeMap.width, activeMap.height) / 40;
  const present = new Set(measurements.map(item => item.mode));
  const availableModes = Object.keys(activeMap.metrics);
  const modes = availableModes.filter(mode => present.has(mode));
  const options = data.maps.length === 1 ? availableModes : modes;
  setOptions(controls.mode, (options.length ? options : availableModes.slice(0, 1)).map(mode => [mode, mode]),
    preferredMode || modes[0]);
  filterOptions();
  shownKey = null;
  resetCamera();
  raster = new Image();
  raster.addEventListener("load", drawSoon);
  raster.src = activeMap.image;
  plans = (activeMap.plans || []).map(({image, matrix, opacity}) => {
    const original = new Image();
    original.addEventListener("load", drawSoon);
    original.src = image;
    return {original, matrix, opacity, levels: [original]};
  });
  update();
}

function filterOptions() {
  const mode = controls.mode.value;
  const wifi = mode === "WiFi";
  const cells = measurements.filter(item => item.mode === mode).flatMap(item => item.results);
  setOptions(controls.metric, activeMap.metrics[mode].map(key => [key, metricLabels[key][0]]));
  const codes = [...new Set(cells.map(cell => cell.oper))].filter(code => code && !data.operators[code]);
  setOptions(controls.operator, [["all", tx("Porovnat všechny", "Compare all")], ...Object.entries(data.operators),
    ...codes.map(code => [code, code])]);
  const bands = [...new Set(cells.map(cell => cell.band).filter(Boolean))].sort((a, b) => a.localeCompare(b, locale, { numeric: true }));
  setOptions(controls.band, [["", tx("Všechna pásma", "All bands")], ...bands.map(band => [band, bandName(band, wifi)])]);
  byId("operator-field").hidden = mode !== "OPR";
  byId("rat-field").hidden = wifi;
  byId("ssid-field").hidden = !wifi;
  byId("network-field").hidden = !wifi;
  if (wifi) {
    apsBySsid.clear();
    for (const name of data.ssids || []) apsBySsid.set(`ssid:${name}`, new Set());
    for (const cell of cells) {
      const key = ssidKey(cell);
      if (!apsBySsid.has(key)) apsBySsid.set(key, new Set());
      if (cell.cell.BSSID) apsBySsid.get(key).add(cell.cell.BSSID.toUpperCase());
    }
    const networks = [...apsBySsid.keys()].map(key => [key, key.slice(5) || tx("Skryté SSID", "Hidden SSID")]);
    networks.sort((a, b) => a[1].localeCompare(b[1], locale));
    if (!singleSsid) networks.unshift(["", tx("Všechna SSID", "All SSIDs")]);
    setOptions(controls.ssid, networks);
    accessPointOptions(controls.network.value);
  } else {
    const rats = cells.map(cell => cell.rat).filter(rat => mobileRats.includes(rat));
    if (rats.length && controls.rat.value !== "both" && !rats.includes(controls.rat.value)) controls.rat.value = rats[0];
  }
}

function ssidKey(cell) {
  return `ssid:${cell.cell.SSID || ""}`;
}

function accessPointOptions(preferred = "") {
  const aps = apsBySsid.get(controls.ssid.value);
  const options = aps ? [...aps].sort().map(mac => [mac, mac]) : [];
  setOptions(controls.network, [["", tx("Všechny AP", "All APs")], ...options], preferred);
  controls.network.disabled = !options.length;
}

function networkName(cell) {
  return [cell.cell.SSID || tx("Skryté SSID", "Hidden SSID"), cell.cell.BSSID].filter(Boolean).join(" · ");
}

function bandName(band, wifi) {
  if (!band) return "—";
  if (!wifi) return `B${band}`;
  return Number.isFinite(Number(band)) ? `${band.replace(".", tx(",", "."))} GHz` : band;
}

function representative(cells, metric = "RSRP") {
  let best = null;
  for (const cell of cells) {
    const signal = cell.values[metric];
    if (Number.isFinite(signal) && (best === null || signal > best.values[metric])) best = cell;
  }
  return best;
}

function readings(group, op) {
  return group.items.map(({ measurement, cells }) => {
    const matching = op === null ? cells : cells.filter(cell => cell.oper === op);
    const best = measurement.mode === "WiFi" ? (representative(matching, "RSSI") || matching[0]) :
      (op === null ? matching[0] : representative(matching));
    const value = controls.metric.value === "Meas_Dur"
      ? (matching.length ? measurement.duration : null)
      : (best?.values[controls.metric.value] ?? null);
    return { measurement, cells: matching, best, value };
  });
}

function aggregate(items, metric) {
  const values = items.map(item => item.value).filter(Number.isFinite);
  if (metric === "ECL") {
    const counts = [0, 1, 2].map(code => values.filter(value => value === code).length);
    const max = Math.max(...counts);
    const winners = counts.map((count, code) => count === max ? code : -1).filter(code => code >= 0);
    return { value: max && winners.length === 1 ? winners[0] : null,
      mixed: max > 0 && winners.length > 1, count: counts.reduce((a, b) => a + b, 0), counts };
  }
  const count = values.length;
  if (!count) return { value: null, count };
  if (metric === "RSRP") return { value: values.reduce((a, b) => Math.max(a, b)), count };
  values.sort((a, b) => a - b);
  const middle = Math.floor(count / 2);
  return { value: count % 2 ? values[middle] : (values[middle - 1] + values[middle]) / 2, count };
}

function continuousHeat() {
  return controls.layer.value === "heat" && controls.metric.value !== "ECL";
}

function categoricalHeat() {
  return controls.layer.value === "heat" && controls.metric.value === "ECL";
}

function conditionFilter() {
  const environment = byId("environment").value;
  const required = environment ? [environment] : [];
  const excluded = [];
  for (const [tag, select] of tagControls) {
    if (select.value === "on") required.push(tag);
    if (select.value === "off") excluded.push(tag);
  }
  return tags => required.every(tag => tags.includes(tag)) && !excluded.some(tag => tags.includes(tag));
}

function selectedRats() {
  if (controls.mode.value === "WiFi") return ["WiFi"];
  return controls.rat.value === "both" ? mobileRats : [controls.rat.value];
}

function buildGroups(summaryOperators) {
  const matchesConditions = conditionFilter();
  const band = controls.band.value;
  const wifi = controls.mode.value === "WiFi";
  const grid = categoricalHeat();
  const ssid = controls.ssid.value;
  const ap = controls.network.value;
  const groupByPosition = grid || continuousHeat();
  const grouped = new Map();
  const rats = selectedRats();

  for (const point of activeMap.points) {
    for (const measurement of point.measurements) {
      if (measurement.mode !== controls.mode.value ||
          !matchesConditions(measurement.tags)) continue;
      const x = grid ? Math.floor(point.x / cellSize) * cellSize : point.x;
      const y = grid ? Math.floor(point.y / cellSize) * cellSize : point.y;
      const position = `${x}:${y}`;
      for (const rat of rats) {
        const cells = measurement.results.filter(cell => (wifi ?
          (!ssid || ssidKey(cell) === ssid) && (!ap || cell.cell.BSSID?.toUpperCase() === ap) :
          cell.rat === rat) && (!band || cell.band === band));
        // With an SSID selected, an empty scan is still a coverage observation.
        if (!cells.length && (!wifi || (!ssid && (band || measurement.results.length)))) continue;
        const key = groupByPosition || rats.length > 1 ? position : `point-${point.id}`;
        if (!grouped.has(key)) grouped.set(key, { key, x, y, items: [] });
        grouped.get(key).items.push({ measurement, cells, rat });
      }
    }
  }
  const metric = controls.metric.value;
  function summarize(items) {
    return new Map(summaryOperators.map(op => {
      const entries = readings({items}, op);
      const summary = aggregate(entries, metric);
      // Only a missing network qualifies. A detected AP with an invalid RSSI
      // is unknown, and a real reading at the same position takes precedence.
      const operatorScan = metric === "RSRP" && op !== null && !band &&
        items.every(item => item.measurement.mode === "OPR" && item.cells.some(cell => cell.oper));
      const undetected = (operatorScan || (wifiRssi() && !!ssid)) && entries.every(entry => !entry.cells.length);
      return [op, { entries, ...summary, undetected,
        heatValue: undetected ? signalScale.clear : summary.value }];
    }));
  }
  return [...grouped.values()].map((group, index) => {
    const name = `${grid ? tx("Buňka", "Cell") : tx("Bod", "Point")} ${index + 1}`;
    group.parts = [];
    for (const rat of rats) {
      const items = group.items.filter(item => item.rat === rat);
      if (!items.length) continue;
      group.parts.push({rat, items, label: wifi ? name : `${name} · ${rat}`, byOperator: summarize(items)});
    }
    group.label = group.parts.length > 1 ? tx(`${name} · NB-IoT i LTE-M`, `${name} · NB-IoT and LTE-M`) : group.parts[0].label;
    group.byOperator = group.parts.length === 1 ? group.parts[0].byOperator : summarize(group.items);
    group.count = new Set(group.items.map(item => item.measurement)).size;
    return group;
  });
}

function fmt(metric, value) {
  if (value === null || value === undefined) return "—";
  if (metric === "Meas_Dur") {
    const seconds = Math.round(value);
    return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
      .map(part => String(part).padStart(2, "0")).join(":");
  }
  const text = typeof value === "number" ? value.toLocaleString(locale, { maximumFractionDigits: 2 }) : value;
  const unit = metricLabels[metric][1];
  return unit ? `${text} ${unit}` : String(text);
}

function colorFraction(value) {
  const [min, max] = scale;
  return min === max ? 0.5 : Math.max(0, Math.min(1, (value - min) / (max - min)));
}

function color(value) {
  const metric = controls.metric.value;
  if (metric === "ECL") return qualityColors[2 - value];
  const colors = signalScale?.colors ?? qualityColors;
  const position = colorFraction(value) * (colors.length - 1);
  const i = Math.min(Math.floor(position), colors.length - 2);
  const weight = position - i;
  const rgb = [1, 3, 5].map(start => {
    const a = parseInt(colors[i].slice(start, start + 2), 16);
    const b = parseInt(colors[i + 1].slice(start, start + 2), 16);
    return Math.round(a + (b - a) * weight);
  });
  return `rgb(${rgb.join(",")})`;
}

function heatPalette() {
  const palette = node("canvas");
  palette.width = 256;
  palette.height = 1;
  const ctx = palette.getContext("2d");
  const [min, max] = scale;
  for (let index = 0; index < palette.width; index++) {
    ctx.fillStyle = color(min + (max - min) * index / (palette.width - 1));
    ctx.fillRect(index, 0, 1, 1);
  }
  return ctx.getImageData(0, 0, palette.width, 1).data;
}

function rasterize(model, palette) {
  const { left, top, right, bottom } = model.bounds;
  const spanX = right - left;
  const spanY = bottom - top;
  const sampleScale = Math.min(model.extended ? 8 : 1, 800 / Math.max(spanX, spanY));
  const bitmap = node("canvas");
  bitmap.width = Math.ceil(spanX * sampleScale);
  bitmap.height = Math.ceil(spanY * sampleScale);
  const ctx = bitmap.getContext("2d");
  const image = ctx.createImageData(bitmap.width, bitmap.height);
  let hasEstimates = false;
  for (let row = 0; row < bitmap.height; row++) {
    const y = top + (row + 0.5) * spanY / bitmap.height;
    for (let col = 0; col < bitmap.width; col++) {
      const x = left + (col + 0.5) * spanX / bitmap.width;
      const estimate = model.estimate(x, y);
      if (!estimate) continue;
      const index = (row * bitmap.width + col) * 4;
      const shade = Math.round(colorFraction(estimate.value) * 255) * 4;
      image.data[index] = palette[shade];
      image.data[index + 1] = palette[shade + 1];
      image.data[index + 2] = palette[shade + 2];
      // Apply signal fading after interpolation, independently of the edge fade.
      const strength = signalScale ? signalOpacity(estimate.value) : 1;
      image.data[index + 3] = Math.round(166 * strength * (estimate.opacity ?? 1));
      hasEstimates = true;
    }
  }
  if (!hasEstimates) return null;
  ctx.putImageData(image, 0, 0);
  return bitmap;
}

function buildSurfaces() {
  const result = new Map();
  if (!continuousHeat()) return result;
  const available = groups.filter(group => [...group.byOperator.values()].some(entry => Number.isFinite(entry.heatValue)));
  const radius = IDW.searchRadius(available);
  const palette = heatPalette();
  for (const op of operators) {
    const anchors = available.map(group => {
      const {heatValue: value, entries, undetected} = group.byOperator.get(op);
      const indoor = entries.some(entry => (undetected || Number.isFinite(entry.value)) && entry.measurement.tags.includes("uvnitř"));
      return {x: group.x, y: group.y, value, indoor};
    }).filter(anchor => Number.isFinite(anchor.value));
    const model = IDW.createModel(anchors, radius, activeMap.metricAxes, controls.reach.value || "auto");
    if (!model) continue;
    const bitmap = rasterize(model, palette);
    if (bitmap) result.set(op, { model, bitmap });
  }
  return result;
}

function updateLegend() {
  const metric = controls.metric.value;
  const legend = byId("legend");
  legend.replaceChildren(node("strong", metricLabels[metric][0]));
  if (metric === "ECL") {
    for (const code of [2, 1, 0, "X"]) {
      const label = node("span");
      const swatch = node("i", undefined, "swatch");
      swatch.style.backgroundColor = color(code) || "transparent";
      label.append(swatch, String(code));
      legend.append(label);
    }
    legend.append(node("span", tx("Nejčastější kód", "Most frequent code"), "muted"));
  } else {
    if (wifiRssi()) {
      const gradient = node("span", undefined, "gradient");
      gradient.style.background = `linear-gradient(90deg, transparent, ${wifiColors[0]} 40%, ${wifiColors.slice(1).join(", ")})`;
      legend.append(node("span", "≤ −100 dBm"), gradient, node("span", "≥ −50 dBm"),
        node("span", tx("Od −80 do −100 dBm červená mizí · Oranžová −70 až −60 dBm", "Red fades from −80 to −100 dBm · Orange from −70 to −60 dBm"), "muted"));
    } else if (signalScale) {
      const {clear, red, green, colors} = signalScale;
      const gradient = node("span", undefined, "gradient");
      const start = 100 * (red - clear) / (green - clear);
      gradient.style.background = `linear-gradient(90deg, transparent, ${colors[0]} ${start}%, ${colors.slice(1).join(", ")})`;
      const yellow = (red + green) / 2;
      legend.append(node("span", `≤ ${fmt(metric, clear)}`), gradient, node("span", `≥ ${fmt(metric, green)}`),
        node("span", tx(`Červená ${fmt(metric, red)} • Oranžová ${fmt(metric, yellow - 5)} • Žlutá ${fmt(metric, yellow)}`, `Red ${fmt(metric, red)} • Orange ${fmt(metric, yellow - 5)} • Yellow ${fmt(metric, yellow)}`), "muted"));
      if (continuousHeat() && groups.some(group => operators.some(op => group.byOperator.get(op).undetected))) {
        legend.append(node("span", tx(`Nezachycený operátor se počítá jako ${fmt(metric, clear)}.`, `Undetected operators are assigned ${fmt(metric, clear)}.`), "muted"));
      }
    } else if (groups.some(group => operators.some(op => group.byOperator.get(op).count))) {
      legend.append(node("span", fmt(metric, scale[0])));
      if (scale[0] !== scale[1]) {
        const gradient = node("span", undefined, "gradient");
        gradient.style.background = `linear-gradient(90deg, ${qualityColors.join(", ")})`;
        legend.append(gradient, node("span", fmt(metric, scale[1])));
      }
    } else legend.append(node("span", tx("Bez hodnoty", "No value"), "muted"));
    legend.append(node("span", metric === "RSRP" ? tx("Maximum v bodě", "Maximum at point") : tx("Medián v bodě", "Median at point"), "muted"));
    if (continuousHeat()) {
      legend.append(node("strong", tx("Lokální odhad IDW", "Local IDW estimate")));
      if (!activeMap.metricAxes) {
        legend.append(node("span", tx("Pro rozšíření v metrech je nutná kalibrace podkladu.", "Calibrate the map to set the reach in metres."), "muted"));
      } else if (controls.reach.value !== "0") {
        const range = controls.reach.value === "auto" ? tx(" (uvnitř až 2 m, venku až 5 m)", " (up to 2 m indoors and 5 m outdoors)") : "";
        legend.append(node("span", tx("Průhledné okraje jsou orientační odhad", "Faded edges show approximate estimates") + range + ".", "muted"));
      }
    }
    if (controls.mode.value === "WiFi" && controls.ssid.value &&
        groups.some(group => group.byOperator.get(null).value === null)) {
      const swatch = node("i", undefined, "swatch");
      swatch.style.backgroundColor = missingColor;
      const target = controls.network.value ? tx("AP nedostupný", "AP unavailable") : tx("SSID nedostupné", "SSID unavailable");
      const absent = groups.some(group => group.byOperator.get(null).undetected);
      const missing = groups.some(group => {
        const summary = group.byOperator.get(null);
        return summary.value === null && !summary.undetected;
      });
      legend.append(swatch, node("span", [absent && target, missing && tx("Bez hodnoty", "No value")].filter(Boolean).join(" / ")));
      if (absent && continuousHeat()) {
        legend.append(node("span", tx(`Při nezachycení sítě počítá heatmapa s ${undetectedRssi} dBm. Jde o náhradní hodnotu.`, `For undetected networks the heatmap uses ${undetectedRssi} dBm. This is a fallback value.`), "muted"));
      }
    }
  }
  if (!categoricalHeat()) {
    const symbols = {"NB-IoT": "■", "LTE-M": "▲", WiFi: "●"};
    for (const rat of selectedRats()) legend.append(node("strong", `${symbols[rat]} ${rat}`));
  }
}

function update() {
  const mode = controls.mode.value;
  byId("reach-field").hidden = !continuousHeat();
  controls.reach.disabled = !activeMap.metricAxes;
  operators = mode !== "OPR" ? [null] : (controls.operator.value === "all"
    ? Object.keys(data.operators) : [controls.operator.value]);
  const summaryOperators = continuousHeat() && mode === "OPR"
    ? [...new Set([...Object.keys(data.operators), ...operators])] : operators;
  const metric = controls.metric.value;
  signalScale = metric === "RSSI" && !wifiRssi() ? undefined : signalScales[metric];
  groups = buildGroups(summaryOperators);
  const values = groups.flatMap(group => categoricalHeat() ? [group] : group.parts)
    .flatMap(group => [...group.byOperator.values()].map(summary => summary.value)).filter(Number.isFinite);
  scale = signalScale ? [signalScale.red, signalScale.green] : (values.length ? [
    values.reduce((a, b) => Math.min(a, b)), values.reduce((a, b) => Math.max(a, b)),
  ] : [0, 0]);
  if (lowerIsBetter.has(controls.metric.value)) scale.reverse();
  surfaces = buildSurfaces();
  if (panels.length !== operators.length || panels.some((panel, index) => panel.op !== operators[index] || panel.mode !== mode)) {
    for (const panel of panels) panel.observer.disconnect();
    panels.length = 0;
    byId("maps").replaceChildren();
    for (const op of operators) panels.push(addPanel(op));
  }
  for (const panel of panels) panel.note.hidden = !continuousHeat() || surfaces.has(panel.op);
  byId("maps").classList.toggle("compare", operators.length > 1);
  const count = groups.reduce((sum, group) => sum + group.count, 0);
  byId("count").textContent = tx(`Měření po filtrování: ${count} / ${measurements.length}`, `Filtered measurements: ${count} / ${measurements.length}`);
  byId("empty").hidden = !!groups.length;
  byId("detail-pick").hidden = !groups.length;
  setOptions(byId("detail-select"), [["", categoricalHeat() ? tx("Vyber buňku", "Select a cell") : tx("Vyber bod", "Select a point")],
    ...groups.map(group => [group.key, tx(`${group.label} · ${group.count} měření`, `${group.label} · ${group.count} measurements`)])], shownKey);
  updateLegend();
  byId("tip").hidden = true;
  showDetails(groups.find(group => group.key === shownKey));
  drawSoon();
}

function transform(canvas) {
  const bounds = canvas.getBoundingClientRect();
  const factor = Math.min(bounds.width / activeMap.width, bounds.height / activeMap.height) * camera.zoom;
  return { bounds, factor, tx: bounds.width / 2 - camera.x * factor, ty: bounds.height / 2 - camera.y * factor };
}

function drawSoon() {
  if (framePending) return;
  framePending = true;
  requestAnimationFrame(() => {
    framePending = false;
    for (const panel of panels) draw(panel);
  });
}

function drawPlans(ctx, tx, ty, factor, ratio) {
  ctx.save();
  ctx.translate(tx, ty);
  ctx.scale(factor, factor);
  ctx.beginPath();
  ctx.rect(0, 0, activeMap.width, activeMap.height);
  ctx.clip();
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  for (const {original, matrix, opacity, levels} of plans) {
    if (!original.naturalWidth) continue;
    const [a, b, c, d] = matrix;
    let scale = factor * ratio * Math.max(Math.hypot(a, b), Math.hypot(c, d));
    let image = original;
    // Halve in stages so thin walls contribute even at overview zoom.
    for (let i = 1; scale <= 0.5 && image.width > 1 && image.height > 1; i++, scale *= 2) {
      if (!levels[i]) {
        const level = node("canvas");
        level.width = Math.ceil(image.width / 2);
        level.height = Math.ceil(image.height / 2);
        const brush = level.getContext("2d");
        brush.imageSmoothingQuality = "high";
        brush.drawImage(image, 0, 0, level.width, level.height);
        levels.push(level);
      }
      image = levels[i];
    }
    ctx.save();
    ctx.transform(...matrix);
    ctx.globalAlpha = opacity;
    ctx.drawImage(image, 0, 0, original.naturalWidth, original.naturalHeight);
    ctx.restore();
  }
  ctx.restore();
}

function draw({ canvas, op }) {
  const { bounds, factor, tx, ty } = transform(canvas);
  const ratio = window.devicePixelRatio || 1;
  const width = Math.round(bounds.width * ratio);
  const height = Math.round(bounds.height * ratio);
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.fillStyle = "#dee6e0";
  ctx.fillRect(0, 0, bounds.width, bounds.height);
  if (raster.naturalWidth) ctx.drawImage(raster, tx, ty, activeMap.width * factor, activeMap.height * factor);
  if (plans.length) drawPlans(ctx, tx, ty, factor, ratio);
  const surface = surfaces.get(op);
  if (surface) {
    const hull = surface.model.hull;
    const { left, top, right, bottom } = surface.model.bounds;
    ctx.save();
    ctx.beginPath();
    if (surface.model.extended) {
      ctx.rect(tx, ty, activeMap.width * factor, activeMap.height * factor);
    } else {
      ctx.moveTo(tx + hull[0].x * factor, ty + hull[0].y * factor);
      for (const point of hull.slice(1)) ctx.lineTo(tx + point.x * factor, ty + point.y * factor);
      ctx.closePath();
    }
    ctx.clip();
    ctx.drawImage(surface.bitmap, tx + left * factor, ty + top * factor, (right - left) * factor, (bottom - top) * factor);
    ctx.restore();
  }
  const grid = categoricalHeat();
  for (const group of groups) {
    const value = group.byOperator.get(op).value;
    const x = tx + group.x * factor;
    const y = ty + group.y * factor;
    if (grid) {
      if (value === null) continue;
      ctx.globalAlpha = 0.65;
      ctx.fillStyle = color(value);
      ctx.fillRect(x, y, Math.min(cellSize, activeMap.width - group.x) * factor,
        Math.min(cellSize, activeMap.height - group.y) * factor);
      ctx.globalAlpha = 1;
      continue;
    }
    // Draw the square first so both colours remain visible at the exact location.
    for (const part of group.parts) {
      const summary = part.byOperator.get(op);
      const signal = wifiRssi() ? summary.value : summary.heatValue;
      ctx.beginPath();
      const r = group.key === shownKey ? 8 : 6;
      if (part.rat === "NB-IoT") {
        const half = group.parts.length > 1 ? r + 5 : r;
        ctx.rect(x - half, y - half, 2 * half, 2 * half);
      } else if (part.rat === "LTE-M") {
        ctx.moveTo(x, y - r - 2);
        ctx.lineTo(x + r + 1, y + r);
        ctx.lineTo(x - r - 1, y + r);
        ctx.closePath();
      } else ctx.arc(x, y, r, 0, 2 * Math.PI);
      ctx.fillStyle = signal === null ? missingColor : color(signal);
      if (signalScale && signal !== null) ctx.globalAlpha = signalOpacity(signal);
      ctx.fill();
      ctx.globalAlpha = 1;
      ctx.lineWidth = 2;
      ctx.strokeStyle = group.key === shownKey ? "#13382c" : "#ffffff";
      ctx.stroke();
    }
  }
}

function hit(canvas, x, y) {
  const view = transform(canvas);
  const imageX = (x - view.tx) / view.factor;
  const imageY = (y - view.ty) / view.factor;
  const outside = imageX < 0 || imageY < 0 || imageX >= activeMap.width || imageY >= activeMap.height;
  if (outside && categoricalHeat()) return;
  if (categoricalHeat()) return groups.find(group => imageX >= group.x && imageY >= group.y &&
    imageX < group.x + cellSize && imageY < group.y + cellSize);
  let closest, radius = 11 / view.factor;
  for (const group of groups) {
    const distance = Math.hypot(group.x - imageX, group.y - imageY);
    if (distance <= radius) { radius = distance; closest = group; }
  }
  if (closest || outside || !continuousHeat()) return closest;
  const estimates = new Map(operators.map(op => [op, surfaces.get(op)?.model.estimate(imageX, imageY) ?? null]));
  if ([...estimates.values()].some(Boolean)) return { label: tx("Odhad v místě", "Estimate here"), estimates };
}

function pan(canvas, x, y) {
  const { factor } = transform(canvas);
  camera.x -= x / factor;
  camera.y -= y / factor;
  drawSoon();
}

function zoom(canvas, multiplier, x, y) {
  if (!canvas) return;
  const view = transform(canvas);
  const oldZoom = camera.zoom;
  camera.zoom = Math.max(1, Math.min(24, oldZoom * multiplier));
  const k = (1 - oldZoom / camera.zoom) / view.factor;
  camera.x += ((x ?? view.bounds.width / 2) - view.bounds.width / 2) * k;
  camera.y += ((y ?? view.bounds.height / 2) - view.bounds.height / 2) * k;
  drawSoon();
}

function addPanel(op) {
  const panel = node("section", undefined, "panel");
  const name = op === null ? (controls.mode.value === "WiFi" ? "WiFi" : "BASIC · Vodafone") : opName(op);
  const canvas = node("canvas");
  canvas.tabIndex = 0;
  canvas.setAttribute("aria-label", tx(`Mapa ${name}. Šipky posouvají mapu, plus a mínus mění přiblížení.`, `Map ${name}. Use arrow keys to pan and plus or minus to zoom.`));
  const note = node("p", tx("Pro plošný odhad chybí dostatečně blízké měřicí body.", "Too few nearby points to estimate coverage."), "panel-note");
  note.hidden = true;
  panel.append(node("h2", name), canvas, note);
  byId("maps").append(panel);
  const observer = new ResizeObserver(drawSoon);
  observer.observe(canvas);
  const pointers = new Map();
  let moved = false;
  const screenPoint = event => {
    const rect = canvas.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  };
  canvas.addEventListener("wheel", event => {
    event.preventDefault();
    const point = screenPoint(event);
    zoom(canvas, event.deltaY < 0 ? 1.15 : 1 / 1.15, point.x, point.y);
  }, { passive: false });
  canvas.addEventListener("pointerdown", event => {
    if (event.button !== 0 || pointers.size >= 2) return;
    if (!pointers.size) moved = false;
    pointers.set(event.pointerId, screenPoint(event));
    canvas.setPointerCapture(event.pointerId);
    byId("tip").hidden = true;
  });
  canvas.addEventListener("pointermove", event => {
    const point = screenPoint(event);
    const previous = pointers.get(event.pointerId);
    if (!previous) {
      if (!pointers.size && event.pointerType === "mouse") showTip(hit(canvas, point.x, point.y), event);
      return;
    }
    if (pointers.size === 2) {
      const other = [...pointers].find(([id]) => id !== event.pointerId)[1];
      const distance = Math.hypot(previous.x - other.x, previous.y - other.y);
      if (distance > 0) zoom(canvas, Math.hypot(point.x - other.x, point.y - other.y) / distance,
        (previous.x + other.x) / 2, (previous.y + other.y) / 2);
      pan(canvas, (point.x - previous.x) / 2, (point.y - previous.y) / 2);
      moved = true;
    } else if (moved || Math.hypot(point.x - previous.x, point.y - previous.y) > 4) {
      pan(canvas, point.x - previous.x, point.y - previous.y);
      moved = true;
    } else return;
    pointers.set(event.pointerId, point);
  });
  canvas.addEventListener("pointerup", event => {
    if (!pointers.delete(event.pointerId) || moved) return;
    const point = screenPoint(event);
    showDetails(hit(canvas, point.x, point.y));
  });
  canvas.addEventListener("pointercancel", event => pointers.delete(event.pointerId));
  canvas.addEventListener("pointerleave", () => { byId("tip").hidden = true; });
  canvas.addEventListener("keydown", event => {
    const arrows = { ArrowLeft: [45, 0], ArrowRight: [-45, 0], ArrowUp: [0, 45], ArrowDown: [0, -45] };
    if (arrows[event.key]) pan(canvas, ...arrows[event.key]);
    else if (event.key === "+" || event.key === "-") zoom(canvas, event.key === "+" ? 1.3 : 1 / 1.3);
    else return;
    event.preventDefault();
  });
  return { canvas, op, observer, note, mode: controls.mode.value };
}

function missingNetworkText() {
  const ssid = controls.ssid.value;
  if (!ssid) return tx("Síť v záznamu nenalezena", "Network not detected");
  const name = ssid.slice(5);
  const network = name ? tx(`SSID „${name}“`, `SSID “${name}”`) : tx("Skryté SSID", "Hidden SSID");
  const ap = controls.network.value;
  const band = controls.band.value;
  const scope = band ? tx(` v pásmu ${bandName(band, true)}`, ` on band ${bandName(band, true)}`) : "";
  return ap ? tx(`AP ${ap} (${network}) nedostupný${scope}`, `AP ${ap} (${network}) unavailable${scope}`) : tx(`${network} nedostupné${scope}`, `${network} unavailable${scope}`);
}

function summaryText(summary, op) {
  const prefix = op === null ? "" : `${opName(op)} · `;
  if (summary.mixed) return tx(`${prefix}Více kódů (${summary.count} hodnot)`, `${prefix}Multiple codes (${summary.count} values)`);
  if (summary.value === null) return prefix + (summary.entries.some(entry => entry.cells.length)
    ? tx("Veličina chybí", "Metric missing") : controls.mode.value === "WiFi" ? missingNetworkText() : tx("Operátor v záznamu nenalezen", "Operator not detected"));
  return tx(`${prefix}${fmt(controls.metric.value, summary.value)} · ${summary.count} hodnot`, `${prefix}${fmt(controls.metric.value, summary.value)} · ${summary.count} values`);
}

function estimateLines(estimates) {
  return [...estimates].map(([op, estimate]) => {
    const prefix = op === null ? "" : `${opName(op)} · `;
    if (!estimate) return prefix + tx("Bez odhadu", "No estimate");
    const source = estimate.count === 1 ? tx("z 1 bodu", "from 1 point") : tx(`z ${estimate.count} bodů`, `from ${estimate.count} points`);
    return prefix + `${fmt(controls.metric.value, estimate.value)} · ${source}` +
      (estimate.extended ? tx(" · orientační rozšíření", " · approximate extension") : "");
  });
}

function showTip(group, event) {
  const tip = byId("tip");
  tip.hidden = !group;
  if (!group) return;
  const lines = group.estimates ? estimateLines(group.estimates) :
    group.parts.flatMap(part => operators.map(op =>
      (group.parts.length > 1 ? part.rat + " · " : "") + summaryText(part.byOperator.get(op), op)));
  if (group.items?.length === 1) {
    const item = group.items[0].measurement;
    lines.push(`${item.date} ${item.time}`, ...[item.note, item.tags.join(", ")].filter(Boolean));
  } else if (group.items && continuousHeat()) {
    const notes = [...new Set(group.items.map(({ measurement }) => measurement.note).filter(Boolean))];
    lines.push(...notes.slice(0, 2));
    if (notes.length > 2) lines.push(tx("Další poznámky po kliknutí.", "Click for more notes."));
  }
  tip.textContent = [group.label, ...lines].join("\n");
  tip.style.left = `${Math.max(4, Math.min(event.clientX + 13, innerWidth - tip.offsetWidth - 5))}px`;
  tip.style.top = `${Math.max(4, Math.min(event.clientY + 13, innerHeight - tip.offsetHeight - 5))}px`;
}

function addFields(container, fields) {
  const list = node("dl");
  for (const [label, value] of fields) {
    const item = node("div");
    item.append(node("dt", label), node("dd", value));
    list.append(item);
  }
  if (fields.length) container.append(list);
}

function showDetails(group) {
  const details = byId("details");
  shownKey = group?.key ?? null;
  byId("detail-select").value = shownKey ?? "";
  details.hidden = !group;
  details.replaceChildren();
  details.scrollTop = 0;
  if (group?.estimates) {
    details.append(node("h2", group.label), ...estimateLines(group.estimates).map(line => node("div", line)));
    drawSoon();
    return;
  }
  for (const part of group?.parts || []) {
    details.append(node("h2", tx(`${part.label} · ${part.items.length} měření`, `${part.label} · ${part.items.length} measurements`)));
    for (const op of operators) {
      const summary = part.byOperator.get(op);
      let text = summaryText(summary, op);
      if (controls.metric.value === "ECL" && summary.counts) text += ` · ${summary.counts.map((count, code) => `${code} (${count}×)`).join(", ")}`;
      details.append(node("div", text));
    }
    for (const { measurement, cells } of part.items) {
      const article = node("article", undefined, "reading");
      article.append(node("strong", `${measurement.date} ${measurement.time} · ${measurement.path} · ${measurement.ordinal}`));
      if (measurement.note) article.append(node("p", measurement.note));
      if (measurement.tags.length) article.append(node("p", measurement.tags.map(tagLabel).join(", "), "muted"));
      const wifi = measurement.mode === "WiFi";
      if (wifi) {
        const { project, zone, snapshot, sample } = measurement.wifi;
        addFields(article, [[tx("Projekt", "Project"), project], [tx("Zóna", "Zone"), zone], ["Snapshot", snapshot], [tx("Vzorek", "Sample"), String(sample)]]);
      } else {
        addFields(article, [[tx("Doba měření", "Duration"), fmt("Meas_Dur", measurement.duration)], ...Object.entries(measurement.settings)]);
      }
      const visible = cells.filter(cell => operators[0] === null || operators.includes(cell.oper));
      if (!visible.length) article.append(node("p", wifi ? missingNetworkText() : tx("Operátor v záznamu nenalezen", "Operator not detected"), "muted"));
      const list = node("details");
      list.open = measurement.mode === "BASIC";
      list.append(node("summary", `${wifi ? tx("Nalezené sítě", "Detected networks") : tx("Nalezené buňky", "Detected cells")} (${visible.length})`));
      for (const cell of visible) {
        if (wifi) {
          const best = cell === representative(visible, "RSSI");
          list.append(node("p", `${networkName(cell)} · ${bandName(cell.band, true)}${best ? tx(" · nejsilnější RSSI", " · strongest RSSI") : ""}`));
        } else {
          const best = measurement.mode === "OPR" && cell === representative(visible.filter(other => other.oper === cell.oper));
          list.append(node("p", `${opName(cell.oper)} · ${cell.rat} · ${bandName(cell.band, false)}${best ? tx(" · nejsilnější RSRP", " · strongest RSRP") : ""}`));
        }
        addFields(list, [...Object.entries(cell.values).map(([field, value]) => [field, fmt(field, value)]),
          ...Object.entries(cell.cell).map(([field, value]) => [field, value === "" || value == null ? "—" : String(value)])]);
      }
      if (visible.length) article.append(list);
      details.append(article);
    }
  }
  drawSoon();
}

byId("location").textContent = data.location;
document.title = `${data.location} · RF-mapper`;
const tagControls = new Map();
for (const tag of data.tags) {
  if (tag === "uvnitř" || tag === "venku") continue;
  const label = node("label", tag);
  const select = node("select");

  tagControls.set(tag, select);
  label.append(select);
  byId("tags").append(label);
}
const floor = byId("floor");
const singleSsid = data.ssids?.length === 1;
const wifiMap = singleSsid ? data.maps.findIndex(map => map.points.some(point =>
  point.measurements.some(item => item.mode === "WiFi" && item.results.length))) : -1;
const initialMap = wifiMap >= 0 ? wifiMap : Math.max(0, data.maps.findIndex(map => map.points.length));
function applyLanguage(selectedFloor) {
  metricLabels = makeLabels();
  if (document.documentElement) {
    document.documentElement.lang = locale;
    for (const element of document.querySelectorAll("[data-en]")) {
      element.dataset.cs ??= element.firstChild.nodeValue;
      element.firstChild.nodeValue = tx(element.dataset.cs, element.dataset.en);
    }
    for (const element of document.querySelectorAll("[data-aria-en]")) {
      element.dataset.ariaCs ??= element.getAttribute("aria-label");
      element.setAttribute("aria-label", tx(element.dataset.ariaCs, element.dataset.ariaEn));
    }
  }
  for (const [tag, select] of tagControls) {
    const name = tagLabel(tag);
    if (select.parentNode) select.parentNode.firstChild.nodeValue = name[0].toUpperCase() + name.slice(1);
    setOptions(select, [["on", tx("Zap", "On")], ["off", tx("Vyp", "Off")], ["", tx("Nefiltruje", "Any")]], select.value || "");
  }
  setOptions(floor, data.maps.map((map, i) => [String(i), i === 0 && data.defaultFloor ? tx("Hlavní podklad", "Main map") : map.label]), selectedFloor);
}
byId("language").value = locale;
applyLanguage(String(initialMap));
byId("language").addEventListener("change", event => {
  locale = event.target.value;
  applyLanguage(floor.value);
  filterOptions();
  for (const panel of panels) panel.observer.disconnect();
  panels.length = 0;
  byId("maps").replaceChildren();
  update();
});
byId("floor-field").hidden = !data.showFloor;
floor.disabled = data.maps.length === 1;
floor.addEventListener("change", () => selectMap(Number(floor.value)));
for (const [key, control] of Object.entries(controls)) control.addEventListener("change", () => {
  if (key === "mode") filterOptions();
  if (key === "ssid") accessPointOptions();
  shownKey = null;
  update();
});
byId("tags").addEventListener("change", update);
byId("detail-select").addEventListener("change", event => {
  showDetails(groups.find(group => group.key === event.target.value));
});
byId("zoom-in").addEventListener("click", () => zoom(panels[0]?.canvas, 1.3));
byId("zoom-out").addEventListener("click", () => zoom(panels[0]?.canvas, 1 / 1.3));
byId("reset").addEventListener("click", resetCamera);
if (singleSsid) controls.layer.value = "heat";
selectMap(initialMap, singleSsid ? "WiFi" : undefined);
