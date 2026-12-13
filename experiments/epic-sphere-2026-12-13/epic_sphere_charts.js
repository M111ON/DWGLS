/* epic_sphere_charts.js - cell centres + per-cell covering radius for each
 * equal-area chart of the 20736 address. No dependencies; usable from the
 * browser (window.EpicCharts) and from node (require/globalThis) so the numbers
 * can be checked against the Python probes.
 *
 * Each chart returns { name, count, pos: Float32Array(3n), rad: Float32Array(n) }
 * where rad[i] is the covering radius in degrees (farthest corner of cell i from
 * its centre) - the honest worst-case error of that cell.
 */
(function (root) {
  var TAU = Math.PI * 2;

  function norm(v) {
    var L = Math.hypot(v[0], v[1], v[2]);
    return [v[0] / L, v[1] / L, v[2] / L];
  }

  function angDeg(a, b) {
    var d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    d = Math.max(-1, Math.min(1, d));
    return Math.acos(d) * 180 / Math.PI;
  }

  function put(pos, rad, m, c, r) {
    pos[3 * m] = c[0]; pos[3 * m + 1] = c[1]; pos[3 * m + 2] = c[2];
    rad[m] = r;
    return m + 1;
  }

  /* ---------------------------------------------------------- lat-long --- */
  function latlong(nlat, nlon) {
    nlat = nlat || 144; nlon = nlon || 144;
    var n = nlat * nlon, pos = new Float32Array(3 * n), rad = new Float32Array(n), m = 0;
    for (var i = 0; i < nlat; i++) {
      var zc = 1 - 2 * (i + 0.5) / nlat, rc = Math.sqrt(Math.max(0, 1 - zc * zc));
      for (var j = 0; j < nlon; j++) {
        var ac = (j + 0.5) / nlon * TAU;
        var c = [rc * Math.cos(ac), rc * Math.sin(ac), zc], best = 0;
        var zs = [1 - 2 * i / nlat, 1 - 2 * (i + 1) / nlat];
        var as = [j / nlon * TAU, (j + 1) / nlon * TAU];
        for (var a = 0; a < 2; a++) for (var b = 0; b < 2; b++) {
          var rr = Math.sqrt(Math.max(0, 1 - zs[a] * zs[a]));
          var q = [rr * Math.cos(as[b]), rr * Math.sin(as[b]), zs[a]];
          best = Math.max(best, angDeg(c, q));
        }
        m = put(pos, rad, m, c, best);
      }
    }
    return { name: 'lat-long ' + nlat + 'x' + nlon, count: n, pos: pos, rad: rad };
  }

  /* ------------------------------------------------------ cube-sphere --- */
  function cubeDir(face, u, v) {
    var ue = Math.tan(u * Math.PI / 4), ve = Math.tan(v * Math.PI / 4), p;
    if (face === 0) p = [1, ue, ve];
    else if (face === 1) p = [-1, ue, ve];
    else if (face === 2) p = [ue, 1, ve];
    else if (face === 3) p = [ue, -1, ve];
    else if (face === 4) p = [ue, ve, 1];
    else p = [ue, ve, -1];
    return norm(p);
  }

  function cube(k) {
    k = k || 64;
    var n = 6 * k * k, pos = new Float32Array(3 * n), rad = new Float32Array(n), m = 0;
    for (var f = 0; f < 6; f++) {
      for (var a = 0; a < k; a++) {
        var u0 = -1 + 2 * a / k, u1 = u0 + 2 / k, uc = (u0 + u1) / 2;
        for (var b = 0; b < k; b++) {
          var v0 = -1 + 2 * b / k, v1 = v0 + 2 / k, vc = (v0 + v1) / 2;
          var c = cubeDir(f, uc, vc), best = 0;
          for (var uu = 0; uu < 2; uu++) for (var vv = 0; vv < 2; vv++) {
            best = Math.max(best, angDeg(c, cubeDir(f, uu ? u1 : u0, vv ? v1 : v0)));
          }
          m = put(pos, rad, m, c, best);
        }
      }
    }
    return { name: 'cube-sphere k=' + k, count: n, pos: pos, rad: rad };
  }

  /* --------------------------------------------------------- icosphere --- */
  function icosphere(level) {
    var t = (1 + Math.sqrt(5)) / 2;
    var verts = [[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0],
                 [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
                 [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]].map(norm);
    var faces = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
                 [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
                 [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
                 [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]];
    for (var l = 0; l < (level || 5); l++) {
      var cache = new Map(), nf = [];
      var mid = function (a, b) {
        var key = a < b ? a + '_' + b : b + '_' + a, m = cache.get(key);
        if (m === undefined) {
          m = verts.length;
          verts.push(norm([verts[a][0] + verts[b][0],
                           verts[a][1] + verts[b][1],
                           verts[a][2] + verts[b][2]]));
          cache.set(key, m);
        }
        return m;
      };
      for (var fi = 0; fi < faces.length; fi++) {
        var A = faces[fi][0], B = faces[fi][1], C = faces[fi][2];
        var ab = mid(A, B), bc = mid(B, C), ca = mid(C, A);
        nf.push([A, ab, ca], [B, bc, ab], [C, ca, bc], [ab, bc, ca]);
      }
      faces = nf;
    }
    return { verts: verts, faces: faces };
  }

  function ico(level) {
    var mesh = icosphere(level || 5), F = mesh.faces, V = mesh.verts;
    var n = F.length, pos = new Float32Array(3 * n), rad = new Float32Array(n);
    for (var f = 0; f < n; f++) {
      var a = V[F[f][0]], b = V[F[f][1]], c = V[F[f][2]];
      var cen = norm([(a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3, (a[2] + b[2] + c[2]) / 3]);
      var r = Math.max(angDeg(cen, a), angDeg(cen, b), angDeg(cen, c));
      put(pos, rad, f, cen, r);
    }
    return { name: 'icosphere L' + level, count: n, pos: pos, rad: rad };
  }

  /* --------------------------------------------------- golden-angle --- */
  function golden(n) {
    n = n || 20736;
    var pos = new Float32Array(3 * n), rad = new Float32Array(n);
    var ga = Math.PI * (3 - Math.sqrt(5));
    for (var k = 0; k < n; k++) {
      var z = (2 * k + 1) / n - 1, r = Math.sqrt(Math.max(0, 1 - z * z)), th = k * ga;
      pos[3 * k] = r * Math.cos(th); pos[3 * k + 1] = r * Math.sin(th); pos[3 * k + 2] = z;
    }
    /* no cells, so no per-cell radius: sample the covering radius instead.
       consecutive spiral points are NOT neighbours (the order jumps by the
       golden angle), so k+-1 would be wrong. Points are sorted by z so each
       query only scans the z-window that could hold a closer point. */
    var order = new Int32Array(n), zs = new Float32Array(n);
    for (k = 0; k < n; k++) order[k] = k;
    order.sort(function (a, b) { return pos[3 * a + 2] - pos[3 * b + 2]; });
    for (k = 0; k < n; k++) zs[k] = pos[3 * order[k] + 2];
    function lower(z) {
      var lo = 0, hi = n;
      while (lo < hi) { var mid = (lo + hi) >> 1; if (zs[mid] < z) lo = mid + 1; else hi = mid; }
      return lo;
    }
    var worst = 0, rng = 12345, DEG = 180 / Math.PI;
    for (var q = 0; q < 8192; q++) {
      rng = (rng * 1103515245 + 12345) & 0x7fffffff;
      var u = rng / 0x7fffffff * 2 - 1;
      rng = (rng * 1103515245 + 12345) & 0x7fffffff;
      var a = rng / 0x7fffffff * TAU, rr = Math.sqrt(Math.max(0, 1 - u * u));
      var dx = rr * Math.cos(a), dy = rr * Math.sin(a), dz = u;
      var best = 180, win = 0.02;
      for (;;) {
        var lo = lower(dz - win), hi = lower(dz + win);
        best = 180;
        for (var t = lo; t < hi; t++) {
          var kk = order[t];
          var dot = dx * pos[3 * kk] + dy * pos[3 * kk + 1] + dz * pos[3 * kk + 2];
          var av = Math.acos(Math.max(-1, Math.min(1, dot))) * DEG;
          if (av < best) best = av;
        }
        if (best < Math.asin(Math.min(1, win)) * DEG || win > 1.5) break;
        win *= 2;
      }
      if (best > worst) worst = best;
    }
    for (k = 0; k < n; k++) rad[k] = worst;
    return { name: 'golden-angle ' + n + ' · covering ' + worst.toFixed(3) + ' deg (sampled)',
             count: n, pos: pos, rad: rad };
  }

  root.EpicCharts = { latlong: latlong, cube: cube, ico: ico, golden: golden };
})(typeof window !== 'undefined' ? window : globalThis);
