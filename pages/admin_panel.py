import streamlit as st
from components.sidebar import render_sidebar
from components.cards import render_report_card
from database.database import get_all_reports, update_report_status, update_ai_insights
from ai_engine.summary_generator import generate_summary
from ai_engine.fake_report_detector import detect_fake_report
from utils.style_loader import load_styles

st.set_page_config(page_title="AI Crime Intelligence | Admin", page_icon="🛠️", layout="wide")

load_styles()
render_sidebar()

st.markdown("""
<div class="glass-card" style="padding:22px 24px; margin-bottom:18px; background:linear-gradient(135deg, rgba(124,58,237,0.14), rgba(6,182,212,0.08));">
  <p style="margin:0 0 8px 0; color:#a78bfa; font-size:0.72rem; letter-spacing:1.6px; text-transform:uppercase; font-weight:700;">Case Management</p>
  <h1 style="font-size:2.2rem; margin:0 0 8px 0;">🛠️ Admin Panel</h1>
  <p style="color:#9aa3c7; font-size:0.98rem; margin:0;">Review reports, generate AI insights, and monitor report status.</p>
</div>
""", unsafe_allow_html=True)

reports = get_all_reports()

if not reports:
    st.info("No reports available.")
else:
    page_size = 10
    total_pages = max(1, (len(reports) + page_size - 1) // page_size)
    top_l, top_r = st.columns([1, 2])
    with top_l:
        page_num = st.number_input("Page", min_value=1, max_value=total_pages, value=1)
    with top_r:
        st.markdown(f"<p class='small-muted' style='margin-top:34px;'>Showing page {page_num} of {total_pages} • {len(reports)} total reports</p>", unsafe_allow_html=True)

    start_idx = (page_num - 1) * page_size
    end_idx = start_idx + page_size
    paginated_reports = reports[start_idx:end_idx]

    for row in paginated_reports:
        report = dict(row)
        col1, col2 = st.columns([2.2, 1], gap="large")
        with col1:
            render_report_card(report)
        with col2:
            st.markdown('<div class="section-panel">', unsafe_allow_html=True)
            st.markdown("#### AI Insights")
            if report.get('summary'):
                st.markdown(f"<p class='small-muted' style='margin-bottom:6px;'>Summary</p><p style='color:#e6e8f5; line-height:1.65; margin-top:0;'>{report['summary']}</p>", unsafe_allow_html=True)
                st.markdown(
                    f"<p class='small-muted' style='margin-bottom:6px;'>Authenticity</p><p style='color:#a78bfa; font-weight:700; margin-top:0;'>{report.get('authenticity_score', '-')}% <span style='color:#8a92b8; font-weight:500;'>({report.get('suspicious_status', '-')})</span></p>",
                    unsafe_allow_html=True,
                )
            else:
                st.caption("No AI insights generated yet.")
                if st.button("Generate AI Insights", key=f"ai_btn_{report['id']}", use_container_width=True):
                    with st.spinner("Gemini AI is analyzing..."):
                        summary = generate_summary(report['description'])
                        fake_data = detect_fake_report(report['description'])
                        if isinstance(summary, str) and summary.startswith("Error:") or (isinstance(fake_data, dict) and "error" in fake_data):
                            err_msg = summary if isinstance(summary, str) and summary.startswith("Error:") else fake_data.get("error", "Unknown error")
                            st.error(f"{err_msg}. Please wait or try again later.")
                        else:
                            update_ai_insights(report['id'], summary, fake_data['authenticity_score'], fake_data['suspicious_status'])
                            st.rerun()

            st.markdown("#### Status")
            current_status = report.get("status") or "Pending"
            new_status = st.selectbox(
                "Update status",
                options=["Pending", "Confirmed", "Pending Review", "Rejected"],
                index=["Pending", "Confirmed", "Pending Review", "Rejected"].index(current_status) if current_status in ["Pending", "Confirmed", "Pending Review", "Rejected"] else 0,
                key=f"status_{report['id']}",
            )
            if st.button("Save Status", key=f"save_status_{report['id']}", use_container_width=True):
                update_report_status(report["id"], new_status)
                st.success("Status updated.")
                st.rerun()
            st.markdown('</div>', unsafe_allow_html=True)
        st.markdown("---")
