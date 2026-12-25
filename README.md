# Adaptive Signal & Streetlight Digital Twin

A software-only digital twin of one signalised intersection. It compares a fixed-timer
signal and streetlights against an adaptive controller that extends green time for
waiting traffic and dims lamps when the road is empty. Both run on identical demand,
so the difference comes from the control logic.

The twin runs in [SUMO](https://sumo.dlr.de) (Simulation of Urban MObility). A Python
controller drives the signal through TraCI, and a Streamlit dashboard shows the results.

## What it measures

| Metric | Source |
|---|---|
| Average waiting time per trip (static vs adaptive) | SUMO tripinfo output |
| Halting vehicles per approach over time | Per-step log from TraCI |
| Lamp energy (kWh) and savings from dimming | Lighting model in `twin/lighting.py` |
| Early green extensions and queue alerts | Signal and alert events |

## Setup

Python 3.10 or later.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

`eclipse-sumo` installs the `sumo` and `netconvert` binaries. If `sumo` is not on your
PATH, set `SUMO_HOME` and add `$SUMO_HOME/bin` to PATH.

## Run it

```bash
bash sumo/build_network.sh          # 1. build the road network from the node/edge files
python sumo/generate_routes.py      # 2. write rush-hour and night demand
python run_simulation.py            # 3. run static and adaptive on rush hour
python run_simulation.py --profile night
streamlit run dashboard/app.py      # 4. open the dashboard (auto-refresh to follow a run)
```

To watch the signal change in SUMO's GUI:

```bash
python run_simulation.py --mode adaptive --gui
```

Run the tests with `pytest`.

## Layout

```
run_simulation.py          Runs the scenarios, writes results/
twin/signal_logic.py       Pure timing rules (static timer, adaptive extend/yield)
twin/traci_control.py      Installs the signal program and drives it through TraCI
twin/lighting.py           Streetlight dimming model and energy accounting
twin/metrics.py            Trip statistics from tripinfo
sumo/nodes.nod.xml         Intersection geometry
sumo/edges.edg.xml         Approach and exit edges (n2c, c2s, ...)
sumo/generate_routes.py    Rush-hour and night demand profiles
dashboard/app.py           Streamlit telemetry dashboard
tests/                     Unit tests for the logic that needs no SUMO
results/<profile>/         Step logs, tripinfo, signal events, summary.json (generated)
```

## How the adaptive controller works

- **Static:** each green lasts a fixed 30 s, then yellow.
- **Adaptive:** a green lasts at least 8 s and at most 45 s. It ends early when the
  cross-traffic queue is larger than the current queue by more than 2 vehicles, or when
  the current approach is empty and the other one is waiting.
- **Yellow** is always 3 s. SUMO advances yellow to the next green on its own.
- **Streetlights, adaptive:** lamps run at 30 % when no vehicle has been on the
  approaches for 20 s, and return to full when one arrives. Static lamps stay at full.

Every switch is logged to `signal_events.csv` with its reason. A queue alert fires when
any approach holds 12 or more halting vehicles.

## Limitations

- One intersection, straight movements only. Turning traffic gets a red signal so
  conflicting movements never run together.
- The lighting model is a power-fraction model, not a photometric one. Lamp count,
  wattage, and the dim level are assumptions to replace with measured values.
- Demand is synthetic. Replace `generate_routes.py` profiles with counts from a real
  site to make the numbers meaningful for a specific junction.
- Nothing here is hardware-tested. Moving to a real controller means replacing the
  TraCI binding with the controller's own interface and keeping `signal_logic.py`.

## Mapping to a hardware build

`twin/signal_logic.py` contains the decision rules and does not depend on SUMO. A
hardware controller can reuse it with its own detector and signal I/O in place of
`traci_control.py`.
