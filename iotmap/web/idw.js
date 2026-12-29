"use strict";

const IDW = (() => {
  function searchRadius(points) {
    const nearest = [];
    for (const point of points) {
      let minimum = Infinity;
      for (const neighbor of points) {
        const distance = Math.hypot(point.x - neighbor.x, point.y - neighbor.y);
        if (distance > 0) minimum = Math.min(minimum, distance);
      }
      if (Number.isFinite(minimum)) nearest.push(minimum);
    }
    nearest.sort((a, b) => a - b);
    if (!nearest.length) return 0;
    const median = (nearest[Math.floor((nearest.length - 1) / 2)] + nearest[Math.floor(nearest.length / 2)]) / 2;
    return 2.5 * median;
  }

  function cross(a, b, x, y) {
    return (b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x);
  }

  function halfHull(sorted) {
    const half = [];
    for (const point of sorted) {
      while (half.length >= 2 && cross(half.at(-2), half.at(-1), point.x, point.y) <= 0) half.pop();
      half.push(point);
    }
    return half.slice(0, -1);
  }

  function coreModel(points, radius) {
    if (points.length < 3 || !(radius > 0)) return null;
    const sorted = points.slice().sort((a, b) => a.x - b.x || a.y - b.y);
    const hull = [...halfHull(sorted), ...halfHull(sorted.reverse())];
    if (hull.length < 3) return null;
    const bounds = {
      left: Math.min(...hull.map(point => point.x)), right: Math.max(...hull.map(point => point.x)),
      top: Math.min(...hull.map(point => point.y)), bottom: Math.max(...hull.map(point => point.y)),
    };
    // Let neighbouring samples overlap in sparse rows without connecting
    // isolated measurements across arbitrarily large gaps.
    const support = points.map(point => {
      let nearest = Infinity;
      for (const other of points) {
        const distance = Math.hypot(point.x - other.x, point.y - other.y);
        if (distance > 0) nearest = Math.min(nearest, distance);
      }
      const isolated = nearest > 2 * radius;
      const local = isolated ? radius : Math.max(radius, 1.25 * nearest);
      return {point, local, squared: local * local, isolated};
    });

    function estimate(x, y, withReach = false) {
      if (x < bounds.left || x > bounds.right || y < bounds.top || y > bounds.bottom) return null;
      for (let i = 0; i < hull.length; i++) {
        if (cross(hull[i], hull[(i + 1) % hull.length], x, y) < -1e-8) return null;
      }
      let sum = 0;
      let weightedReach = 0;
      let weights = 0;
      let count = 0;
      let nearestFraction = 1;
      for (const {point, local, squared, isolated} of support) {
        const distanceSquared = (point.x - x) ** 2 + (point.y - y) ** 2;
        if (distanceSquared < 1e-12) return { value: point.value, count: 1, reach: point.reach };
        if (distanceSquared >= squared) continue;
        const fraction = Math.sqrt(distanceSquared) / local;
        if (!isolated) nearestFraction = Math.min(nearestFraction, fraction);
        const weight = (1 - fraction) ** 2 / distanceSquared;
        sum += weight * point.value;
        if (withReach) weightedReach += weight * point.reach;
        weights += weight;
        count += 1;
      }
      if (!count || nearestFraction >= 1) return null;
      // Normalizing IDW weights preserves the last sample's full colour.
      // Fade coverage separately, only where every nearby sample is near
      // the end of its support. Keep the interpolated signal unchanged.
      const opacity = nearestFraction <= 0.65 ? 1 : fade((nearestFraction - 0.65) / 0.35);
      const result = {value: sum / weights, count, opacity};
      if (withReach) result.reach = weightedReach / weights;
      return result;
    }

    return { hull, bounds, estimate };
  }

  function createModel(points, radius, axes, reach = "auto") {
    if (!points.length || !axes || reach === "0") return coreModel(points, radius);
    const [[a, b], [c, d]] = axes;
    const det = Math.abs(a * d - b * c);
    if (!(det > 0)) return coreModel(points, radius);
    const metres = points.map(({x, y}) => ({x: a*x + c*y, y: b*x + d*y}));
    // searchRadius is 2.5 times the median nearest-neighbour distance.
    const halfSpacing = searchRadius(metres) / 5 || Infinity;
    const anchors = points.map(point => ({...point, reach: reach === "auto"
      ? Math.min(halfSpacing, point.indoor ? 2 : 5) : Number(reach)}));
    const core = coreModel(anchors, radius);
    const maxReach = Math.max(...anchors.map(p => p.reach));
    if (!(maxReach > 0)) return core;
    // The inverse affine map takes a metric circle to an ellipse in the image.
    const padX = maxReach * Math.hypot(c, d) / det;
    const padY = maxReach * Math.hypot(a, b) / det;
    const bounds = {
      left: Math.min(...points.map(p => p.x)) - padX,
      right: Math.max(...points.map(p => p.x)) + padX,
      top: Math.min(...points.map(p => p.y)) - padY,
      bottom: Math.max(...points.map(p => p.y)) + padY,
    };
    // Collinear measurements have no polygon. Fade across the line, not
    // along the segments between neighbouring samples.
    const path = core ? core.hull : [...anchors].sort((p, q) => p.x - q.x || p.y - q.y);
    const edges = [];
    for (let i = 0; i < (core ? path.length : path.length - 1); i++) {
      const p = path[i], q = path[(i + 1) % path.length];
      const dx = q.x - p.x, dy = q.y - p.y;
      if (!core && Math.hypot(dx, dy) > 2 * radius) continue;
      const u = a*dx + c*dy, v = b*dx + d*dy;
      edges.push({p, q, dx, dy, u, v, length2: u*u + v*v});
    }

    function estimate(x, y) {
      const inside = core?.estimate(x, y);
      if (inside) return inside;
      // Continue a supported boundary's colour along its outward normal.
      // Do not fill holes where IDW has insufficient local support.
      let nearest = maxReach ** 2, boundary = null;
      for (const {p, q, dx, dy, u, v, length2} of edges) {
        const rx = x - p.x, ry = y - p.y;
        if (core && dx*ry - dy*rx >= 0) continue;
        const east = a*rx + c*ry, north = b*rx + d*ry;
        const t = (east*u + north*v) / length2;
        if (t <= 0 || t >= 1) continue;
        const distance2 = (east-t*u)**2 + (north-t*v)**2;
        if (distance2 < nearest) {
          nearest = distance2;
          boundary = {x: p.x + t*dx, y: p.y + t*dy, p, q, t};
        }
      }
      let edge = null;
      if (boundary && core) edge = core.estimate(boundary.x, boundary.y, true);
      else if (boundary) {
        const {p, q, t} = boundary;
        const w = t*t / (t*t + (1-t)**2);
        edge = {value: p.value + w*(q.value - p.value), count: 2,
          reach: p.reach + w*(q.reach - p.reach)};
      }
      if (edge && nearest < edge.reach ** 2) {
        return {...edge, opacity: (edge.opacity ?? 1) * fade(Math.sqrt(nearest) / edge.reach), extended: true};
      }
      let sum = 0, weights = 0, opacity = 0, count = 0;
      for (const p of anchors) {
        const dx = x - p.x, dy = y - p.y;
        const distance2 = (a*dx + c*dy)**2 + (b*dx + d*dy)**2;
        if (distance2 >= p.reach ** 2) continue;
        if (distance2 === 0) return {value: p.value, count: 1};
        const alpha = fade(Math.sqrt(distance2) / p.reach);
        const weight = alpha / distance2;
        sum += weight * p.value;
        weights += weight;
        count++;
        opacity = Math.max(opacity, alpha);
      }
      return weights ? {value: sum / weights, count, opacity, extended: true} : null;
    }
    return {bounds, estimate, extended: true};
  }

  function fade(t) {
    return (1 - t) ** 2 * (1 + 2*t);
  }

  return { searchRadius, createModel };
})();
