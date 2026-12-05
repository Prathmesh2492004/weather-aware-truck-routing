import { useEffect, useRef } from 'react';
import { formatShortTime } from '../lib/format';
import { METRICS, legendGradient } from '../lib/heatScales';

const HOURS_PER_SECOND = 3;

export default function ForecastPanel({
  heat,
  loading,
  error,
  hour,
  onHour,
  metric,
  onMetric,
  visible,
  onVisible,
  playing,
  onPlaying,
  arrivalHour,
}) {
  const frameRef = useRef(0);
  const hourRef = useRef(hour);
  hourRef.current = hour;

  useEffect(() => {
    if (!playing || !heat) return undefined;
    let last = performance.now();
    const tick = (now) => {
      const next = hourRef.current + ((now - last) / 1000) * HOURS_PER_SECOND;
      last = now;
      onHour(next > heat.hours ? 0 : next);
      frameRef.current = requestAnimationFrame(tick);
    };
    frameRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameRef.current);
  }, [playing, heat, onHour]);

  if (!heat) {
    return (
      <div className="forecast-panel">
        <span className="muted">{error || (loading ? 'Loading corridor forecast...' : '')}</span>
      </div>
    );
  }

  const start = new Date(heat.start);
  const at = new Date(start.getTime() + hour * 3600 * 1000);
  const ticks = [0, 6, 12, 18, 24, 30, 36, 42, 48];
  const info = METRICS[metric];

  return (
    <div className="forecast-panel">
      <div className="forecast-top">
        <button
          type="button"
          className="icon-btn"
          onClick={() => onPlaying(!playing)}
          aria-label={playing ? 'Pause' : 'Play'}
          title={playing ? 'Pause' : 'Play forecast'}
        >
          {playing ? '❚❚' : '▶'}
        </button>
        <div className="forecast-time">
          <strong>{formatShortTime(at)}</strong>
          <span className="muted"> · +{Math.floor(hour)} h</span>
        </div>
        <div className="segmented small" role="radiogroup" aria-label="Heatmap layer">
          {Object.entries(METRICS).map(([key, m]) => (
            <button
              key={key}
              type="button"
              role="radio"
              aria-checked={metric === key}
              className={metric === key ? 'on' : ''}
              onClick={() => onMetric(key)}
            >
              {m.label}
            </button>
          ))}
        </div>
        <label className="check small">
          <input type="checkbox" checked={visible} onChange={(e) => onVisible(e.target.checked)} />
          Heatmap
        </label>
      </div>

      <div className="slider-wrap">
        <input
          type="range"
          min="0"
          max={heat.hours}
          step="0.1"
          value={hour}
          onChange={(e) => {
            onPlaying(false);
            onHour(Number(e.target.value));
          }}
          aria-label="Forecast hour"
        />
        {arrivalHour != null && arrivalHour <= heat.hours && (
          <span className="arrival-tick" style={{ left: `${(arrivalHour / heat.hours) * 100}%` }} title="Arrival" />
        )}
        <div className="ticks">
          {ticks.map((t) => (
            <span key={t} style={{ left: `${(t / heat.hours) * 100}%` }}>
              {t}h
            </span>
          ))}
        </div>
      </div>

      <div className="legend">
        <span className="legend-bar" style={{ background: legendGradient(metric) }} />
        <div className="legend-labels">
          {info.legend.map((l) => (
            <span key={l}>{l}</span>
          ))}
        </div>
        {info.unit && <span className="legend-unit">{info.unit}</span>}
      </div>
    </div>
  );
}
