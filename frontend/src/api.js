const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    });
  } catch {
    throw new Error('Could not reach the server. Check your connection and try again.');
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(errorMessage(body) || `Request failed (${res.status})`);
  return body;
}

// DRF returns either {detail: "..."} or {field: ["..."]}
function errorMessage(body) {
  if (!body || typeof body !== 'object') return null;
  if (body.detail) return body.detail;
  const [field, messages] = Object.entries(body)[0] || [];
  if (!field) return null;
  const text = Array.isArray(messages) ? messages[0] : String(messages);
  return `${field.replace(/_/g, ' ')}: ${text}`;
}

export function searchPlaces(query, signal) {
  return request(`/api/geocode/?q=${encodeURIComponent(query)}`, { signal }).then((r) => r.results);
}

export function planTrip(payload) {
  return request('/api/trips/plan/', { method: 'POST', body: JSON.stringify(payload) });
}

export function fetchHeatmap(payload) {
  return request('/api/trips/heatmap/', { method: 'POST', body: JSON.stringify(payload) });
}
