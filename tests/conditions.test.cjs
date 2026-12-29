const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const web = name => readFileSync(join(__dirname, "../iotmap/web", name), "utf8");
const tags = ["uvnitř", "venku", "v autě", "ve skříni", "externí anténa"];

// Exercise the complete map script and its change handlers with a minimal canvas.
class Element {
  value = "";
  style = {};
  classList = { toggle() {} };
  getContext() {
    return {
      fillRect() {}, getImageData: () => ({data: new Uint8ClampedArray(1024)}),
      createImageData: (w, h) => ({data: new Uint8ClampedArray(w*h*4)}),
      putImageData: image => { this.pixels = image.data; }
    };
  }
  children = [];
  append(...items) { this.children.push(...items); }
  setAttribute() {}
  addEventListener(type, handler) { this[type] = handler; }
  replaceChildren(...options) { this.children = []; this.options = options; this.value = options[0]?.value || ""; }
}

function loadMap(wifi, mobile, metricAxes = null, ssids, operators = {}) {
  const elements = Object.fromEntries([...web("map.html").matchAll(/id="([^"]+)"/g)]
    .map(match => [match[1], new Element()]));
  const measurements = Array.from({length: 32}, (_, id) => ({
    id, mode: "BASIC", tags: tags.filter((_, bit) => id & (1 << bit)),
    results: [{rat: "LTE-M", values: {RSRP: -110 + id}}]
  }));
  const mode = mobile?.[0].measurements[0].mode || "BASIC";
  elements["map-data"].textContent = JSON.stringify({tags, ssids, operators, maps: [{
    width: 100, height: 100, metricAxes, metrics: wifi ? {WiFi: ["RSSI"]} : {[mode]: ["RSRP"]},
    points: wifi ? wifi.map((item, id) => ({id, x: 5 + id * 10, y: 8, measurements: [item]}))
      : mobile || [{id: 1, x: 5, y: 8, measurements}]
  }]});
  const context = {
    window: {devicePixelRatio: 1}, innerWidth: 800, innerHeight: 600,
    document: {getElementById: id => elements[id], createElement: () => new Element()},
    Image: Element, ResizeObserver: class { observe() {} disconnect() {} }, requestAnimationFrame() {}
  };
  return runInNewContext(web("idw.js") + "\n" + web("map.js") +
    `\n({controls, signal: (i = 0) => groups[i].byOperator.get(null).value,
      reading: (i, op) => groups[i].byOperator.get(op),
      surface: () => surfaces.get(null), warning: byId("calibration-warning"), rasterize,
      draw, color, signalOpacity, hit, showDetails, details: byId("details"), tip: i => {
        showTip(groups[i], {clientX: 10, clientY: 10});
        return byId("tip").textContent;
      },
      summary: i => summaryText(groups[i].byOperator.get(null), null),
      switchLanguage: value => byId("language").change({target: {value}}),
      countText: () => byId("count").textContent,
      tagControls, environment: byId('environment'), refresh: byId('tags').change,
      visible: () => groups.flatMap(group => group.items.map(i => i.measurement.id))})`, context);
}

test("calibration gates only extension and filtered tags set the actual bitmap reach", () => {
  const raw = loadMap();
  assert.equal(raw.warning.hidden, false);
  assert.equal(raw.controls.reach.disabled, true);
  const map = loadMap(null, [{id: 1, x: 50, y: 50, measurements: ["uvnitř", "venku"].map((tag, id) => ({
    id, mode: "BASIC", tags: [tag], results: [{rat: "LTE-M", values: {RSRP: -90}}]
  }))}], [[1, 0], [0, 1]]);
  assert.equal(map.warning.hidden, true);
  const {layer, reach} = map.controls;
  layer.value = "heat";
  reach.value = "auto";
  layer.change();
  assert.equal(map.surface().model.estimate(53, 50), null);
  map.environment.value = "venku";
  map.refresh();
  assert.equal(map.surface().model.estimate(53, 50).extended, true);
  const alpha = map.surface().bitmap.pixels.filter((_, i) => i % 4 === 3);
  assert.ok(alpha.includes(0) && alpha.some(a => a > 0 && a < 166));
  reach.value = "1";
  reach.change();
  assert.equal(map.surface().model.estimate(53, 50), null);
  reach.value = "0";
  reach.change();
  assert.equal(map.surface(), undefined);
  assert.equal(map.signal(), -90);
});

test("OPR distinguishes an absent operator from missing RSRP and filtered bands", () => {
  const points = ["A", "B"].map((oper, id) => ({
    id, x: 10 + id * 20, y: 10, measurements: [{id, tags: [], mode: "OPR",
      results: [{rat: "NB-IoT", oper, band: "20", values: {RSRP: id ? null : -90}}]}]
  }));
  const map = loadMap(null, points, null, null, {A: "A", B: "B"});
  assert.equal(map.reading(0, "B").heatValue, -140);
  assert.equal(map.reading(0, "B").value, null);
  assert.equal(map.reading(1, "B").heatValue, null);
  map.controls.band.value = "20";
  map.controls.band.change();
  assert.equal(map.reading(0, "B").heatValue, null);
});

test("coincident mobile markers share one precise hit and open both summaries", () => {
  const map = loadMap(null, ["LTE-M", "NB-IoT"].map((rat, id) => ({
    id, x: 50, y: 50, measurements: [{id, tags: [], settings: {}, mode: "BASIC",
      results: [{rat, cell: {}, values: {RSRP: -100 - 10 * id, SINR: 10 - 5 * id, TA: id}}]}]
  })));
  const {rat, metric, layer} = map.controls;
  rat.value = "both";
  rat.change();
  const paths = [];
  const ctx = {setTransform() {}, fillRect() {}, beginPath() {}, fill() {}, stroke() {},
    rect(...args) { paths.push(args); }, moveTo(...args) { paths.push(args); }, lineTo() {}, closePath() {}};
  const canvas = {getBoundingClientRect: () => ({width: 100, height: 100}), getContext: () => ctx};
  map.draw({canvas, op: null});
  assert.deepEqual(paths, [[39, 39, 22, 22], [50, 42]]);
  const point = map.hit(canvas, 50, 50);
  assert.equal(point.count, 2);
  map.showDetails(point);
  const text = map.details.children.map(child => child.textContent).join(" ");
  assert.match(text, /NB-IoT.*-110 dBm.*LTE-M.*-100 dBm/);
  assert.match(map.tip(0), /NB-IoT.*-110[\s\S]*LTE-M.*-100/);
  for (const [key, worst, best] of [["RSRP", -120, -90], ["SINR", -5, 15], ["TA", 1, 0]]) {
    metric.value = key;
    metric.change();
    assert.equal(map.color(worst), "rgb(203,53,59)");
    assert.equal(map.color(best), "rgb(36,131,74)");
    if (key !== "TA") {
      const clear = key === "RSRP" ? -140 : -10;
      assert.equal(map.signalOpacity(clear), 0);
      assert.equal(map.signalOpacity((clear + worst) / 2), 0.5);
      assert.equal(map.signalOpacity(worst), 1);
      assert.equal(map.color((worst + best) / 2), "rgb(244,206,37)");
      assert.equal(map.color((worst + best) / 2 - 5), "rgb(237,121,30)");
      assert.equal(map.color(best + 10), map.color(best));
    }
  }
  layer.value = "heat";
  layer.change();
  assert.equal(map.hit(canvas, 50, 50).parts.length, 2);
  rat.value = "NB-IoT";
  rat.change();
  assert.deepEqual([...map.visible()], [1]);
  rat.value = "LTE-M";
  rat.change();
  assert.deepEqual([...map.visible()], [0]);
});

test("language change preserves active conditions and measurement identities", () => {
  const map = loadMap();
  map.tagControls.get("v autě").value = "on";
  map.refresh();
  const selected = [...map.visible()];
  map.switchLanguage("en");
  assert.match(map.countText(), /^Filtered measurements/);
  assert.deepEqual([...map.visible()], selected);
  map.switchLanguage("cs");
  assert.match(map.countText(), /^Měření po filtrování/);
  assert.deepEqual([...map.visible()], selected);
});

test("unrestricted conditions include untagged measurements", () => {
  const map = loadMap();
  assert.deepEqual([...map.tagControls.keys()], tags.slice(2));
  for (const select of map.tagControls.values()) assert.equal(select.value, "");
  assert.equal(map.visible().length, 32);
  assert.match(web("map.html"), /id="environment">\s*<option value="" data-en="Indoors and outdoors">Uvnitř i venku<\/option>/);
});

test("all 81 combinations of conditions filter each measurement before grouping", () => {
  const map = loadMap();
  for (let n = 0; n < 81; n++) {
    const place = n % 3;
    map.environment.value = ["", "uvnitř", "venku"][place];
    let required = place, excluded = 0;
    for (let i = 0; i < 3; i++) {
      const state = Math.floor(n / 3 ** (i + 1)) % 3;
      map.tagControls.get(tags[i + 2]).value = ["", "on", "off"][state];
      if (state === 1) required |= 4 << i;
      if (state === 2) excluded |= 4 << i;
    }
    map.refresh();
    const expected = Array.from({length: 32}, (_, i) => i)
      .filter(id => (id & required) === required && !(id & excluded));
    assert.deepEqual([...map.visible()], expected, "combination " + n);
  }
});

test("WiFi heat fades from red to transparent after interpolation and combines with edge opacity", () => {
  const map = loadMap([{id: 1, mode: "WiFi", tags: [], results: []}]);
  const samples = [-70, -80, -85, -90, -95, -100, -105, -90];
  const model = {
    bounds: {left: 0, top: 0, right: samples.length, bottom: 1},
    estimate: x => ({value: samples[Math.floor(x)], opacity: x > 7 ? 0.5 : 1})
  };
  const palette = new Uint8ClampedArray(1024);
  palette[0] = 203;
  const {pixels} = map.rasterize(model, palette);
  assert.deepEqual([...pixels.filter((_, i) => i % 4 === 3)], [166, 166, 125, 83, 42, 0, 0, 42]);
  assert.equal(pixels[3 * 4], 203);
  assert.equal(loadMap().rasterize(model, palette).pixels[5 * 4 + 3], 166);
});

test("WiFi RSSI colours stay fixed and undetected networks affect only the heat estimate", () => {
  const cell = (SSID, RSSI) => ({cell: {SSID, BSSID: SSID}, values: {RSSI}});
  const map = loadMap([[cell("A", -40)], [cell("B", -55)], [], [cell("A", null)]]
    .map((results, id) => ({mode: "WiFi", tags: ["uvnitř"], id, results})), null, [[1, 0], [0, 1]]);
  const {ssid, layer, reach, metric} = map.controls;
  assert.equal(map.color(-80), "rgb(203,53,59)");
  assert.equal(map.color(-70), "rgb(237,121,30)");
  assert.equal(map.color(-60), "rgb(245,166,35)");
  assert.equal(map.color(-50), "rgb(36,131,74)");
  assert.equal(map.color(-20), map.color(-50));
  layer.value = "heat";
  layer.change();
  assert.equal(map.surface().model.estimate(25, 8), null);
  ssid.value = "ssid:A";
  ssid.change();
  assert.equal(map.color(-40), map.color(-50));
  assert.equal(map.surface().model.estimate(5, 8).value, -40);
  assert.equal(map.surface().model.estimate(15, 8).value, -100);
  assert.equal(map.surface().model.estimate(25, 8).value, -100);
  assert.equal(map.surface().model.estimate(25, 11), null);
  assert.equal(map.surface().model.estimate(35, 8), null);
  assert.equal(map.signal(1), null);
  assert.doesNotMatch(map.tip(1), /-100/);
  reach.value = "10";
  reach.change();
  assert.equal(map.surface().model.estimate(10, 8).value, -70);
  metric.value = "Noise";
  metric.change();
  assert.equal(map.surface(), undefined);
});

test("WiFi selects SSID before AP and uses the strongest matching RSSI", () => {
  const result = (SSID, BSSID, RSSI) => ({cell: {SSID, BSSID}, values: {RSSI}});
  const map = loadMap([
    [result("Office", "aa", -70), result("Office", "bb", -52), result("Guest", "cc", -31)],
    [result("Office", "AA", -60)], [result("", null, -80)], []
  ].map((results, id) => ({mode: "WiFi", tags: [], id, results})));
  const {ssid, network} = map.controls;
  function choose(control, value) {
    control.value = value;
    control.change();
  }
  assert.equal(network.disabled, true);
  assert.equal(map.visible().length, 4);
  choose(ssid, ssid.options.find(o => o.textContent === "Office").value);
  assert.deepEqual([...map.visible()], [0, 1, 2, 3]);
  for (const i of [2, 3]) {
    assert.equal(map.signal(i), null);
    assert.equal(map.summary(i), "SSID „Office“ nedostupné");
  }
  assert.equal(map.signal(), -52);
  const colors = [];
  const ctx = {
    setTransform() {}, fillRect() {}, beginPath() {}, arc() {}, stroke() {},
    fill() { colors.push(this.fillStyle); }
  };
  map.draw({op: null, canvas: {
    getBoundingClientRect: () => ({width: 100, height: 100}), getContext: () => ctx
  }});
  assert.notEqual(colors[0], "#7b8985");
  assert.deepEqual(colors.slice(2), ["#7b8985", "#7b8985"]);
  assert.match(map.tip(0), /-52 dBm/);
  assert.match(map.tip(2), /SSID „Office“ nedostupné/);
  assert.doesNotMatch(map.tip(2), /dBm/);
  assert.equal(network.disabled, false);
  assert.deepEqual(Array.from(network.options, o => o.value), ["", "AA", "BB"]);
  choose(network, "AA");
  assert.equal(map.signal(), -70);
  choose(network, "BB");
  assert.equal(map.visible().length, 4);
  assert.equal(map.signal(1), null);
  assert.match(map.summary(1), /AP BB .*nedostupný/);
  choose(ssid, "ssid:Guest");
  assert.equal(network.value, "");
  assert.equal(map.signal(), -31);
  choose(ssid, "ssid:");
  assert.equal(network.disabled, true);
  assert.equal(map.visible().length, 4);
  assert.equal(map.signal(2), -80);
  assert.equal(map.summary(0), "Skryté SSID nedostupné");
  choose(map.controls.layer, "heat");
  assert.equal(map.visible().length, 4);
  assert.equal(map.signal(3), null);
  assert.equal(map.signal(2), -80);
  choose(ssid, "");
  assert.equal(map.visible().length, 4);
});

test("single SSID opens RSSI heatmap including scans without detection", () => {
  for (const name of ["Office", ""]) {
    const map = loadMap([[{cell: {SSID: name, BSSID: "aa"}, values: {RSSI: -58}}], []]
      .map((results, id) => ({mode: "WiFi", tags: [], id, results})), null, [[1, 0], [0, 1]], [name]);
    const {ssid, layer, metric} = map.controls;
    assert.equal(ssid.value, "ssid:" + name);
    assert.equal(ssid.options.length, 1);
    assert.equal(layer.value, "heat");
    assert.equal(metric.value, "RSSI");
    assert.equal(map.surface().model.estimate(5, 8).value, -58);
    assert.equal(map.surface().model.estimate(15, 8).value, -100);
  }
});
