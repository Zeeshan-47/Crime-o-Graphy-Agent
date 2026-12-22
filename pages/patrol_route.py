import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium

from database.database import get_all_reports
from ai_engine.route_engine import (
    geocode_location,
    get_routes_from_osrm,
    calculate_route_risk,
    classify_patrol_utility,
)
from ai_engine.route_analyzer import explain_patrol_utility
from utils.style_loader import load_styles
from components.sidebar import render_sidebar

st.set_page_config(page_title="AI Crime Intelligence | Patrol Route", page_icon="🚓", layout="wide")
load_styles()
render_sidebar()

st.markdown(
    """
<div class="glass-card" style="padding:22px 24px; margin-bottom:18px; background:linear-gradient(135deg, rgba(59,130,246,0.12), rgba(6,182,212,0.08));">
  <p style="margin:0 0 8px 0; color:#60a5fa; font-size:0.72rem; letter-spacing:1.6px; text-transform:uppercase; font-weight:700;">Patrol Planning Intelligence</p>
  <h1 style="font-size:2.2rem; margin:0 0 8px 0;">🚓 AI Patrolling Agent</h1>
  <p style="color:#9aa3c7; font-size:0.98rem; margin:0;">Crime-aware patrol route recommendation to maximize coverage of high-risk areas.</p>
</div>
""",
    unsafe_allow_html=True,
)

reports = get_all_reports()
crime_df = pd.DataFrame([dict(r) for r in reports]) if reports else pd.DataFrame()

st.markdown('<div class="section-panel">', unsafe_allow_html=True)
st.markdown("### Enter Patrol Route Details")
with st.form("route_form"):
    col1, col2 = st.columns(2)
    with col1:
        source = st.text_input("Source Location", placeholder="e.g. Jinnah Road, Quetta")
    with col2:
        destination = st.text_input("Destination Location", placeholder="e.g. Satellite Town, Quetta")

    col3, col4 = st.columns(2)
    with col3:
        use_ai_explain = st.checkbox(
            "Generate AI patrol explanation",
            value=True,
            help="Uses Gemini API. Disable to save API calls.",
        )
    with col4:
        crime_radius = st.slider("Crime Detection Radius (km)", 0.1, 1.5, 0.4, 0.1)

    submitted = st.form_submit_button("Analyze Patrol Route", use_container_width=True)
st.markdown("</div>", unsafe_allow_html=True)

if submitted:
    if not source.strip() or not destination.strip():
        st.error("Please enter both source and destination locations.")
        st.stop()

    with st.spinner("Locating addresses via OpenStreetMap..."):
        src_lat, src_lon = geocode_location(source)
        dst_lat, dst_lon = geocode_location(destination)

    if not src_lat or not dst_lat:
        st.error("Could not locate one or both addresses. Try more specific names (include city).")
        st.stop()

    with st.spinner("Fetching route options via OSRM..."):
        routes = get_routes_from_osrm(src_lat, src_lon, dst_lat, dst_lon)

    if not routes:
        st.error("No routes found between the given locations.")
        st.stop()

    scored_routes = []
    for route in routes:
        risk_data = calculate_route_risk(route["coords"], crime_df, crime_radius)
        classification = classify_patrol_utility(risk_data["risk_score"])
        scored_routes.append({**route, **risk_data, **classification})

    # Highest utility first
    scored_routes.sort(
        key=lambda r: (-r["risk_score"], -r["high_priority_count"], -r["crime_count"], r["duration_min"])
    )
    scored_routes = scored_routes[:1]
    best = scored_routes[0]

    if use_ai_explain:
        with st.spinner("Gemini AI is analyzing patrol utility..."):
            for r in scored_routes:
                r["ai_explanation"] = explain_patrol_utility(
                    r["index"],
                    r["risk_score"],
                    r["level"],
                    r["crime_count"],
                    r["high_priority_count"],
                    r["distance_km"],
                    r["duration_min"],
                    source,
                    destination,
                )
    else:
        for r in scored_routes:
            r["ai_explanation"] = None

    st.markdown("### Route Map")
    st.markdown('<div class="section-panel">', unsafe_allow_html=True)
    map_center = [(src_lat + dst_lat) / 2, (src_lon + dst_lon) / 2]
    m = folium.Map(location=map_center, zoom_start=13, tiles="CartoDB dark_matter")

    if not crime_df.empty:
        from folium.plugins import HeatMap

        heat_data = [[r["latitude"], r["longitude"]] for _, r in crime_df.iterrows()]
        HeatMap(
            heat_data,
            radius=12,
            blur=18,
            max_zoom=1,
            opacity=0.5,
            gradient={"0.3": "#7c3aed", "0.6": "#f59e0b", "1.0": "#f43f5e"},
        ).add_to(m)

    for route in reversed(scored_routes):
        folium.PolyLine(
            locations=route["coords"],
            color=route["color"],
            weight=5 if route["risk_score"] >= 70 else 4,
            opacity=0.9 if route["risk_score"] >= 70 else 0.6,
            tooltip=f"{route['level']} | Utility: {route['risk_score']}/100 | {route['distance_km']} km",
        ).add_to(m)

    folium.Marker(
        [src_lat, src_lon],
        popup=f"<b>Start:</b> {source}",
        icon=folium.Icon(color="green", icon="play", prefix="fa"),
    ).add_to(m)
    folium.Marker(
        [dst_lat, dst_lon],
        popup=f"<b>End:</b> {destination}",
        icon=folium.Icon(color="red", icon="flag", prefix="fa"),
    ).add_to(m)

    st_folium(m, width="100%", height=500, returned_objects=[])
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("### Patrol Recommendation")
    st.markdown(
        f"""
    <div class="glass-card" style="border-left:4px solid #3b82f6;">
        <p style="color:#60a5fa; font-size:0.75rem; letter-spacing:1px; text-transform:uppercase; margin:0 0 6px 0; font-weight:700;">AI Recommended Patrol Route</p>
        <p style="color:#f0f0ff; margin:0; font-size:1rem;">Route #{best['index']+1} • {best['distance_km']} km • {best['duration_min']} min • Utility <b style="color:#60a5fa;">{best['risk_score']}/100</b></p>
    </div>
    """,
        unsafe_allow_html=True,
    )

    for route in scored_routes:
        bar_color = route["color"]
        risk_pct = route["risk_score"]
        ai_html = ""
        if route.get("ai_explanation"):
            ai_html = f"""<div style="background:rgba(124,58,237,0.08); border:1px solid rgba(124,58,237,0.15); border-radius:10px; padding:12px 16px; margin-top:12px;">
                <p style="color:#a78bfa; font-size:0.72rem; text-transform:uppercase; letter-spacing:1px; margin:0 0 6px 0;">AI Patrol Assessment</p>
                <p style="color:#c4c9e8; font-size:0.88rem; line-height:1.7; margin:0;">{route['ai_explanation']}</p>
            </div>"""

        st.markdown(
            f"""
<div class="glass-card" style="border-left: 4px solid {bar_color};">
  <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px;">
    <div>
      <p style="color:#7c83a8; font-size:0.72rem; text-transform:uppercase; letter-spacing:1.5px; margin:0 0 4px 0;">Recommended Option</p>
      <h3 style="margin:0; font-size:1.2rem;">{route['emoji']} {route['level']}</h3>
    </div>
    <div style="display:flex; gap:22px; flex-wrap:wrap;">
      <div style="text-align:center;"><p style="color:#7c83a8; font-size:0.7rem; text-transform:uppercase; letter-spacing:1px; margin:0;">Distance</p><p style="color:#f0f0ff; font-weight:700; font-size:1rem; margin:0;">{route['distance_km']} km</p></div>
      <div style="text-align:center;"><p style="color:#7c83a8; font-size:0.7rem; text-transform:uppercase; letter-spacing:1px; margin:0;">Duration</p><p style="color:#f0f0ff; font-weight:700; font-size:1rem; margin:0;">{route['duration_min']} min</p></div>
      <div style="text-align:center;"><p style="color:#7c83a8; font-size:0.7rem; text-transform:uppercase; letter-spacing:1px; margin:0;">Nearby Crimes</p><p style="color:#f0f0ff; font-weight:700; font-size:1rem; margin:0;">{route['crime_count']}</p></div>
      <div style="text-align:center;"><p style="color:#7c83a8; font-size:0.7rem; text-transform:uppercase; letter-spacing:1px; margin:0;">High Priority</p><p style="color:{bar_color}; font-weight:700; font-size:1rem; margin:0;">{route['high_priority_count']}</p></div>
    </div>
  </div>
  <div style="margin:16px 0 12px 0;">
    <div style="display:flex; justify-content:space-between; margin-bottom:6px;">
      <span style="color:#7c83a8; font-size:0.72rem; text-transform:uppercase; letter-spacing:1px;">Patrol Utility Score</span>
      <span style="color:{bar_color}; font-weight:700; font-size:0.85rem;">{risk_pct}/100</span>
    </div>
    <div style="background:rgba(255,255,255,0.06); border-radius:100px; height:8px;">
      <div style="background:linear-gradient(90deg, {bar_color}, rgba(255,255,255,0.4)); width:{risk_pct}%; height:8px; border-radius:100px;"></div>
    </div>
  </div>
  {ai_html}
</div>
""",
            unsafe_allow_html=True,
        )

    st.markdown(
        """
    <div class="glass-card">
        <h3 style="margin-top:0;">Active Patrol Guidelines</h3>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:12px;">
            <p style="color:#c4c9e8; font-size:0.85rem; margin:0;">• Maintain high visibility in recommended zones</p>
            <p style="color:#c4c9e8; font-size:0.85rem; margin:0;">• Prioritize historical peak crime hours</p>
            <p style="color:#c4c9e8; font-size:0.85rem; margin:0;">• Coordinate backup units for high-priority areas</p>
            <p style="color:#c4c9e8; font-size:0.85rem; margin:0;">• Approach hotspot intersections with caution</p>
            <p style="color:#c4c9e8; font-size:0.85rem; margin:0;">• Engage with community members where possible</p>
            <p style="color:#c4c9e8; font-size:0.85rem; margin:0;">• Keep continuous dispatch communication active</p>
        </div>
    </div>
    """,
        unsafe_allow_html=True,
    )
