import json
import streamlit as st
import pandas as pd

from components.sidebar import render_sidebar
from utils.style_loader import load_styles
from database.database import (
    init_db,
    get_all_reports,
    get_agent_runs,
    get_agent_steps,
    get_agent_actions,
    resolve_agent_action,
    apply_agent_action,
    get_report_by_id,
)
from ai_engine.agent_orchestrator import CrimeOpsAgent

st.set_page_config(page_title="AI Crime Intelligence | Ops Copilot", page_icon="🤖", layout="wide")
load_styles()
init_db()
render_sidebar()

if "agent_last_result" not in st.session_state:
    st.session_state.agent_last_result = None

reports = get_all_reports()
runs = get_agent_runs(limit=30)
pending = get_agent_actions(status="pending", limit=100)

# Hero
st.markdown(
    """
    <div class="glass-card" style="padding:22px 24px; margin-bottom:18px; background:linear-gradient(135deg, rgba(124,58,237,0.14), rgba(6,182,212,0.08));">
      <div style="display:flex; justify-content:space-between; gap:16px; align-items:flex-start; flex-wrap:wrap;">
        <div>
          <p style="margin:0 0 8px 0; color:#a78bfa; font-size:0.72rem; letter-spacing:1.6px; text-transform:uppercase; font-weight:700;">Agentic Workflow</p>
          <h1 style="font-size:2.2rem; margin:0 0 8px 0;">🤖 Ops Copilot</h1>
          <p style="color:#9aa3c7; font-size:0.98rem; margin:0; max-width:760px; line-height:1.7;">
            Goal-driven agent that selects tools, triages crime reports, plans patrol recommendations, logs every step, and waits for human approval before applying actions.
          </p>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <span class="status-chip status-completed">Tool-Using</span>
          <span class="status-chip status-pending">Human Approval</span>
          <span class="status-chip status-running">Audit Logged</span>
        </div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# KPI row
m1, m2, m3, m4 = st.columns(4)
with m1:
    st.metric("Reports Available", len(reports))
with m2:
    st.metric("Agent Runs", len(runs))
with m3:
    st.metric("Pending Actions", len(pending))
with m4:
    last_status = (dict(runs[0]).get("status") if runs else "none").title()
    st.metric("Last Run Status", last_status)

st.markdown("---")


def _status_chip(status: str) -> str:
    s = (status or "unknown").lower()
    cls = "status-pending"
    if s in ("completed", "approved"):
        cls = "status-completed"
    elif s in ("failed", "rejected"):
        cls = "status-failed"
    elif s in ("running", "pending"):
        cls = "status-running" if s == "running" else "status-pending"
    return f'<span class="status-chip {cls}">{s}</span>'


def _render_result(result: dict):
    if not result:
        st.markdown(
            """
            <div class="glass-card" style="text-align:center; padding:28px;">
              <p style="margin:0; color:#c4c9e8; font-size:1rem;">No agent run yet. Start with report triage or patrol planning.</p>
              <p class="small-muted" style="margin:8px 0 0 0;">The agent will show its tool calls, outputs, and recommended action here.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    status = result.get("status", "completed")
    color = "#10b981" if status == "completed" else "#f43f5e"
    st.markdown(
        f"""
        <div class="glass-card" style="border-left:4px solid {color};">
            <div style="display:flex; justify-content:space-between; gap:10px; align-items:center; flex-wrap:wrap; margin-bottom:8px;">
              <p style="color:#7c83a8; font-size:0.72rem; text-transform:uppercase; letter-spacing:1px; margin:0;">Agent Result</p>
              {_status_chip(status)}
            </div>
            <p style="color:#f0f0ff; margin:0; line-height:1.75; white-space:pre-wrap;">{result.get('final_output','')}</p>
            <p style="color:#7c83a8; font-size:0.78rem; margin:12px 0 0 0;">Run ID: {result.get('run_id','-')}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    steps = result.get("steps", [])
    if steps:
        with st.expander(f"Execution Trace ({len(steps)} tool call(s))", expanded=True):
            for s in steps:
                step_no = s.get("step")
                tool = s.get("tool")
                st.markdown(f"**Step {step_no}** · `{tool}`")
                c1, c2 = st.columns(2)
                with c1:
                    st.caption("Input")
                    st.code(json.dumps(s.get("args", {}), indent=2, default=str), language="json")
                with c2:
                    st.caption("Output")
                    st.code(json.dumps(s.get("result", {}), indent=2, default=str), language="json")


# Build report options
report_options = []
report_label_map = {}
for r in reports:
    rd = dict(r)
    label = f"#{rd['id']} | {rd.get('category') or 'Uncategorized'} | {rd.get('priority') or 'No Priority'} | {(rd.get('location') or 'Unknown')[:35]}"
    report_options.append(rd["id"])
    report_label_map[rd["id"]] = label

tab1, tab2, tab3 = st.tabs(["Run Agent", "Pending Actions", "Run History"])

with tab1:
    colA, colB = st.columns([1.2, 1], gap="large")

    with colA:
        st.markdown('<div class="section-panel">', unsafe_allow_html=True)
        st.markdown("### Report Triage Agent")
        st.caption("Automatically analyzes a report, saves AI insights, and proposes the next action for human review.")
        if report_options:
            selected_report_id = st.selectbox(
                "Select report",
                options=report_options,
                format_func=lambda rid: report_label_map.get(rid, str(rid)),
            )
            preview = get_report_by_id(int(selected_report_id))
            if preview:
                p = dict(preview)
                st.markdown(
                    f"""
                    <div style="margin:8px 0 12px 0; padding:12px 14px; border-radius:12px; background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.06);">
                      <p class="small-muted" style="margin:0 0 6px 0;">Report preview</p>
                      <p style="margin:0; color:#d7dcf2; line-height:1.6;">{(p.get('description') or '')[:260]}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            if st.button("Run Triage Agent", use_container_width=True, type="primary"):
                with st.spinner("Agent is analyzing report and choosing tools..."):
                    agent = CrimeOpsAgent()
                    result = agent.run(
                        goal="Triage crime report and recommend next operational action",
                        context={"report_id": int(selected_report_id), "workflow": "report_triage"},
                    )
                st.session_state.agent_last_result = result
                st.rerun()
        else:
            st.info("No reports found. Add reports first.")
        st.markdown('</div>', unsafe_allow_html=True)

    with colB:
        st.markdown('<div class="section-panel">', unsafe_allow_html=True)
        st.markdown("### Patrol Planning Agent")
        st.caption("Uses hotspot and route tools to recommend a patrol route and propose a deployment action.")
        with st.form("patrol_agent_form"):
            source = st.text_input("Source", placeholder="e.g. Jinnah Road, Quetta")
            destination = st.text_input("Destination", placeholder="e.g. Satellite Town, Quetta")
            radius_km = st.slider("Crime Radius (km)", 0.1, 1.5, 0.4, 0.1)
            submitted = st.form_submit_button("Run Patrol Planning Agent", use_container_width=True)
        if submitted:
            if not source.strip() or not destination.strip():
                st.error("Please provide both source and destination.")
            else:
                with st.spinner("Agent is planning patrol route and generating recommendation..."):
                    agent = CrimeOpsAgent()
                    result = agent.run(
                        goal="Plan patrol route and recommend deployment action",
                        context={
                            "workflow": "patrol_planning",
                            "source": source.strip(),
                            "destination": destination.strip(),
                            "radius_km": radius_km,
                        },
                    )
                st.session_state.agent_last_result = result
                st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)

    st.markdown("### Latest Agent Output")
    _render_result(st.session_state.agent_last_result)

with tab2:
    st.markdown("### Human Approval Queue")
    st.caption("The agent proposes actions. Approve or reject them here (human-in-the-loop).")
    pending = get_agent_actions(status="pending", limit=100)
    if not pending:
        st.success("No pending actions.")
    else:
        for row in pending:
            action = dict(row)
            payload = {}
            try:
                payload = json.loads(action.get("payload_json") or "{}")
            except Exception:
                payload = {"raw": action.get("payload_json")}

            title = f"Action #{action['id']} • {action['action_type']}"
            target = f"{action.get('target_type')}:{action.get('target_id')}"
            st.markdown(
                f"""
                <div class="glass-card" style="padding:16px 18px; margin-bottom:10px;">
                    <div style="display:flex; justify-content:space-between; gap:10px; align-items:center; flex-wrap:wrap;">
                      <p style="color:#f0f0ff; font-weight:700; margin:0;">{title}</p>
                      <span class="status-chip status-pending">pending</span>
                    </div>
                    <p style="color:#9aa3c7; margin:8px 0 6px 0; line-height:1.6;"><b style="color:#c4c9e8;">Reason:</b> {action.get('reason') or '-'}</p>
                    <p style="color:#7c83a8; font-size:0.8rem; margin:0;">Target: {target} | Run ID: {action.get('run_id')} | Created: {action.get('created_at')}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            with st.expander("Action Payload", expanded=False):
                st.code(json.dumps(payload, indent=2, default=str), language="json")

            b1, b2, b3 = st.columns([1, 1, 2])
            with b1:
                if st.button("Approve & Apply", key=f"approve_{action['id']}", type="primary"):
                    res = apply_agent_action(action["id"])
                    if res.get("ok"):
                        st.success(res.get("message"))
                    else:
                        st.error(res.get("message"))
                    st.rerun()
            with b2:
                if st.button("Reject", key=f"reject_{action['id']}"):
                    resolve_agent_action(action["id"], "rejected")
                    st.info("Action rejected.")
                    st.rerun()
            with b3:
                if action.get("target_type") == "report" and action.get("target_id"):
                    rep = get_report_by_id(int(action["target_id"]))
                    if rep:
                        repd = dict(rep)
                        st.caption(
                            f"Report #{repd['id']} | status: {repd.get('status')} | priority: {repd.get('priority')} | suspicious: {repd.get('suspicious_status')}"
                        )
            st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)

with tab3:
    st.markdown("### Agent Run History & Audit Log")
    runs = get_agent_runs(limit=30)
    if not runs:
        st.info("No agent runs yet.")
    else:
        run_rows = []
        for r in runs:
            rd = dict(r)
            run_rows.append(
                {
                    "Run ID": rd.get("id"),
                    "Goal": rd.get("goal"),
                    "Status": rd.get("status"),
                    "Created": rd.get("created_at"),
                    "Completed": rd.get("completed_at"),
                }
            )
        st.dataframe(pd.DataFrame(run_rows), use_container_width=True, hide_index=True)

        selected_run_id = st.selectbox(
            "Inspect run",
            options=[dict(r)["id"] for r in runs],
            format_func=lambda x: f"Run #{x}",
        )
        if selected_run_id:
            steps = get_agent_steps(int(selected_run_id))
            if not steps:
                st.warning("No steps logged for this run.")
            else:
                for s in steps:
                    sd = dict(s)
                    st.markdown(
                        f"**Step {sd.get('step_no')}** · `{sd.get('tool_name')}` · {_status_chip(sd.get('status'))}",
                        unsafe_allow_html=True,
                    )
                    c1, c2 = st.columns(2)
                    with c1:
                        st.caption("Input")
                        try:
                            st.code(json.dumps(json.loads(sd.get("tool_input") or "{}"), indent=2), language="json")
                        except Exception:
                            st.code(sd.get("tool_input") or "{}", language="json")
                    with c2:
                        st.caption("Output")
                        try:
                            st.code(json.dumps(json.loads(sd.get("tool_output") or "{}"), indent=2), language="json")
                        except Exception:
                            st.code(sd.get("tool_output") or "{}", language="json")

    st.markdown("---")
    st.markdown("#### Notes")
    st.info(
        "The agent uses Gemini tool-calling when available. If Gemini tool-calling fails, it falls back to a deterministic local agent loop so the demo still works. Actions are proposed and require human approval before application."
    )
