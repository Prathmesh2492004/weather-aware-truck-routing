import L from 'leaflet';
import { memo, useCallback, useEffect, useMemo, useState } from 'react';
import {
  CircleMarker,
  MapContainer,
  Marker,
  Pane,
  Polyline,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet';
import { describeWeather, formatHours, formatTime } from '../lib/format';
import { levelInfo, positionAt, riskRuns } from '../lib/risk';
import ForecastPanel from './ForecastPanel';
import HeatLayer from './HeatLayer';

const US_CENTER = [39.5, -98.35];
const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas';
const TILE_ATTRIBUTION = 'Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors';

// divIcons are cached so markers don't rebuild their DOM on every slider tick
const iconCache = new Map();
function cachedIcon(key, html, size) {
  if (!iconCache.has(key)) {
    iconCache.set(key, L.divIcon({ className: '', html, iconSize: [size, size], iconAnchor: [size / 2, size / 2] }));
  }
  return iconCache.get(key);
}

const pinIcon = (text, kind) => cachedIcon(`pin-${text}-${kind}`, `<div class="pin pin-${kind}">${text}</div>`, 26);

const labelIcon = (text, selected) =>
  cachedIcon(`label-${text}-${selected}`, `<div class="route-label${selected ? ' selected' : ''}">${text}</div>`, 22);

const truckIcon = (text, selected) =>
  cachedIcon(`truck-${text}-${selected}`, `<div class="truck${selected ? ' selected' : ''}">${text}</div>`, 24);

function FitToPlan({ plan }) {
  const map = useMap();
  useEffect(() => {
    if (!plan) return;
    const bounds = L.latLngBounds(plan.routes.flatMap((r) => r.path.map(([lat, lon]) => [lat, lon])));
    // leave room for the forecast panel at the bottom
    map.fitBounds(bounds, { paddingTopLeft: [40, 50], paddingBottomRight: [40, 190] });
  }, [map, plan]);
  return null;
}

function FocusCheckpoint({ focus }) {
  const map = useMap();
  useEffect(() => {
    if (focus) map.flyTo([focus.lat, focus.lon], Math.max(map.getZoom(), 8), { duration: 0.6 });
  }, [map, focus]);
  return null;
}

function CheckpointPopup({ cp, routeId }) {
  const info = levelInfo(cp.level);
  return (
    <div className="cp-popup">
      <div className="cp-popup-head">
        <strong>
          Route {routeId} · mile {Math.round(cp.mile)}
        </strong>
        <span className="pill" style={{ background: info.color }}>
          {info.label}
        </span>
      </div>
      <div>ETA {formatTime(cp.eta)}</div>
      {cp.wind_mph != null ? (
        <>
          <div>
            Wind {Math.round(cp.wind_mph)} mph, gusts {Math.round(cp.gust_mph)} mph
          </div>
          <div>
            Rain {cp.rain_in_hr.toFixed(2)} in/hr · Snow {cp.snow_in_hr.toFixed(1)} in/hr
          </div>
          <div className="muted">{describeWeather(cp.weather_code)}</div>
        </>
      ) : (
        <div className="muted">Beyond forecast range</div>
      )}
      {cp.reasons.length > 0 && <div className="cp-reason">Driven by {cp.reasons.join(', ')}</div>}
    </div>
  );
}

const RouteLayer = memo(function RouteLayer({ route, selected, onSelect }) {
  const line = useMemo(() => route.path.map(([lat, lon]) => [lat, lon]), [route]);
  const runs = useMemo(() => (selected ? riskRuns(route.path, route.checkpoints) : []), [route, selected]);
  const mid = route.path[Math.floor(route.path.length * 0.45)];
  const handlers = useMemo(() => ({ click: () => onSelect(route.id) }), [onSelect, route.id]);

  return (
    <>
      {selected ? (
        <Pane name={`route-${route.id}-sel`} style={{ zIndex: 430 }}>
          <Polyline positions={line} pathOptions={{ color: '#0b2530', weight: 10, opacity: 0.85 }} />
          {runs.map((run, i) => (
            <Polyline
              key={i}
              positions={run.points}
              pathOptions={{ color: levelInfo(run.level).color, weight: 6, opacity: 1 }}
            />
          ))}
        </Pane>
      ) : (
        <Polyline
          positions={line}
          pathOptions={{ color: '#5b6b78', weight: 4, opacity: 0.7, dashArray: '8 6' }}
          eventHandlers={handlers}
        >
          <Tooltip sticky>Route {route.id} · click to select</Tooltip>
        </Polyline>
      )}

      {route.checkpoints.map((cp) => (
        <CircleMarker
          key={cp.n}
          center={[cp.lat, cp.lon]}
          radius={selected ? 4.5 : 3}
          pane={selected ? 'markerPane' : 'overlayPane'}
          pathOptions={{
            color: '#fff',
            weight: selected ? 1.5 : 1,
            fillColor: levelInfo(cp.level).color,
            fillOpacity: selected ? 1 : 0.7,
            opacity: selected ? 1 : 0.6,
          }}
        >
          <Tooltip direction="top" offset={[0, -4]}>
            Mile {Math.round(cp.mile)} · {levelInfo(cp.level).label} · {formatTime(cp.eta)}
          </Tooltip>
          <Popup>
            <CheckpointPopup cp={cp} routeId={route.id} />
          </Popup>
        </CircleMarker>
      ))}

      {selected &&
        route.stops.map((s) => (
          <CircleMarker
            key={`${s.type}-${s.mile}`}
            center={[s.lat, s.lon]}
            radius={7}
            pane="markerPane"
            pathOptions={{ color: '#0b2530', weight: 2, fillColor: s.type === 'rest' ? '#f6c343' : '#ffffff', fillOpacity: 1 }}
          >
            <Tooltip direction="top">
              {s.type === 'rest' ? '10 h rest' : '30 min break'} at mile {Math.round(s.mile)} · {formatTime(s.start)}
            </Tooltip>
          </CircleMarker>
        ))}

      {mid && (
        <Marker
          position={[mid[0], mid[1]]}
          icon={labelIcon(route.id, selected)}
          eventHandlers={handlers}
          zIndexOffset={selected ? 500 : 0}
        />
      )}
    </>
  );
});

function TripMap({ plan, selectedId, onSelect, heat, heatLoading, heatError, focus }) {
  const [hour, setHour] = useState(0);
  const [metric, setMetric] = useState('risk');
  const [showHeat, setShowHeat] = useState(true);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    setPlaying(false);
    if (!heat) return;
    // start the slider at the actual departure time
    const offset = (new Date(heat.departure) - new Date(heat.start)) / 3600000;
    setHour(Math.max(0, offset));
  }, [heat]);

  const onHour = useCallback((h) => setHour(h), []);

  const routesInOrder = useMemo(() => {
    if (!plan) return [];
    // draw the selected route last so it sits on top
    return [...plan.routes].sort((a, b) => (a.id === selectedId) - (b.id === selectedId));
  }, [plan, selectedId]);

  const selected = plan?.routes.find((r) => r.id === selectedId);
  const departureOffset = heat ? (new Date(heat.departure) - new Date(heat.start)) / 3600000 : 0;
  const tripHour = hour - departureOffset;

  return (
    <div className="map-wrap">
      <MapContainer center={US_CENTER} zoom={4} preferCanvas zoomControl={false} fadeAnimation={false} className="map">
        <TileLayer
          attribution={TILE_ATTRIBUTION}
          url={`${ESRI}/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}`}
          maxZoom={16}
          zIndex={1}
        />
        {heat && showHeat && <HeatLayer heat={heat} metric={metric} hour={hour} />}
        <TileLayer url={`${ESRI}/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}`} maxZoom={16} zIndex={3} />

        {plan && (
          <>
            <FitToPlan plan={plan} />
            {routesInOrder.map((route) => (
              <RouteLayer key={route.id} route={route} selected={route.id === selectedId} onSelect={onSelect} />
            ))}
            <Marker position={[plan.origin.lat, plan.origin.lon]} icon={pinIcon('', 'start')}>
              <Tooltip direction="top">{plan.origin.label}</Tooltip>
            </Marker>
            <Marker position={[plan.destination.lat, plan.destination.lon]} icon={pinIcon('', 'end')}>
              <Tooltip direction="top">{plan.destination.label}</Tooltip>
            </Marker>
            {heat &&
              plan.routes.map((route) => {
                const pos = positionAt(route.path, Math.max(0, tripHour));
                return (
                  pos && (
                    <Marker
                      key={`truck-${route.id}`}
                      position={pos}
                      icon={truckIcon(route.id, route.id === selectedId)}
                      zIndexOffset={route.id === selectedId ? 1000 : 600}
                      interactive={false}
                    />
                  )
                );
              })}
          </>
        )}
        <FocusCheckpoint focus={focus} />
        {focus && selected && (
          <Popup key={`${selected.id}-${focus.n}`} position={[focus.lat, focus.lon]} offset={[0, -4]}>
            <CheckpointPopup cp={focus} routeId={selected.id} />
          </Popup>
        )}
      </MapContainer>

      {plan && (
        <ForecastPanel
          heat={heat}
          loading={heatLoading}
          error={heatError}
          hour={hour}
          onHour={onHour}
          metric={metric}
          onMetric={setMetric}
          visible={showHeat}
          onVisible={setShowHeat}
          playing={playing}
          onPlaying={setPlaying}
          arrivalHour={selected ? selected.total_hours + departureOffset : null}
        />
      )}

      {plan && selected && heat && (
        <div className="trip-clock">
          {tripHour < 0
            ? `Departs in ${formatHours(-tripHour)}`
            : tripHour >= selected.total_hours
              ? `Route ${selected.id} has arrived`
              : `Route ${selected.id}: ${formatHours(tripHour)} into the trip`}
        </div>
      )}
    </div>
  );
}

export default TripMap;
