import streamlit as st


def render_metric_card(title: str, value: str, delta: str = None):
    delta_html = (
        f"<p style='margin:6px 0 0 0; color:#10b981; font-size:0.78rem; font-weight:500;'>{delta}</p>"
        if delta else ""
    )
    st.markdown(
        f"""
    <div class="metric-card">
        <h4>{title}</h4>
        <h2>{value}</h2>
        {delta_html}
    </div>
    """,
        unsafe_allow_html=True,
    )


def render_report_card(report):
    priority = report.get("priority") or "Unknown"
    category = report.get("category") or "Uncategorized"
    status = report.get("status") or "Pending"
    desc = report.get("description") or ""
    ts = report.get("timestamp") or ""
    loc = report.get("location") or ""

    p_word = priority.split()[0].lower() if priority else "medium"
    s_word = status.lower().replace(" ", "-")
    desc_short = (desc[:140] + "...") if len(desc) > 140 else desc

    icons = {
        "Robbery": "🔫",
        "Theft": "💼",
        "Snatching": "📱",
        "Mobile Snatching": "📱",
        "Car Theft": "🚗",
        "Motorcycle Theft": "🏍️",
        "Assault": "⚠️",
        "Kidnapping": "🚨",
        "Harassment": "🚫",
        "Drug Activity": "💊",
        "Vandalism": "🔨",
        "Accident": "🚑",
        "Other": "📄",
    }
    icon = icons.get(category, "📄")

    loc_html = (
        f"<span style='color:#7c83a8; font-size:0.75rem;'>📍 {loc}</span>" if loc else ""
    )

    st.markdown(
        f"""
    <div class="glass-card">
        <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:12px; gap:12px; flex-wrap:wrap;">
            <div style="display:flex; align-items:center; gap:10px;">
                <span style="font-size:1.35rem;">{icon}</span>
                <div>
                    <p style="margin:0; font-family:'Syne',sans-serif; font-weight:700; font-size:1rem;
                              background:linear-gradient(135deg,#a78bfa,#06b6d4);
                              -webkit-background-clip:text; -webkit-text-fill-color:transparent;">
                        {category}
                    </p>
                    <p style="margin:2px 0 0 0; color:#667099; font-size:0.72rem;">Report #{report.get('id', '-')}</p>
                </div>
            </div>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
                <span class="badge badge-{p_word}">{priority}</span>
                <span class="badge badge-{s_word if s_word in ['pending','confirmed'] else 'pending'}">{status}</span>
            </div>
        </div>
        <p style="color:#c4c9e8; font-size:0.9rem; margin:0 0 12px 0; line-height:1.7;">{desc_short}</p>
        <div style="display:flex; gap:16px; flex-wrap:wrap; align-items:center;">
            {loc_html}
            <span style="color:#7c83a8; font-size:0.75rem;">🕒 {ts}</span>
        </div>
    </div>
    """,
        unsafe_allow_html=True,
    )
