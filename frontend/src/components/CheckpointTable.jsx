import { memo } from 'react';
import { describeWeather, formatShortTime } from '../lib/format';
import { levelInfo } from '../lib/risk';

function CheckpointTable({ route, windBasis, onFocus }) {
  return (
    <div className="checkpoints">
      <div className="section-title">
        Route {route.id} checkpoints <span className="muted">({route.checkpoints.length})</span>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Mile</th>
              <th>ETA</th>
              <th title={windBasis === 'gust' ? 'Sustained / gust' : 'Sustained wind'}>Wind</th>
              <th>Rain</th>
              <th>Snow</th>
              <th>Risk</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((cp) => {
              const info = levelInfo(cp.level);
              return (
                <tr key={cp.n} onClick={() => onFocus(cp)} title={describeWeather(cp.weather_code)}>
                  <td>{Math.round(cp.mile)}</td>
                  <td>{formatShortTime(cp.eta)}</td>
                  <td>
                    {cp.wind_mph == null ? '–' : `${Math.round(cp.wind_mph)}/${Math.round(cp.gust_mph)}`}
                  </td>
                  <td>{cp.rain_in_hr == null ? '–' : cp.rain_in_hr.toFixed(2)}</td>
                  <td>{cp.snow_in_hr == null ? '–' : cp.snow_in_hr.toFixed(1)}</td>
                  <td>
                    <span className="pill" style={{ background: info.color }}>
                      {info.label}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default memo(CheckpointTable);
