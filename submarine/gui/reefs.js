// Terrain is sampled in world space. Adjacent reef cells share a single height
// field. This pass runs only when the cached chart backdrop is rebuilt.
(() => {
  'use strict';
  const clamp = (x) => Math.min(1, Math.max(0, x));
  const smooth = (x) => x * x * (3 - 2 * x);
  function field(rocks, seed) {
    const coast = new Map();
    const land = new Set(rocks.map(String));
    // A truncated inner distance transform. Within one cell, only the eight
    // surrounding rectangles can be the nearest water, including inland holes.
    for (const [x, y] of rocks) {
      const missing = [];
      for (let i = -1; i <= 1; ++i)
        for (let j = -1; j <= 1; ++j) if (!land.has([x + i, y + j].toString())) missing.push([i, j]);
      coast.set([x, y].toString(), missing);
    }
    function depth(x, y, neighbors) {
      const u = x - Math.floor(x) - 0.5,
        v = y - Math.floor(y) - 0.5;
      let best = 1;
      for (const [dx, dy] of neighbors) {
        const a = Math.max(Math.abs(u - dx) - 0.5, 0),
          b = Math.max(Math.abs(v - dy) - 0.5, 0);
        best = Math.min(best, a * a + b * b);
      }
      return Math.sqrt(best);
    }
    function hash(i, j) {
      let n = Math.imul(i, 73856093) ^ Math.imul(j, 19349663) ^ Math.imul(seed, 83492791);
      n = Math.imul(n ^ (n >>> 16), 0x7feb352d);
      n = Math.imul(n ^ (n >>> 15), 0x846ca68b);
      return ((n ^ (n >>> 16)) >>> 0) / 4294967296;
    }
    // Interpolation on a triangular lattice creates stone facets. Rotate the
    // lattice relative to the board so that ridges never line up with tile edges.
    function noise(x, y, f) {
      const a = (x * 0.86 + y * 0.5) * f,
        b = (y * 0.86 - x * 0.5) * f;
      const i = Math.floor(a),
        j = Math.floor(b),
        u = a - i,
        v = b - j;
      const mix = hash(i + 1, j) * u + hash(i, j + 1) * v;
      if (u + v <= 1) return mix + hash(i, j) * (1 - u - v);
      return hash(i + 1, j) * (1 - v) + hash(i, j + 1) * (1 - u) + hash(i + 1, j + 1) * (u + v - 1);
    }
    function height(x, y, neighbors = coast.get([Math.floor(x), Math.floor(y)].toString())) {
      if (!neighbors) return -1;
      const d = depth(x, y, neighbors);
      const medium = noise(x, y, 3.8),
        fine = noise(x, y, 10.2);
      const edge =
        d - 0.125 + 0.13 * (medium - 0.5) + 0.075 * (fine - 0.5) + 0.032 * (noise(x, y, 21) - 0.5);
      const ridge = 1 - Math.abs(2 * noise(x, y, 1.78) - 1);
      return (
        Math.min(edge, 0) +
        smooth(clamp(edge * 3.3)) * (0.12 + 0.25 * ridge + 0.13 * medium + 0.055 * fine) +
        Math.max(0, edge) * 0.15
      );
    }
    return { coast, height, hash };
  }
  function draw(c, rocks, seed, cell) {
    if (!rocks.length) return;
    const { coast, height, hash } = field(rocks, seed);
    const n = 64,
      pitch = n + 2;
    const tile = document.createElement('canvas');
    tile.width = tile.height = n;
    const pen = tile.getContext('2d'),
      img = pen.createImageData(n, n);
    const samples = new Float32Array(pitch * pitch);
    c.save();
    c.imageSmoothingEnabled = true;
    for (const [x, y] of rocks) {
      const local = coast.get([x, y].toString());
      for (let j = -1; j <= n; ++j)
        for (let i = -1; i <= n; ++i) {
          const halo = i < 0 || j < 0 || i === n || j === n;
          samples[(j + 1) * pitch + i + 1] = height(
            x + (i + 0.5) / n,
            y + (j + 0.5) / n,
            halo ? undefined : local,
          );
        }
      for (let j = 0; j < n; ++j)
        for (let i = 0; i < n; ++i) {
          const k = (j + 1) * pitch + i + 1,
            h = samples[k],
            grain = hash(x * n + i, y * n + j);
          const dx = (samples[k + 1] - samples[k - 1]) * n * 0.5;
          const dy = (samples[k + pitch] - samples[k - pitch]) * n * 0.5;
          const light = clamp((0.5 * dx + 0.72 * dy + 0.55) / Math.sqrt(dx * dx + dy * dy + 1));
          const v = clamp(0.13 + 0.65 * light + 0.46 * h + 0.09 * (grain - 0.5));
          const at = (j * n + i) * 4;
          if (h < 0) {
            const foam = clamp(1 + 23 * h) * (0.68 + grain * 0.32);
            img.data[at] = 12 + foam * 155;
            img.data[at + 1] = 141 + foam * 95;
            img.data[at + 2] = 153 + foam * 71;
            img.data[at + 3] = 255 * clamp(1 + 6 * h);
          } else {
            const t = v * v,
              warm = t * t;
            img.data[at] = 27 + 136 * t + 77 * warm;
            img.data[at + 1] = 53 + 133 * t + 52 * warm;
            img.data[at + 2] = 71 + 120 * t + 26 * warm;
            img.data[at + 3] = 255;
          }
        }
      pen.putImageData(img, 0, 0);
      c.drawImage(tile, x * cell, y * cell, cell, cell);
    }
    c.restore();
  }
  window.Reefs = { draw, field };
})();
