// Colour ramps for the corridor heatmap. Stops line up with the risk table so
// the legend reads the same way as the checkpoint colours.

const ramp = (stops) => stops.map(([value, hex, alpha]) => ({ value, rgb: hexToRgb(hex), alpha }));

function hexToRgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export const METRICS = {
  risk: {
    label: 'Risk',
    unit: '',
    stops: ramp([
      [0, '#2f9e6b', 0.22],
      [1, '#e0b100', 0.5],
      [2, '#ef7d22', 0.6],
      [3, '#d63a3a', 0.68],
      [4, '#6b2fa3', 0.75],
    ]),
    legend: ['Low', 'Moderate', 'High', 'Severe', 'No Travel'],
  },
  wind: {
    label: 'Wind',
    unit: 'mph',
    stops: ramp([
      [0, '#6fb7d9', 0.08],
      [15, '#6fb7d9', 0.3],
      [25, '#e0b100', 0.5],
      [35, '#ef7d22', 0.6],
      [45, '#d63a3a', 0.68],
      [55, '#6b2fa3', 0.75],
    ]),
    legend: ['0', '15', '25', '35', '45', '55+'],
  },
  rain: {
    label: 'Rain',
    unit: 'in/hr',
    stops: ramp([
      [0, '#4a90d9', 0],
      [0.01, '#7fb6ea', 0.3],
      [0.1, '#3a7bd5', 0.5],
      [0.25, '#1f4fb0', 0.6],
      [0.5, '#7a2fb3', 0.68],
      [1, '#c2188f', 0.75],
    ]),
    legend: ['0', '.01', '.10', '.25', '.50', '1+'],
  },
  snow: {
    label: 'Snow',
    unit: 'in/hr',
    stops: ramp([
      [0, '#9fd3f0', 0],
      [0.05, '#bfe3f7', 0.35],
      [0.5, '#5fb0e5', 0.55],
      [1, '#2f6fc0', 0.62],
      [2, '#5a2fb3', 0.7],
      [3, '#b0168a', 0.78],
    ]),
    legend: ['0', '.05', '.5', '1', '2', '3+'],
  },
};

/** RGBA (0-255) for a value on a metric's ramp. */
export function colorFor(metric, value) {
  const stops = METRICS[metric].stops;
  if (value <= stops[0].value) return [...stops[0].rgb, stops[0].alpha * 255];
  for (let i = 1; i < stops.length; i++) {
    const b = stops[i];
    if (value <= b.value) {
      const a = stops[i - 1];
      const t = (value - a.value) / (b.value - a.value);
      return [
        a.rgb[0] + (b.rgb[0] - a.rgb[0]) * t,
        a.rgb[1] + (b.rgb[1] - a.rgb[1]) * t,
        a.rgb[2] + (b.rgb[2] - a.rgb[2]) * t,
        (a.alpha + (b.alpha - a.alpha) * t) * 255,
      ];
    }
  }
  const last = stops[stops.length - 1];
  return [...last.rgb, last.alpha * 255];
}

export function legendGradient(metric) {
  const stops = METRICS[metric].stops;
  const parts = stops.map((s, i) => {
    const [r, g, b] = s.rgb;
    return `rgba(${r},${g},${b},${Math.max(s.alpha, 0.25) + 0.25}) ${(i / (stops.length - 1)) * 100}%`;
  });
  return `linear-gradient(90deg, ${parts.join(', ')})`;
}
