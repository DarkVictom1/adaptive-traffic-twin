"""Run the static-timer baseline and the adaptive controller on the same demand.

Each run writes results/<profile>/step_log_<mode>.csv every simulation step, so
the dashboard can follow a run while it is still going. When both modes run, a
summary.json compares them.

Examples:
    python run_simulation.py                       # rush hour, both modes
    python run_simulation.py --profile night       # night, streetlight focus
    python run_simulation.py --mode adaptive --gui # watch the adaptive run
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from twin.lighting import LightingConfig, StreetlightController, energy_kwh
from twin.metrics import parse_tripinfo, percent_change
from twin.signal_logic import SignalConfig
from twin.traci_control import SignalDriver, install_program

ROOT = Path(__file__).resolve().parent
NET_FILE = ROOT / "sumo" / "intersection.net.xml"
ALERT_QUEUE = 12  # halting vehicles on a single approach that raise a visibility/queue alert

CSV_FIELDS = [
    "step", "time", "phase", "ns_queue", "ew_queue", "max_approach_queue",
    "vehicles_on_approaches", "lamp_brightness", "lamp_kw", "lamp_kwh_cum", "alert",
]


def _require_sumo() -> None:
    if shutil.which("sumo") is None or shutil.which("netconvert") is None:
        sys.exit("SUMO not found on PATH. Install it with `pip install eclipse-sumo`.")
    if not NET_FILE.exists():
        sys.exit("Network missing. Run `bash sumo/build_network.sh` first.")


def run_mode(
    mode: str,
    profile: str,
    out_dir: Path,
    duration: int,
    gui: bool,
) -> dict[str, Any]:
    import traci  # imported here so the pure modules can be tested without SUMO

    signal_cfg = SignalConfig(mode="adaptive" if mode == "adaptive" else "static")
    light_cfg = LightingConfig(adaptive=(mode == "adaptive"))
    lights = StreetlightController(light_cfg)

    route_file = ROOT / "sumo" / f"routes_{profile}.rou.xml"
    tripinfo = out_dir / f"tripinfo_{mode}.xml"
    csv_path = out_dir / f"step_log_{mode}.csv"
    events: list[dict[str, Any]] = []

    sumo_bin = "sumo-gui" if gui else "sumo"
    cmd = [
        sumo_bin,
        "-n", str(NET_FILE),
        "-r", str(route_file),
        "--tripinfo-output", str(tripinfo),
        "--end", str(duration),
        "--seed", "42",
        "--no-step-log", "true",
        "--no-warnings", "true",
    ]
    if gui:
        cmd += ["--start", "true"]

    traci.start(cmd)
    lamp_kwh = 0.0
    prev_alert = False
    try:
        install_program(traci, signal_cfg)
        driver = SignalDriver(traci, signal_cfg)
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
            writer.writeheader()

            for step in range(duration):
                traci.simulationStep()
                now = float(traci.simulation.getTime())

                event = driver.step(now)
                if event:
                    event["mode"] = mode
                    events.append(event)

                ns_q, ew_q = driver.queues()
                approach_q = [
                    traci.edge.getLastStepHaltingNumber(e)
                    for e in ("n2c", "s2c", "e2c", "w2c")
                ]
                vehicles_present = sum(
                    traci.edge.getLastStepVehicleNumber(e)
                    for e in ("n2c", "s2c", "e2c", "w2c")
                )

                brightness = lights.update(now, int(vehicles_present))
                kw = lights.power_kw(brightness)
                lamp_kwh += energy_kwh(kw, 1.0)
                alert = max(approach_q) >= ALERT_QUEUE

                if alert and not prev_alert:  # log the start of an alert, not every step
                    events.append({
                        "time": now, "mode": mode, "reason": "queue_alert",
                        "from_phase": None, "green_duration": None,
                        "own_queue": max(approach_q), "cross_queue": None,
                    })

                writer.writerow({
                    "step": step,
                    "time": now,
                    "phase": int(traci.trafficlight.getPhase(driver.tls)),
                    "ns_queue": ns_q,
                    "ew_queue": ew_q,
                    "max_approach_queue": max(approach_q),
                    "vehicles_on_approaches": int(vehicles_present),
                    "lamp_brightness": round(brightness, 3),
                    "lamp_kw": round(kw, 4),
                    "lamp_kwh_cum": round(lamp_kwh, 4),
                    "alert": int(alert),
                })
                fh.flush()
                prev_alert = alert
    finally:
        traci.close()

    trips = parse_tripinfo(tripinfo)
    early = sum(1 for e in events if e.get("reason") == "demand")
    return {
        "mode": mode,
        "trips": trips["trips"],
        "avg_wait_s": trips["avg_wait_s"],
        "avg_travel_s": trips["avg_travel_s"],
        "lamp_kwh": round(lamp_kwh, 3),
        "early_switches": early,
        "alerts": sum(1 for e in events if e.get("reason") == "queue_alert"),
        "events": events,
    }


def write_events(out_dir: Path, results: list[dict[str, Any]]) -> None:
    path = out_dir / "signal_events.csv"
    rows = [e for r in results for e in r["events"]]
    fields = ["mode", "time", "reason", "from_phase", "green_duration", "own_queue", "cross_queue"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", choices=["rush", "night"], default="rush")
    parser.add_argument("--mode", choices=["static", "adaptive", "both"], default="both")
    parser.add_argument("--duration", type=int, default=3600, help="simulated seconds")
    parser.add_argument("--gui", action="store_true", help="use sumo-gui")
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    args = parser.parse_args()

    _require_sumo()
    out_dir = args.out / args.profile
    out_dir.mkdir(parents=True, exist_ok=True)

    modes = ["static", "adaptive"] if args.mode == "both" else [args.mode]
    results = []
    for mode in modes:
        print(f"Running {mode} ({args.profile}, {args.duration}s)...")
        results.append(run_mode(mode, args.profile, out_dir, args.duration, args.gui))

    write_events(out_dir, results)
    public = [{k: v for k, v in r.items() if k != "events"} for r in results]
    summary: dict[str, Any] = {"profile": args.profile, "duration_s": args.duration, "runs": public}

    by_mode = {r["mode"]: r for r in results}
    if "static" in by_mode and "adaptive" in by_mode:
        s, a = by_mode["static"], by_mode["adaptive"]
        summary["comparison"] = {
            "wait_reduction_pct": percent_change(s["avg_wait_s"], a["avg_wait_s"]),
            "throughput_delta_trips": a["trips"] - s["trips"],
            "lamp_kwh_saved": round(s["lamp_kwh"] - a["lamp_kwh"], 3),
            "lamp_energy_reduction_pct": percent_change(s["lamp_kwh"], a["lamp_kwh"]),
        }

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\nMode       Trips  Avg wait (s)  Avg travel (s)  Lamp kWh  Early switches  Alerts")
    for r in public:
        print(
            f"{r['mode']:<10} {r['trips']:>5}  {r['avg_wait_s']:>12}  {r['avg_travel_s']:>14}  "
            f"{r['lamp_kwh']:>8}  {r['early_switches']:>14}  {r['alerts']:>6}"
        )
    if "comparison" in summary:
        c = summary["comparison"]
        print(f"\nAverage wait change: {c['wait_reduction_pct']}% lower with adaptive control")
        print(f"Lamp energy saved:   {c['lamp_kwh_saved']} kWh ({c['lamp_energy_reduction_pct']}%)")
    print(f"\nResults written to {out_dir.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
