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

st.markdown("""
<div style="padding: 10px 0 20px 0;">
    <h1 style="font-size:2.4rem; margin-bottom:4px;">🤖 Ops Copilot (Agentic AI)</h1>
    <p style="color:#7c83a8; font-size:1rem; margin-top:0;">
        Goal-driven AI agent that triages reports, plans patrol actions, and proposes next steps with human approval.
    </p>
</div>
""", unsafe_allow_html=True)

if "agent_last_result" not in st.session_state:
    st.session_state.agent_last_result = None


def _render_result(result: dict):
    if not result:
        return
    status = result.get("status", "completed")
    color = "#10b981" if status == "completed" else "#f43f5e"
    st.markdown(
        f"""
        <div class="glass-card" style="border-left:4px solid {color};">
            <p style="color:#7c83a8; font-size:0.72rem; text-transform:uppercase; letter-spacing:1px; margin:0 0 6px 0;">Agent Result</p>
            <p style="color:#f0f0ff; margin:0; line-height:1.7;">{result.get('final_output','')}</p>
            <p style="color:#7c83a8; font-size:0.78rem; margin:10px 0 0 0;">Run ID: {result.get('run_id','-')} | Status: {status}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    steps = result.get("steps", [])
    if steps:
        with st.expander("Execution Trace (Tool Calls)", expanded=True):
            for s in steps:
                st.markdown(f"**Step {s.get('step')}** — `{s.get('tool')}`")
                c1, c2 = st.columns(2)
                with c1:
                    st.caption("Input")
                    st.code(json.dumps(s.get("args", {}), indent=2, default=str), language="json")
                with c2:
                    st.caption("Output")
                    st.code(json.dumps(s.get("result", {}), indent=2, default=str), language="json")


reports = get_all_reports()
report_options = []
report_label_map = {}
for r in reports:
    rd = dict(r)
    label = f"#{rd['id']} | {rd.get('category') or 'Uncategorized'} | {rd.get('priority') or 'No Priority'} | {(rd.get('location') or 'Unknown')[:35]}"
    report_options.append(rd["id"])
    report_label_map[rd["id"]] = label

tab1, tab2, tab3 = st.tabs(["Run Agent", "Pending Actions", "Run History"])

with tab1:
    colA, colB = st.columns([1.2, 1])
    with colA:
        st.markdown("<h3>Auto-Triage a Crime Report</h3>", unsafe_allow_html=True)
        if report_options:
            selected_report_id = st.selectbox(
                "Select report",
                options=report_options,
                format_func=lambda rid: report_label_map.get(rid, str(rid)),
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

    with colB:
        st.markdown("<h3>Patrol Planning Copilot</h3>", unsafe_allow_html=True)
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

    st.markdown("---")
    st.markdown("<h3>Latest Agent Output</h3>", unsafe_allow_html=True)
    _render_result(st.session_state.agent_last_result)

with tab2:
    st.markdown("<h3>Human Approval Queue</h3>", unsafe_allow_html=True)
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

            title = f"Action #{action['id']} • {action['action_type']} • target={action.get('target_type')}:{action.get('target_id')}"
            with st.container():
                st.markdown(
                    f"""
                    <div class="glass-card" style="padding:16px 18px;">
                        <p style="color:#f0f0ff; font-weight:700; margin:0 0 6px 0;">{title}</p>
                        <p style="color:#c4c9e8; margin:0 0 8px 0;">Reason: {action.get('reason') or '-'}</p>
                        <p style="color:#7c83a8; font-size:0.8rem; margin:0;">Run ID: {action.get('run_id')} | Created: {action.get('created_at')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                with st.expander("Action Payload", expanded=False):
                    st.code(json.dumps(payload, indent=2, default=str), language="json")

                b1, b2, b3 = st.columns([1, 1, 2])
                with b1:
                    if st.button("Approve & Apply", key=f"approve_{action['id']}"):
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
                            st.caption(f"Report #{repd['id']} status: {repd.get('status')} | priority: {repd.get('priority')} | suspicious: {repd.get('suspicious_status')}")

with tab3:
    st.markdown("<h3>Agent Run History & Audit Log</h3>", unsafe_allow_html=True)
    runs = get_agent_runs(limit=30)
    if not runs:
        st.info("No agent runs yet.")
    else:
        run_rows = []
        for r in runs:
            rd = dict(r)
            run_rows.append({
                "Run ID": rd.get("id"),
                "Goal": rd.get("goal"),
                "Status": rd.get("status"),
                "Created": rd.get("created_at"),
                "Completed": rd.get("completed_at"),
            })
        st.dataframe(pd.DataFrame(run_rows), use_container_width=True, hide_index=True)

        selected_run_id = st.selectbox("Inspect run", options=[dict(r)["id"] for r in runs], format_func=lambda x: f"Run #{x}")
        if selected_run_id:
            steps = get_agent_steps(int(selected_run_id))
            if not steps:
                st.warning("No steps logged for this run.")
            else:
                for s in steps:
                    sd = dict(s)
                    st.markdown(f"**Step {sd.get('step_no')}** — `{sd.get('tool_name')}` ({sd.get('status')})")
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
    st.markdown(
        """
        - The agent uses Gemini tool-calling when `GEMINI_API_KEY` is configured; otherwise it falls back to a deterministic local agent loop.
        - Actions are **proposed** by the agent and require human approval before being applied.
        - This gives you an auditable agent workflow (runs, tool steps, and actions).
        """
    )
