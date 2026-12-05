import { memo } from 'react';
import { formatHours, formatMiles, formatTime } from '../lib/format';
import { LEVELS, levelInfo } from '../lib/risk';

function RiskBar({ score, distance }) {
  const parts = [...LEVELS.map((lvl) => [lvl, score.miles_by_level[lvl]]), ['unknown', score.unknown_miles]];
  return (
    <div className="risk-bar" aria-hidden="true">
      {parts
        .filter(([, mi]) => mi > 0)
        .map(([lvl, mi]) => (
          <span
            key={lvl}
            style={{ width: `${(mi / distance) * 100}%`, background: levelInfo(lvl).color }}
            title={`${levelInfo(lvl).label}: ${Math.round(mi)} mi`}
          />
        ))}
    </div>
  );
}

function RouteCard({ route, recommended, selected, onSelect }) {
  const { score } = route;
  const worst = levelInfo(score.worst);
  return (
    <button
      type="button"
      className={`route-card${selected ? ' selected' : ''}${recommended ? ' recommended' : ''}`}
      onClick={() => onSelect(route.id)}
      aria-pressed={selected}
    >
      <div className="route-card-head">
        <span className="route-letter">{route.id}</span>
        <div className="route-title">
          <strong>{route.roads.length ? `via ${route.roads.join(', ')}` : `Route ${route.id}`}</strong>
          <span className="muted">
            {formatMiles(route.distance_miles)} · {formatHours(route.drive_hours)} driving
          </span>
        </div>
        {recommended ? <span className="badge best">Recommended</span> : <span className="rank">#{route.rank}</span>}
      </div>

      <RiskBar score={score} distance={route.distance_miles} />

      <dl className="route-stats">
        <div>
          <dt>Severe</dt>
          <dd>{formatMiles(score.severe_miles)}</dd>
        </div>
        <div>
          <dt>High</dt>
          <dd>{formatMiles(score.high_miles)}</dd>
        </div>
        <div>
          <dt>Avg risk</dt>
          <dd>{score.average_risk.toFixed(2)}</dd>
        </div>
        <div>
          <dt>Worst</dt>
          <dd style={{ color: worst.color }}>{worst.label}</dd>
        </div>
      </dl>
      <div className="route-eta">
        Arrives <strong>{formatTime(route.arrival)}</strong>
        <span className="muted"> · {formatHours(route.total_hours)} total</span>
        {route.stops.length > 0 && (
          <span className="muted"> · {route.stops.length} stop{route.stops.length > 1 ? 's' : ''}</span>
        )}
      </div>
    </button>
  );
}

function RouteCards({ plan, selectedId, onSelect }) {
  return (
    <div className="route-cards">
      {plan.routes.map((route) => (
        <RouteCard
          key={route.id}
          route={route}
          recommended={route.id === plan.recommended}
          selected={route.id === selectedId}
          onSelect={onSelect}
        />
      ))}
    </div>
  );
}

export default memo(RouteCards);
