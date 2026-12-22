import streamlit as st
import pandas as pd
import folium
from folium.plugins import HeatMap
from streamlit_folium import st_folium

from components.sidebar import render_sidebar
from components.cards import render_metric_card
from database.database import get_all_reports
from ai_engine.hotspot_predictor import get_hotspot_statistics
from utils.style_loader import load_styles

st.set_page_config(page_title="AI Crime Intelligence | Hotspots", page_icon="🗺️", layout="wide")

load_styles()
render_sidebar()

st.markdown(
    """
<div class="glass-card" style="padding:22px 24px; margin-bottom:18px; background:linear-gradient(135deg, rgba(244,63,94,0.10), rgba(124,58,237,0.10));">
  <p style="margin:0 0 8px 0; color:#fb7185; font-size:0.72rem; letter-spacing:1.6px; text-transform:uppercase; font-weight:700;">Geospatial Intelligence</p>
  <h1 style="font-size:2.2rem; margin:0 0 8px 0;">🗺️ Crime Hotspot Analysis</h1>
  <p style="color:#9aa3c7; font-size:0.98rem; margin:0;">Visualize crime concentration, identify high-risk zones, and inspect incident distribution.</p>
</div>
""",
    unsafe_allow_html=True,
)

reports = get_all_reports()

if not reports:
    st.info("No data available for hotspot analysis.")
else:
    df = pd.DataFrame([dict(row) for row in reports])
    stats = get_hotspot_statistics(df)

    col1, col2, col3 = st.columns(3)
    with col1:
        render_metric_card("Total Mapped Reports", str(stats["total_reports"]))
    with col2:
        render_metric_card("High Risk Reports", str(stats["high_risk_areas"]))
    with col3:
        render_metric_card("Most Common Crime", str(stats["most_common_crime"]))

    st.markdown("---")

    left, right = st.columns([1, 2], gap="large")
    with left:
        st.markdown('<div class="section-panel">', unsafe_allow_html=True)
        st.markdown("### Crime Distribution")
        crime_counts = df["category"].value_counts().reset_index()
        crime_counts.columns = ["Crime Type", "Count"]
        for _, row in crime_counts.iterrows():
            pct = int((row["Count"] / len(df)) * 100) if len(df) else 0
            color = "#a78bfa" if pct > 20 else "#06b6d4" if pct > 10 else "#10b981"
            st.markdown(
                f"""
            <div style="margin-bottom: 12px;">
                <div style="display:flex; justify-content:space-between; margin-bottom:4px; gap:10px;">
                    <span style="color:#f0f0ff; font-size:0.85rem;">{row['Crime Type']}</span>
                    <span style="color:{color}; font-weight:700; font-size:0.82rem;">{row['Count']} ({pct}%)</span>
                </div>
                <div style="background:rgba(255,255,255,0.06); border-radius:100px; height:7px;">
                    <div style="background:linear-gradient(90deg, {color}, rgba(6,182,212,0.6)); width:{pct}%; height:7px; border-radius:100px;"></div>
                </div>
            </div>
            """,
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    with right:
        st.markdown('<div class="section-panel">', unsafe_allow_html=True)
        header_l, header_r = st.columns([2, 1])
        with header_l:
            st.markdown("### Crime Map")
            st.caption("Heatmap shows concentration; marker view shows individual report points.")
        with header_r:
            show_heatmap = st.toggle("Show heatmap", value=True)

        if df.empty:
            m = folium.Map(location=[30.1798, 66.9750], zoom_start=11, tiles="CartoDB dark_matter")
            st_folium(m, width="100%", height=500, returned_objects=[])
        else:
            center_lat = df["latitude"].mean()
            center_lon = df["longitude"].mean()
            m = folium.Map(location=[center_lat, center_lon], zoom_start=12, tiles="CartoDB dark_matter")

            if show_heatmap:
                heat_data = [[row["latitude"], row["longitude"]] for _, row in df.iterrows()]
                HeatMap(
                    heat_data,
                    radius=25,
                    blur=25,
                    max_zoom=1,
                    gradient={"0.2": "#312e81", "0.4": "#4338ca", "0.6": "#7c3aed", "0.8": "#e11d48", "1.0": "#fbbf24"},
                ).add_to(m)
            else:
                for _, row in df.iterrows():
                    p = row.get("priority", "")
                    if p == "High Priority":
                        color = "#f43f5e"
                    elif p == "Medium Priority":
                        color = "#f59e0b"
                    else:
                        color = "#10b981"

                    folium.CircleMarker(
                        location=[row["latitude"], row["longitude"]],
                        radius=5,
                        popup=folium.Popup(
                            f"<b>{row.get('category','Crime')}</b><br>{row.get('location','')}<br>{p}",
                            max_width=220,
                        ),
                        color=color,
                        fill=True,
                        fill_color=color,
                        fill_opacity=0.85,
                        weight=1.5,
                    ).add_to(m)

            st_folium(m, width="100%", height=500, returned_objects=[])
        st.markdown("</div>", unsafe_allow_html=True)
