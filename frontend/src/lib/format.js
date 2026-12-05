const timeFmt = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
  timeZoneName: 'short',
});

const shortTimeFmt = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
});

export const formatTime = (iso) => timeFmt.format(new Date(iso));
export const formatShortTime = (date) => shortTimeFmt.format(date instanceof Date ? date : new Date(date));

export function formatHours(hours) {
  const total = Math.round(hours * 60);
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (h === 0) return `${m} min`;
  return m ? `${h} h ${m} min` : `${h} h`;
}

export const formatMiles = (mi) => `${Math.round(mi).toLocaleString()} mi`;

export function toLocalInputValue(date) {
  const pad = (n) => String(n).padStart(2, '0');
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

// WMO weather codes, condensed
const WMO = [
  [0, 'Clear'],
  [3, 'Cloudy'],
  [48, 'Fog'],
  [57, 'Drizzle'],
  [67, 'Rain'],
  [77, 'Snow'],
  [82, 'Showers'],
  [86, 'Snow showers'],
  [99, 'Thunderstorm'],
];

export function describeWeather(code) {
  if (code == null) return '';
  if (code === 1 || code === 2) return 'Partly cloudy';
  const match = WMO.find(([max]) => code <= max);
  return match ? match[1] : '';
}
