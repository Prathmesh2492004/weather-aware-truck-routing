export const LEVELS = ['low', 'moderate', 'high', 'severe', 'no_travel'];

export const LEVEL_INFO = {
  low: { label: 'Low', color: '#2f9e6b' },
  moderate: { label: 'Moderate', color: '#e0b100' },
  high: { label: 'High', color: '#ef7d22' },
  severe: { label: 'Severe', color: '#d63a3a' },
  no_travel: { label: 'No Travel', color: '#6b2fa3' },
  unknown: { label: 'No data', color: '#9aa4ad' },
};

export const levelInfo = (level) => LEVEL_INFO[level] || LEVEL_INFO.unknown;

/**
 * Splits a route path into runs that share the same checkpoint risk level, so
 * the selected route can be drawn in risk colors. Each checkpoint stands for
 * the road halfway to its neighbours, which matches how the backend counts miles.
 */
export function riskRuns(path, checkpoints) {
  if (!path.length || !checkpoints.length) return [];
  const bounds = checkpoints.map((cp, i) => {
    const next = checkpoints[i + 1];
    return next ? (cp.mile + next.mile) / 2 : Infinity;
  });

  const runs = [];
  let c = 0;
  let current = { level: checkpoints[0].level, points: [] };
  for (let i = 0; i < path.length; i++) {
    const [lat, lon, mile] = path[i];
    while (mile > bounds[c]) c++;
    const level = checkpoints[c].level;
    if (level !== current.level) {
      current.points.push([lat, lon]);
      runs.push(current);
      current = { level, points: [] };
    }
    current.points.push([lat, lon]);
  }
  runs.push(current);
  return runs.filter((r) => r.points.length > 1);
}

/** Where the truck is `hours` after departure, interpolated along the path. */
export function positionAt(path, hours) {
  if (!path.length) return null;
  if (hours <= path[0][3]) return [path[0][0], path[0][1]];
  const last = path[path.length - 1];
  if (hours >= last[3]) return [last[0], last[1]];

  let lo = 0;
  let hi = path.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (path[mid][3] <= hours) lo = mid;
    else hi = mid;
  }
  const a = path[lo];
  const b = path[hi];
  const span = b[3] - a[3];
  const t = span > 0 ? (hours - a[3]) / span : 0;
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
}
