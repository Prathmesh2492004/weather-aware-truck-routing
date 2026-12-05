import { useState } from 'react';
import { toLocalInputValue } from '../lib/format';
import PlaceInput from './PlaceInput';

const INTERVALS = [10, 25, 50];

function nextQuarterHour() {
  const d = new Date();
  d.setMinutes(Math.ceil((d.getMinutes() + 1) / 15) * 15, 0, 0);
  return d;
}

export default function TripForm({ onSubmit, loading }) {
  const [origin, setOrigin] = useState({ label: 'Chicago, Illinois', lat: 41.8755616, lon: -87.6244212 });
  const [destination, setDestination] = useState({ label: 'Denver, Colorado', lat: 39.7392364, lon: -104.984862 });
  const [departure, setDeparture] = useState(() => toLocalInputValue(nextQuarterHour()));
  const [load, setLoad] = useState(38000);
  const [checkEvery, setCheckEvery] = useState(25);
  const [restBreaks, setRestBreaks] = useState(true);

  const now = new Date();
  const maxDate = new Date(now.getTime() + 7 * 24 * 3600 * 1000);

  const submit = (e) => {
    e.preventDefault();
    onSubmit({
      origin,
      destination,
      departure: new Date(departure).toISOString(),
      load_lb: Number(load),
      interval_miles: checkEvery,
      rest_breaks: restBreaks,
    });
  };

  const swap = () => {
    setOrigin(destination);
    setDestination(origin);
  };

  return (
    <form className="trip-form" onSubmit={submit}>
      <div className="places">
        <PlaceInput label="Origin" value={origin} onChange={setOrigin} placeholder="City, address or lat,lon" />
        <button type="button" className="swap" onClick={swap} title="Swap origin and destination" aria-label="Swap">
          ⇅
        </button>
        <PlaceInput label="Destination" value={destination} onChange={setDestination} placeholder="City, address or lat,lon" />
      </div>

      <div className="row">
        <label className="field">
          <span className="field-label">Departure</span>
          <input
            type="datetime-local"
            value={departure}
            min={toLocalInputValue(new Date(now.getTime() - 30 * 60 * 1000))}
            max={toLocalInputValue(maxDate)}
            onChange={(e) => setDeparture(e.target.value)}
            required
          />
        </label>
        <label className="field">
          <span className="field-label">Load weight</span>
          <div className="input-suffix">
            <input
              type="number"
              min="0"
              max="120000"
              step="500"
              value={load}
              onChange={(e) => setLoad(e.target.value)}
              required
            />
            <span>lb</span>
          </div>
        </label>
      </div>

      <div className="row align-end">
        <div className="field">
          <span className="field-label">Weather check every</span>
          <div className="segmented" role="radiogroup">
            {INTERVALS.map((mi) => (
              <button
                key={mi}
                type="button"
                role="radio"
                aria-checked={checkEvery === mi}
                className={checkEvery === mi ? 'on' : ''}
                onClick={() => setCheckEvery(mi)}
              >
                {mi} mi
              </button>
            ))}
          </div>
        </div>
        <label className="check" title="30 min break after 8 h of driving, 10 h off after 11 h">
          <input type="checkbox" checked={restBreaks} onChange={(e) => setRestBreaks(e.target.checked)} />
          HOS rest breaks
        </label>
      </div>

      <button className="primary" type="submit" disabled={loading}>
        {loading ? 'Checking routes and forecasts...' : 'Find safest route'}
      </button>
    </form>
  );
}
