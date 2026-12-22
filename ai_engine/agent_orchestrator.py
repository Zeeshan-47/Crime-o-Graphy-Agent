import json
import os
from datetime import datetime
from typing import Any, Dict, List

from dotenv import load_dotenv

from database.database import (
    init_db,
    complete_agent_run,
    create_agent_action,
    create_agent_run,
    get_recent_reports,
    get_report_by_id,
    log_agent_step,
    update_report_analysis,
)
from ai_engine.crime_classifier import classify_crime
from ai_engine.priority_detector import detect_priority
from ai_engine.summary_generator import generate_summary
from ai_engine.fake_report_detector import detect_fake_report
from ai_engine.hotspot_predictor import get_hotspot_statistics
from ai_engine.route_engine import (
    geocode_location,
    get_routes_from_osrm,
    calculate_route_risk,
    classify_patrol_utility,
)
from ai_engine.route_analyzer import explain_patrol_utility

load_dotenv()

try:
    import google.generativeai as genai
except Exception:  # pragma: no cover
    genai = None


def _jsonable(value: Any) -> Any:
    try:
        json.dumps(value)
        return value
    except Exception:
        return str(value)


def _safe_report_dict(row: Any) -> Dict[str, Any]:
    if row is None:
        return {}
    d = dict(row)
    # keep payload compact
    keep = [
        "id", "description", "latitude", "longitude", "status", "timestamp",
        "location", "category", "priority", "summary", "authenticity_score", "suspicious_status"
    ]
    return {k: d.get(k) for k in keep if k in d}


class CrimeOpsAgent:
    """Goal-driven agent that can choose tools for crime-ops workflows."""

    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        self.model = None
        self._init_model()

    def _init_model(self):
        if not self.api_key or genai is None:
            self.model = None
            return
        try:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(
                model_name=self.model_name,
                tools=[self._tool_declarations()],
                system_instruction=(
                    "You are an AI Crime Intelligence Ops Agent. "
                    "You must use available tools to achieve the user's goal. "
                    "For triage goals: inspect report, run needed analysis tools, then propose next action. "
                    "For patrol planning: inspect hotspots and route options, then recommend a patrol action. "
                    "Do not guess missing facts; use tools. "
                    "When enough information is gathered, stop calling tools and return a concise final plan with: "
                    "1) what was found, 2) recommended action, 3) risk/priority rationale. "
                    "If an action should be taken, propose it explicitly (status update/escalation/patrol dispatch recommendation)."
                ),
            )
        except Exception:
            self.model = None

    def _tool_declarations(self):
        # Gemini python SDK accepts function declarations in this schema-like format.
        return {
            "function_declarations": [
                {
                    "name": "get_report",
                    "description": "Fetch a crime report by ID.",
                    "parameters": {
                        "type": "object",
                        "properties": {"report_id": {"type": "integer"}},
                        "required": ["report_id"],
                    },
                },
                {
                    "name": "list_recent_reports",
                    "description": "List recent crime reports for situational awareness.",
                    "parameters": {
                        "type": "object",
                        "properties": {"limit": {"type": "integer"}},
                    },
                },
                {
                    "name": "classify_crime_text",
                    "description": "Classify crime description into a category.",
                    "parameters": {
                        "type": "object",
                        "properties": {"description": {"type": "string"}},
                        "required": ["description"],
                    },
                },
                {
                    "name": "detect_priority_text",
                    "description": "Detect urgency/priority from a crime description.",
                    "parameters": {
                        "type": "object",
                        "properties": {"description": {"type": "string"}},
                        "required": ["description"],
                    },
                },
                {
                    "name": "generate_summary_text",
                    "description": "Generate a concise summary for a crime description.",
                    "parameters": {
                        "type": "object",
                        "properties": {"description": {"type": "string"}},
                        "required": ["description"],
                    },
                },
                {
                    "name": "detect_fake_report_text",
                    "description": "Estimate authenticity/suspicion for a crime description.",
                    "parameters": {
                        "type": "object",
                        "properties": {"description": {"type": "string"}},
                        "required": ["description"],
                    },
                },
                {
                    "name": "update_report_fields",
                    "description": "Persist AI analysis fields on a report. Use for saving triage outputs.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "report_id": {"type": "integer"},
                            "category": {"type": "string"},
                            "priority": {"type": "string"},
                            "summary": {"type": "string"},
                            "authenticity_score": {"type": "integer"},
                            "suspicious_status": {"type": "string"},
                            "status": {"type": "string"},
                        },
                        "required": ["report_id"],
                    },
                },
                {
                    "name": "propose_action",
                    "description": "Propose an operational action for human approval (status change, escalation, patrol dispatch).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "action_type": {"type": "string"},
                            "target_type": {"type": "string"},
                            "target_id": {"type": "integer"},
                            "reason": {"type": "string"},
                            "payload": {"type": "object"},
                        },
                        "required": ["action_type", "target_type", "reason"],
                    },
                },
                {
                    "name": "hotspot_stats",
                    "description": "Get hotspot statistics from recent reports (or all).",
                    "parameters": {
                        "type": "object",
                        "properties": {"limit": {"type": "integer"}},
                    },
                },
                {
                    "name": "plan_patrol_route",
                    "description": "Geocode source/destination and score route options for patrol utility using crime data.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "source": {"type": "string"},
                            "destination": {"type": "string"},
                            "radius_km": {"type": "number"},
                        },
                        "required": ["source", "destination"],
                    },
                },
            ]
        }

    # ---------- Tool implementations ----------
    def _tool_get_report(self, report_id: int) -> Dict[str, Any]:
        row = get_report_by_id(int(report_id))
        return {"report": _safe_report_dict(row)}

    def _tool_list_recent_reports(self, limit: int = 10) -> Dict[str, Any]:
        rows = get_recent_reports(limit=int(limit))
        return {"reports": [_safe_report_dict(r) for r in rows]}

    def _tool_classify(self, description: str) -> Dict[str, Any]:
        return {"category": classify_crime(description)}

    def _tool_priority(self, description: str) -> Dict[str, Any]:
        return {"priority": detect_priority(description)}

    def _tool_summary(self, description: str) -> Dict[str, Any]:
        return {"summary": generate_summary(description)}

    def _tool_fake(self, description: str) -> Dict[str, Any]:
        return detect_fake_report(description)

    def _tool_update_report(self, report_id: int, **fields) -> Dict[str, Any]:
        allowed = {"category", "priority", "summary", "authenticity_score", "suspicious_status", "status"}
        clean = {k: v for k, v in fields.items() if k in allowed}
        update_report_analysis(int(report_id), **clean)
        return {"updated": True, "report_id": int(report_id), "fields": clean}

    def _tool_hotspot_stats(self, limit: int = 200) -> Dict[str, Any]:
        rows = get_recent_reports(limit=int(limit)) if limit else get_recent_reports(200)
        # Reuse predictor stats by building a DataFrame-like list through pandas in caller context would be heavy;
        # compute minimal stats directly here to avoid extra imports/coupling.
        reports = [_safe_report_dict(r) for r in rows]
        total = len(reports)
        high_risk = sum(1 for r in reports if r.get("priority") == "High Priority")
        categories = [r.get("category") for r in reports if r.get("category")]
        most_common = max(set(categories), key=categories.count) if categories else "N/A"
        # top locations
        loc_counts: Dict[str, int] = {}
        for r in reports:
            loc = (r.get("location") or "Unknown").strip() or "Unknown"
            loc_counts[loc] = loc_counts.get(loc, 0) + 1
        top_locations = sorted(loc_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        return {
            "stats": {
                "total_reports": total,
                "high_risk_areas": high_risk,
                "most_common_crime": most_common,
                "top_locations": [{"location": k, "count": v} for k, v in top_locations],
            }
        }

    def _tool_plan_patrol_route(self, source: str, destination: str, radius_km: float = 0.4) -> Dict[str, Any]:
        src_lat, src_lon = geocode_location(source)
        dst_lat, dst_lon = geocode_location(destination)
        if not src_lat or not dst_lat:
            return {"error": "Could not geocode source or destination"}
        routes = get_routes_from_osrm(src_lat, src_lon, dst_lat, dst_lon)
        if not routes:
            return {"error": "No routes found"}

        # use recent reports for scoring
        import pandas as pd  # local import to keep module import light
        rows = get_recent_reports(500)
        crime_df = pd.DataFrame([_safe_report_dict(r) for r in rows]) if rows else pd.DataFrame()

        scored = []
        for route in routes:
            risk = calculate_route_risk(route["coords"], crime_df, float(radius_km))
            util = classify_patrol_utility(risk["risk_score"])
            scored.append({
                "route_index": route["index"],
                "distance_km": route["distance_km"],
                "duration_min": route["duration_min"],
                "risk_score": risk["risk_score"],
                "crime_count": risk["crime_count"],
                "high_priority_count": risk["high_priority_count"],
                "patrol_level": util["level"],
            })
        scored.sort(key=lambda r: (-r["risk_score"], -r["high_priority_count"], -r["crime_count"], r["duration_min"]))
        best = scored[0]
        # add short explanation (fallback-friendly)
        best["ai_explanation"] = explain_patrol_utility(
            best["route_index"], best["risk_score"], best["patrol_level"],
            best["crime_count"], best["high_priority_count"], best["distance_km"], best["duration_min"],
            source, destination
        )
        return {
            "source": source,
            "destination": destination,
            "recommended_route": best,
            "all_routes": scored,
        }

    def _dispatch_tool(self, run_id: int, name: str, args: Dict[str, Any], step_no: int) -> Dict[str, Any]:
        try:
            if name == "get_report":
                result = self._tool_get_report(args["report_id"])
            elif name == "list_recent_reports":
                result = self._tool_list_recent_reports(args.get("limit", 10))
            elif name == "classify_crime_text":
                result = self._tool_classify(args["description"])
            elif name == "detect_priority_text":
                result = self._tool_priority(args["description"])
            elif name == "generate_summary_text":
                result = self._tool_summary(args["description"])
            elif name == "detect_fake_report_text":
                result = self._tool_fake(args["description"])
            elif name == "update_report_fields":
                result = self._tool_update_report(**args)
            elif name == "propose_action":
                action_id = create_agent_action(
                    run_id=run_id,
                    action_type=args["action_type"],
                    target_type=args["target_type"],
                    target_id=args.get("target_id"),
                    payload=args.get("payload", {}),
                    status="pending",
                    reason=args.get("reason"),
                )
                result = {"proposed": True, "action_id": action_id, "status": "pending"}
            elif name == "hotspot_stats":
                result = self._tool_hotspot_stats(args.get("limit", 200))
            elif name == "plan_patrol_route":
                result = self._tool_plan_patrol_route(
                    args["source"], args["destination"], args.get("radius_km", 0.4)
                )
            else:
                result = {"error": f"Unknown tool: {name}"}
            log_agent_step(run_id, step_no, name, args, result, status="completed")
            return result
        except Exception as e:
            err = {"error": str(e)}
            log_agent_step(run_id, step_no, name, args, err, status="failed")
            return err

    # ---------- Orchestration ----------
    def run(self, goal: str, context: Dict[str, Any] = None, max_steps: int = 8) -> Dict[str, Any]:
        context = context or {}
        init_db()  # ensures agent tables exist on fresh deployments
        run_id = create_agent_run(goal=goal, input_payload=context, status="running")
        steps: List[Dict[str, Any]] = []
        try:
            if self.model is None:
                result = self._run_fallback(run_id, goal, context, steps)
            else:
                try:
                    result = self._run_with_gemini(run_id, goal, context, steps, max_steps=max_steps)
                except Exception as gemini_err:
                    # Fallback keeps the demo usable when model/tool-calling is unavailable.
                    log_agent_step(run_id, 0, "gemini_orchestrator_error", {"goal": goal, "model": self.model_name}, {"error": str(gemini_err)}, status="failed")
                    steps.append({"step": 0, "tool": "gemini_orchestrator_error", "args": {"goal": goal, "model": self.model_name}, "result": {"error": str(gemini_err)}})
                    result = self._run_fallback(run_id, goal, context, steps)
                    result["final_output"] = (
                        "Gemini tool-calling unavailable, used deterministic fallback agent.\n\n"
                        + result.get("final_output", "")
                    )
            complete_agent_run(run_id, status="completed", final_output=result.get("final_output", ""))
            result["run_id"] = run_id
            result["steps"] = steps
            return result
        except Exception as e:
            complete_agent_run(run_id, status="failed", final_output=str(e))
            return {
                "run_id": run_id,
                "status": "failed",
                "final_output": f"Agent failed: {e}",
                "steps": steps,
            }

    def _run_with_gemini(self, run_id: int, goal: str, context: Dict[str, Any], steps: List[Dict[str, Any]], max_steps: int = 8) -> Dict[str, Any]:
        prompt = (
            f"Goal: {goal}\n"
            f"Context JSON:\n{json.dumps(context, default=str)}\n\n"
            "Use tools as needed. Prefer minimal but sufficient tool calls. "
            "For report triage, save analysis fields and propose a human-review action if risk is high or suspicious."
        )
        chat = self.model.start_chat(enable_automatic_function_calling=False)
        response = chat.send_message(prompt)

        for step_no in range(1, max_steps + 1):
            parts = getattr(response.candidates[0].content, "parts", []) if response.candidates else []
            fn_calls = [p.function_call for p in parts if getattr(p, "function_call", None) and p.function_call.name]
            if not fn_calls:
                text = (response.text or "").strip() if hasattr(response, "text") else ""
                if not text:
                    text = "Agent completed tool execution but returned no summary."
                return {"status": "completed", "final_output": text}

            fn_responses = []
            for fc in fn_calls:
                name = fc.name
                args = dict(fc.args) if fc.args is not None else {}
                tool_result = self._dispatch_tool(run_id, name, args, step_no)
                steps.append({"step": step_no, "tool": name, "args": args, "result": tool_result})
                fn_responses.append({
                    "function_response": {
                        "name": name,
                        "response": {"result": _jsonable(tool_result)},
                    }
                })
                # if propose_action happened, we can still let model summarize after seeing result

            response = chat.send_message(fn_responses)

        # max steps reached; ask for summary
        try:
            response = chat.send_message("Max tool steps reached. Provide the best final recommendation based on gathered results.")
            final_text = (response.text or "Max steps reached. Review logged steps.").strip()
        except Exception:
            final_text = "Max steps reached. Review logged steps."
        return {"status": "completed", "final_output": final_text}

    def _run_fallback(self, run_id: int, goal: str, context: Dict[str, Any], steps: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Deterministic fallback when Gemini tool-calling is unavailable."""
        goal_l = goal.lower()
        step_no = 1

        if "triage" in goal_l or context.get("report_id"):
            report_id = int(context.get("report_id"))
            report = self._dispatch_tool(run_id, "get_report", {"report_id": report_id}, step_no); steps.append({"step": step_no, "tool": "get_report", "args": {"report_id": report_id}, "result": report}); step_no += 1
            desc = ((report.get("report") or {}).get("description")) or ""
            if not desc:
                return {"status": "completed", "final_output": f"Report #{report_id} not found."}

            cls = self._dispatch_tool(run_id, "classify_crime_text", {"description": desc}, step_no); steps.append({"step": step_no, "tool": "classify_crime_text", "args": {"description": desc}, "result": cls}); step_no += 1
            pri = self._dispatch_tool(run_id, "detect_priority_text", {"description": desc}, step_no); steps.append({"step": step_no, "tool": "detect_priority_text", "args": {"description": desc}, "result": pri}); step_no += 1
            summ = self._dispatch_tool(run_id, "generate_summary_text", {"description": desc}, step_no); steps.append({"step": step_no, "tool": "generate_summary_text", "args": {"description": desc}, "result": summ}); step_no += 1
            fake = self._dispatch_tool(run_id, "detect_fake_report_text", {"description": desc}, step_no); steps.append({"step": step_no, "tool": "detect_fake_report_text", "args": {"description": desc}, "result": fake}); step_no += 1

            update_args = {
                "report_id": report_id,
                "category": cls.get("category"),
                "priority": pri.get("priority"),
                "summary": summ.get("summary"),
                "authenticity_score": fake.get("authenticity_score"),
                "suspicious_status": fake.get("suspicious_status"),
            }
            upd = self._dispatch_tool(run_id, "update_report_fields", update_args, step_no); steps.append({"step": step_no, "tool": "update_report_fields", "args": update_args, "result": upd}); step_no += 1

            priority = (pri.get("priority") or "").lower()
            suspicious = (fake.get("suspicious_status") or "").lower()
            score = fake.get("authenticity_score")
            reason = f"Priority={pri.get('priority')}; suspicious={fake.get('suspicious_status')}; authenticity={score}"
            if "high" in priority or "suspicious" in suspicious:
                action = {
                    "action_type": "escalate_report_for_review",
                    "target_type": "report",
                    "target_id": report_id,
                    "reason": reason,
                    "payload": {"recommended_status": "Pending Review", "priority": pri.get("priority")},
                }
            else:
                action = {
                    "action_type": "mark_report_triaged",
                    "target_type": "report",
                    "target_id": report_id,
                    "reason": reason,
                    "payload": {"recommended_status": "Confirmed", "priority": pri.get("priority")},
                }
            prop = self._dispatch_tool(run_id, "propose_action", action, step_no); steps.append({"step": step_no, "tool": "propose_action", "args": action, "result": prop})

            final = (
                f"Triage completed for report #{report_id}. "
                f"Category={cls.get('category')}, Priority={pri.get('priority')}, "
                f"Suspicious={fake.get('suspicious_status')} ({fake.get('authenticity_score')}). "
                f"Proposed action: {action['action_type']} (pending human approval)."
            )
            return {"status": "completed", "final_output": final}

        if "patrol" in goal_l:
            src = context.get("source")
            dst = context.get("destination")
            stats = self._dispatch_tool(run_id, "hotspot_stats", {"limit": 200}, step_no); steps.append({"step": step_no, "tool": "hotspot_stats", "args": {"limit": 200}, "result": stats}); step_no += 1
            if src and dst:
                plan = self._dispatch_tool(run_id, "plan_patrol_route", {"source": src, "destination": dst, "radius_km": context.get("radius_km", 0.4)}, step_no)
                steps.append({"step": step_no, "tool": "plan_patrol_route", "args": {"source": src, "destination": dst, "radius_km": context.get("radius_km", 0.4)}, "result": plan}); step_no += 1
                rec = plan.get("recommended_route", {})
                if rec:
                    reason = f"Recommended patrol route score {rec.get('risk_score')}/100 with {rec.get('crime_count')} nearby incidents."
                    action = {
                        "action_type": "dispatch_patrol_recommendation",
                        "target_type": "route_plan",
                        "target_id": None,
                        "reason": reason,
                        "payload": {"source": src, "destination": dst, "recommended_route": rec},
                    }
                    prop = self._dispatch_tool(run_id, "propose_action", action, step_no)
                    steps.append({"step": step_no, "tool": "propose_action", "args": action, "result": prop})
                    final = f"Patrol plan generated for {src} -> {dst}. Recommended route #{rec.get('route_index', 0)+1} ({rec.get('patrol_level')}, utility {rec.get('risk_score')}/100). Action proposed for approval."
                    return {"status": "completed", "final_output": final}
            return {"status": "completed", "final_output": "Patrol goal received but missing source/destination. Hotspot stats were collected."}

        # Generic fallback
        stats = self._dispatch_tool(run_id, "hotspot_stats", {"limit": 100}, 1)
        steps.append({"step": 1, "tool": "hotspot_stats", "args": {"limit": 100}, "result": stats})
        return {"status": "completed", "final_output": "Agent collected hotspot stats. Provide a report ID for triage or source/destination for patrol planning."}
