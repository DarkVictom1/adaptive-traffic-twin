"""Live telemetry dashboard for the signal and streetlight twin.

Run from the project root:
    streamlit run dashboard/app.py

It reads results/<profile>/ written by run_simulation.py. Turn on auto-refresh
in the sidebar to follow a run while it is still going.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

RESULTS = Path(__file__).resolve().parents[1] / "results"
MODE_LABELS = {"static": "Static timer", "adaptive": "Adaptive"}

st.set_page_config(page_title="Adaptive Signal Digital Twin", layout="wide")
st.title("Adaptive Signal & Streetlight Digital Twin")

profile = st.sidebar.selectbox("Demand profile", ["rush", "night"])
auto = st.sidebar.checkbox("Auto-refresh every 2 s", value=False)
out = RESULTS / profile


def load_csv(mode: str) -> pd.DataFrame | None:
    path = out / f"step_log_{mode}.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    return df if not df.empty else None


logs = {m: load_csv(m) for m in MODE_LABELS}
if all(df is None for df in logs.values()):
    st.info(f"No results for '{profile}' yet. Run `python run_simulation.py --profile {profile}`.")
    st.stop()

# Headline numbers come from summary.json once both modes have finished.
summary_path = out / "summary.json"
if summary_path.exists():
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    comp = summary.get("comparison")
    if comp:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Avg wait reduction", f"{comp['wait_reduction_pct']} %")
        c2.metric("Lamp energy saved", f"{comp['lamp_kwh_saved']} kWh",
                  f"{comp['lamp_energy_reduction_pct']} %")
        c3.metric("Extra trips completed", comp["throughput_delta_trips"])
        total_alerts = sum(r["alerts"] for r in summary["runs"])
        c4.metric("Queue alerts (both runs)", total_alerts)
    st.caption(f"Run summary: {profile}, {summary['duration_s']} simulated seconds")

# Live readings: the latest row of each run.
st.subheader("Live readings")
cols = st.columns(len(MODE_LABELS))
for col, (mode, label) in zip(cols, MODE_LABELS.items()):
    df = logs[mode]
    with col:
        st.markdown(f"**{label}**")
        if df is None:
            st.write("waiting for data")
            continue
        last = df.iloc[-1]
        st.metric("Simulated time", f"{last['time']:.0f} s")
        st.metric("Halting vehicles (NS / EW)", f"{int(last['ns_queue'])} / {int(last['ew_queue'])}")
        st.metric("Lamp brightness", f"{last['lamp_brightness'] * 100:.0f} %")
        st.metric("Lamp energy so far", f"{last['lamp_kwh_cum']:.3f} kWh")
        if last["alert"]:
            st.error("Queue alert: an approach is backing up")

# Trend charts from the step logs.
long_rows = []
for mode, df in logs.items():
    if df is None:
        continue
    tmp = df[["time", "ns_queue", "ew_queue"]].copy()
    tmp["total_halting"] = tmp["ns_queue"] + tmp["ew_queue"]
    tmp["mode"] = MODE_LABELS[mode]
    long_rows.append(tmp)

if long_rows:
    st.subheader("Halting vehicles over time")
    queue_df = pd.concat(long_rows)
    st.plotly_chart(
        px.line(queue_df, x="time", y="total_halting", color="mode",
                labels={"time": "Simulated time (s)", "total_halting": "Halting vehicles"}),
        use_container_width=True,
    )

lamp_rows = []
for mode, df in logs.items():
    if df is None:
        continue
    tmp = df[["time", "lamp_kw"]].copy()
    tmp["mode"] = MODE_LABELS[mode]
    lamp_rows.append(tmp)

if lamp_rows:
    st.subheader("Streetlight power draw")
    st.plotly_chart(
        px.line(pd.concat(lamp_rows), x="time", y="lamp_kw", color="mode",
                labels={"time": "Simulated time (s)", "lamp_kw": "Lamp power (kW)"}),
        use_container_width=True,
    )

events_path = out / "signal_events.csv"
if events_path.exists() and events_path.stat().st_size > 0:
    events = pd.read_csv(events_path)
    st.subheader("Signal overrides and visibility alerts")
    if events.empty:
        st.write("No events recorded.")
    else:
        events["mode"] = events["mode"].map(MODE_LABELS).fillna(events["mode"])
        st.dataframe(events, use_container_width=True, hide_index=True)

if auto:
    time.sleep(2)
    st.rerun()
