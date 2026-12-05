import { useCallback, useState } from 'react';
import { fetchHeatmap, planTrip } from './api';
import CheckpointTable from './components/CheckpointTable';
import RouteCards from './components/RouteCards';
import TripForm from './components/TripForm';
import TripMap from './components/TripMap';

const HEATMAP_POINTS_PER_ROUTE = 250;

function thin(path, max) {
  const step = Math.max(1, Math.ceil(path.length / max));
  const out = path.filter((_, i) => i % step === 0).map(([lat, lon]) => [lat, lon]);
  const last = path[path.length - 1];
  out.push([last[0], last[1]]);
  return out;
}

export default function App() {
  const [plan, setPlan] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [heat, setHeat] = useState(null);
  const [heatLoading, setHeatLoading] = useState(false);
  const [heatError, setHeatError] = useState(null);
  const [focus, setFocus] = useState(null);

  const loadHeatmap = useCallback(async (result, request) => {
    setHeatLoading(true);
    setHeatError(null);
    try {
      const data = await fetchHeatmap({
        paths: result.routes.map((r) => thin(r.path, HEATMAP_POINTS_PER_ROUTE)),
        departure: request.departure,
        load_lb: request.load_lb,
      });
      setHeat(data);
    } catch (err) {
      setHeatError(`Heatmap unavailable: ${err.message}`);
    } finally {
      setHeatLoading(false);
    }
  }, []);

  const submit = useCallback(
    async (request) => {
      setLoading(true);
      setError(null);
      setHeat(null);
      setFocus(null);
      try {
        const result = await planTrip(request);
        setPlan(result);
        setSelectedId(result.recommended);
        loadHeatmap(result, request);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    },
    [loadHeatmap],
  );

  const selected = plan?.routes.find((r) => r.id === selectedId);
  const recommended = plan?.routes.find((r) => r.id === plan.recommended);

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <h1>Weather-Aware Truck Routing</h1>
          <p>Compare routes by forecast risk at the time your truck actually gets there.</p>
        </header>

        <TripForm onSubmit={submit} loading={loading} />

        {error && <div className="alert error">{error}</div>}

        {plan && (
          <section className="results">
            <div className="recommendation">
              <div className="rec-label">Recommended</div>
              <div className="rec-route">
                Route {plan.recommended}
                {recommended?.roads.length > 0 && <span> via {recommended.roads.join(', ')}</span>}
              </div>
              <p>{plan.reason}</p>
            </div>

            {plan.warnings.map((w) => (
              <div key={w} className="alert warn">
                {w}
              </div>
            ))}

            <RouteCards plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
            {selected && <CheckpointTable route={selected} windBasis={plan.wind_basis} onFocus={setFocus} />}

            <p className="footnote">
              Wind is rated on {plan.wind_basis === 'gust' ? 'the higher of sustained wind and gusts' : 'sustained wind'}.
              Load {plan.load_lb.toLocaleString()} lb. Forecasts from Open-Meteo on a ~{plan.weather_grid_miles} mi
              grid, routes from OSRM (car times capped at truck speed).
            </p>
          </section>
        )}

        {!plan && !loading && (
          <div className="empty">
            <p>Pick an origin, destination, departure time and load to compare up to three routes.</p>
            <ul>
              <li>Weather is sampled every 10, 25 or 50 miles at the truck's ETA.</li>
              <li>Heavier loads raise the risk in strong wind.</li>
              <li>The map slider plays the corridor forecast 48 hours ahead.</li>
            </ul>
          </div>
        )}
      </aside>

      <main className="main">
        <TripMap
          plan={plan}
          selectedId={selectedId}
          onSelect={setSelectedId}
          heat={heat}
          heatLoading={heatLoading}
          heatError={heatError}
          focus={focus}
        />
        {loading && (
          <div className="map-loading">
            <div className="spinner" />
            Finding routes and checking forecasts at each checkpoint...
          </div>
        )}
      </main>
    </div>
  );
}
