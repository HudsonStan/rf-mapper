const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const source = readFileSync(join(__dirname, "../iotmap/web/idw.js"), "utf8");
const IDW = runInNewContext(`${source}\nIDW;`);
const axes = [[1, 0], [0, 1]];

test("isolated points fade in metres without changing colour, even on rotated maps", () => {
  const rotated = [[0, 0.5], [-2, 0]];
  const point = {x: 0, y: 0, value: -90};
  const indoor = IDW.createModel([{...point, indoor: true}], 0, rotated);
  assert.equal(indoor.estimate(2, 0).opacity, 0.5);
  assert.equal(indoor.estimate(0, 1), null);
  const outside = IDW.createModel([point], 0, rotated);
  assert.equal(outside.estimate(5, 0).value, -90);
  assert.equal(outside.estimate(5, 0).opacity, 0.5);
  assert.equal(outside.estimate(10, 0), null);
  assert.equal(IDW.createModel([point], 0, null), null);
  assert.equal(IDW.createModel([point], 0, axes, "0"), null);
});

test("auto respects each environment and half the median spacing, manual reach overrides both", () => {
  const row = [0, 8, 16].map(x => ({x, y: 0, indoor: x === 0, value: -80}));
  const auto = IDW.createModel(row, 20, axes);
  assert.equal(auto.estimate(0, 2), null);
  assert.equal(auto.estimate(8, 2).opacity, 0.5);
  assert.equal(auto.estimate(8, 4), null);
  assert.equal(IDW.createModel(row, 20, axes, "10").estimate(0, 5).opacity, 0.5);
});

test("supported edges fade from the original IDW colour and leave the interior unchanged", () => {
  const core = IDW.createModel(anchors, 10);
  const extended = IDW.createModel(anchors, 10, axes);
  assert.equal(extended.estimate(1, 1).value, core.estimate(1, 1).value);
  assert.equal(extended.estimate(2, -1).value, core.estimate(2, 0).value);
  assert.equal(extended.estimate(2, -1).opacity, 0.5);
  assert.equal(extended.estimate(2, -2), null);
});

const anchors = [
  { x: 0, y: 0, value: -100 },
  { x: 4, y: 0, value: -80 },
  { x: 0, y: 4, value: -60 },
];

test("IDW uses exact samples and weights nearer samples more heavily", () => {
  const radius = IDW.searchRadius(anchors);
  assert.equal(radius, 10);
  const model = IDW.createModel(anchors, radius);
  assert.equal(model.estimate(4, 0).value, -80);
  assert.equal(model.estimate(4, 0).count, 1);
  const middle = model.estimate(2, 2);
  assert.ok(Math.abs(middle.value - (-80)) < 1e-10);
  assert.equal(middle.count, 3);
  assert.ok(model.estimate(0.5, 0.5).value < -90);
});

test("the hull, sparse gaps and collinear points do not produce estimates", () => {
  const model = IDW.createModel(anchors, 10);
  assert.equal(model.estimate(3, 3), null);
  assert.equal(IDW.createModel(anchors.slice(0, 2), 10), null);
  assert.equal(IDW.createModel(anchors.map(point => ({ ...point, y: point.x })), 10), null);

  const distant = anchors.map(point => ({ ...point, x: point.x + 40 }));
  const pairs = [...anchors, ...distant];
  const clusters = IDW.createModel(pairs, IDW.searchRadius(pairs));
  assert.ok(clusters.estimate(1, 1));
  assert.equal(clusters.estimate(20, 1), null);
  assert.equal(IDW.createModel(anchors, 1).estimate(0.5, 0.5), null);
});

test("sparse gaps fade smoothly without changing RSSI or weakening nearby samples", () => {
  const points = [0, 4, 40, 44].flatMap(x => [0, 4].map(y => ({x, y, value: -65})));
  const radius = IDW.searchRadius(points);
  for (const model of [IDW.createModel(points, radius), IDW.createModel(points, radius, axes)]) {
    assert.equal(model.estimate(2, 2).opacity, 1);
    let previous = 1;
    for (let i = 1; i < 100; i++) {
      const sample = model.estimate(4 + 6.5 + 3.5 * i / 100, 0);
      assert.ok(Math.abs(sample.value + 65) < 1e-9);
      assert.ok(sample.opacity < previous && previous - sample.opacity < 0.016);
      previous = sample.opacity;
    }
    assert.ok(previous < 0.001);
    assert.equal(model.estimate(14, 0), null);
    assert.equal(model.estimate(22, 2), null);
    assert.ok(model.estimate(13.9, 1).opacity < 0.001);
    if (model.extended) {
      assert.ok(Math.abs(model.estimate(12.25, -1).opacity - 0.25) < 1e-9);
    }
  }
});

test("the loss of a third sample leaves no wedge inside a row of adjacent measurements", () => {
  const points = [{x: 0, y: 0, value: -50}, {x: 8, y: 0, value: -70},
    {x: 0, y: 12, value: -60}, {x: 8, y: 12, value: -60}];
  for (const radius of [6, 10]) {
    const model = IDW.createModel(points, radius, axes);
    for (let y = 0; y <= 12; y += 0.25) {
      for (let x = 0; x <= 8; x += 0.25) {
        const sample = model.estimate(x, y);
        assert.ok(sample && !sample.extended, `missing interior at ${x},${y}`);
      }
    }
    assert.equal(model.estimate(4, 0).count, 2);
    assert.ok(Math.abs(model.estimate(4, 0).value + 60) < 1e-10);
    assert.ok(model.estimate(4, -1).opacity < 1);
  }
});

test("two points or a line interpolate along the path and fade only sideways", () => {
  const points = [0, 10, 20].map(x => ({x, y: 0, value: -50 - 2*x}));
  for (const row of [points, points.slice(0, 2)]) {
    const model = IDW.createModel(row, IDW.searchRadius(row), axes, "2");
    assert.equal(model.estimate(5, 0).value, -60);
    assert.equal(model.estimate(5, 0).opacity, 1);
    assert.equal(model.estimate(5, 1).opacity, 0.5);
    assert.equal(model.estimate(5, -2), null);
  }
});
