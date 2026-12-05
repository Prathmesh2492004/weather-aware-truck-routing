# Weather-Aware Truck Routing

A React + Django app that helps a truck driver pick the safest route between two places. It compares up to three routes by the forecast weather **at the time the truck will actually reach each part of the road**, factors in the load weight, and recommends one.

- **Live app:** _add Vercel URL_
- **API:** _add Render URL_ (`/api/health/`)
- **Walkthrough:** _add Loom link_

![screenshot](docs/screenshot.jpg)

## What it does

1. You enter origin, destination, departure time and load weight, and choose to check the weather every 10, 25 or 50 miles.
2. The API gets up to three routes and works out the truck's ETA at every checkpoint, including hours-of-service breaks if you leave them on.
3. It looks up the hourly forecast for each checkpoint at that ETA, rates the risk with the assessment's rules and adds up the miles at each risk level per route.
4. Routes are ranked and the best one is recommended, with a one-line reason.
5. The map shows every route, its checkpoints (colour = risk, tooltip/popup = ETA and conditions), rest stops and a weather heatmap around the corridor. The slider steps through the next 48 hours and moves a marker along each route to show where the truck would be at that time.

## How it works

### Routes
[OSRM](https://project-osrm.org/) public server (free, no key). It usually returns 1-2 alternatives. When it returns fewer than 3, the backend asks for routes forced through a point to the left and right of the straight line (15% of the distance out, then 28%). It keeps a candidate only if it's at most 45% longer than the fastest route and at least 20% of it runs on different roads from the routes it already has. Dead-end spurs left by the via point are trimmed off.

### Truck ETAs
OSRM only has a car profile, so each road segment is slowed to at most **65 mph** (`TRUCK_MAX_MPH`). With **HOS breaks** on, the timeline adds a 30-minute break after 8 hours of driving and a 10-hour rest after 11 hours. Every checkpoint ETA comes from this timeline, so a checkpoint just after an overnight rest gets the next morning's forecast.

### Weather
[Open-Meteo](https://open-meteo.com/) hourly forecast (free, no key, many locations per request): 10 m wind, gusts, rain + showers and snowfall, in mph and in/hr. Each checkpoint uses the forecast hour nearest its ETA.

Points are snapped to a grid so overlapping routes share lookups. The grid is ~3 mi and gets coarser only on very long trips, so a request stays under the free tier's limit of 600 locations per minute. The grid size used is shown under the results.

### Risk rules

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25-34 | 35-44 | 45-54 | >= 55 |
| Rain (in/hr) | < 0.10 | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5-1.0 | 1.0-2.0 | 2.0-3.0 | > 3.0 |

Load rules: >= 55 mph is No Travel for any load; 45-54 mph with > 30,000 lb is No Travel; 35-44 mph with > 40,000 lb is Severe. A checkpoint's level is the worst of wind, rain and snow. Code: [`risk.py`](backend/trips/services/risk.py).

Decisions where the brief leaves room:
- **Shared band edges** (e.g. rain 0.25 appears in both Moderate and High): the lower bound is inclusive, so 0.25 in/hr is High. The No Travel column says ">", so 1.00 in/hr of rain is still Severe and 3.0 in/hr of snow is still Severe.
- **Which wind:** the rating uses the higher of sustained wind and gusts, because gusts are what push high-sided trucks over. Set `WIND_BASIS=sustained` to use the mean wind only.
- **Miles per checkpoint:** each checkpoint stands for the road halfway to its neighbours, so the miles at each level add up exactly to the route length.

### Recommendation
Routes are sorted by:
1. any No Travel miles (a route with none always beats a route with some),
2. fewest Severe miles (No Travel miles count here too),
3. fewest High miles,
4. lowest average risk (mileage-weighted, Low = 0 ... No Travel = 4),
5. shortest total travel time.

Miles are compared to 0.1 mi and average risk to 2 decimals, so tiny differences don't decide anything. The reason shown is the first rule that separates the winner from the runner-up. Code: [`recommend.py`](backend/trips/services/recommend.py).

### Heatmap
`/api/trips/heatmap/` builds a grid of up to 220 cells within 40 miles of the routes, laid out evenly in Web Mercator, and returns hourly risk, wind, rain and snow for hours 0-48. The frontend writes the grid into a tiny `<canvas>` (one pixel per cell) and stretches it over the map. The browser's bilinear scaling smooths it, and moving the slider only rewrites a few hundred pixels. Values are interpolated between hours, so the slider and the play button move smoothly instead of jumping an hour at a time.

## Project layout

```
backend/
  config/                 Django settings and urls
  trips/
    services/
      routing.py          OSRM routes + extra detour routes
      eta.py              truck timeline (speed cap, HOS breaks)
      weather.py          Open-Meteo fetching, snapping, caching
      risk.py             risk table and load rules
      recommend.py        route scoring, ranking, explanation
      planner.py          puts it all together for /plan
      heatmap.py          corridor grid for /heatmap
      geocoding.py        Photon place search
      geo.py              distance, interpolation, simplification
    tests/                43 tests, external APIs mocked
frontend/
  src/
    components/           TripForm, RouteCards, CheckpointTable, TripMap, HeatLayer, ForecastPanel
    lib/                  risk colours, heatmap colour ramps, formatting
```

## Running locally

Backend (Python 3.11+):

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver
python manage.py test trips     # 43 tests
```

Frontend (Node 18+), in another terminal:

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173, /api is proxied to :8000
```

No API keys are needed anywhere.

## API

| Method | Path | Body / query |
|---|---|---|
| GET | `/api/geocode/?q=denver` | place suggestions |
| POST | `/api/trips/plan/` | `{origin, destination, departure, load_lb, interval_miles, rest_breaks}` |
| POST | `/api/trips/heatmap/` | `{paths, departure, load_lb}` |

`origin` and `destination` take `{label, lat, lon}` from the suggestions, or plain text (geocoded on the server). `departure` is ISO 8601 and must be within the next 7 days. `interval_miles` is 10, 25 or 50.

## Deployment

- **API on Render:** `render.yaml` is a blueprint for the `backend/` folder. After the first deploy, set `CORS_ALLOWED_ORIGINS` to the frontend URL.
- **Frontend on Vercel:** set the root directory to `frontend` and `VITE_API_URL` to the Render URL.

Environment variables (all optional locally):

| Variable | Default | |
|---|---|---|
| `DJANGO_DEBUG` | `1` | set `0` in production |
| `DJANGO_SECRET_KEY` | dev key | |
| `DJANGO_ALLOWED_HOSTS` | localhost, `.onrender.com` | |
| `CORS_ALLOWED_ORIGINS` | all (debug only) | comma-separated |
| `TRUCK_MAX_MPH` | `65` | |
| `WIND_BASIS` | `gust` | or `sustained` |
| `OSRM_URL`, `OPEN_METEO_URL`, `PHOTON_URL` | public servers | point at self-hosted ones if needed |
| `OPEN_METEO_API_KEY` | - | only for Open-Meteo's paid API |

## Limitations

- The public OSRM server uses car routing. It doesn't know about truck restrictions such as low bridges, weight limits or hazmat routes. A truck profile (self-hosted OSRM/Valhalla or a commercial API) would only need a change in `routing.py`.
- Free Open-Meteo allows 600 location lookups per minute and 10,000 per day. A typical plan plus heatmap uses 150-450 of them, and repeat lookups are cached for 30 minutes.
- Forecasts are hourly. Conditions inside an hour, such as a passing squall line, are smoothed out.
