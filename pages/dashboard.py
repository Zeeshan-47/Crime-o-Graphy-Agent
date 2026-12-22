import streamlit as st
import pandas as pd
from components.sidebar import render_sidebar
from components.cards import render_metric_card
from components.charts import render_category_chart, render_priority_pie_chart
from database.database import get_all_reports
from utils.style_loader import load_styles

st.set_page_config(page_title="AI Crime Intelligence | Dashboard", page_icon="📊", layout="wide")

load_styles()
render_sidebar()

st.markdown("""
<div class="glass-card" style="padding:22px 24px; margin-bottom:18px; background:linear-gradient(135deg, rgba(124,58,237,0.14), rgba(6,182,212,0.08));">
  <p style="margin:0 0 8px 0; color:#a78bfa; font-size:0.72rem; letter-spacing:1.6px; text-transform:uppercase; font-weight:700;">Operational Overview</p>
  <h1 style="font-size:2.2rem; margin:0 0 8px 0;">📊 Analytics Dashboard</h1>
  <p style="color:#9aa3c7; font-size:0.98rem; margin:0;">Real-time overview of crime reports, priorities, and AI screening signals.</p>
</div>
""", unsafe_allow_html=True)

reports = get_all_reports()
if not reports:
    st.info("No reports available.")
else:
    df = pd.DataFrame([dict(row) for row in reports])

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_metric_card("Total Reports", str(len(df)))
    with col2:
        high_priority = len(df[df['priority'] == 'High Priority'])
        render_metric_card("High Priority", str(high_priority))
    with col3:
        suspicious = len(df[df['suspicious_status'] == 'Suspicious'])
        render_metric_card("Suspicious Reports", str(suspicious))
    with col4:
        pending = len(df[df['status'] == 'Pending']) if 'status' in df.columns else 0
        render_metric_card("Pending Reports", str(pending))

    st.markdown("---")

    col1, col2 = st.columns(2, gap="large")
    with col1:
        st.markdown('<div class="section-panel">', unsafe_allow_html=True)
        st.markdown("### Crime Categories")
        render_category_chart(df)
        st.markdown('</div>', unsafe_allow_html=True)
    with col2:
        st.markdown('<div class="section-panel">', unsafe_allow_html=True)
        st.markdown("### Priority Distribution")
        render_priority_pie_chart(df)
        st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="section-panel">', unsafe_allow_html=True)
    st.markdown("### Recent Reports Snapshot")
    preview_cols = [c for c in ["id", "timestamp", "location", "category", "priority", "status", "suspicious_status"] if c in df.columns]
    st.dataframe(df[preview_cols].head(10), use_container_width=True, hide_index=True)
    st.markdown('</div>', unsafe_allow_html=True)
