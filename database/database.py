from .db_config import get_db_connection
from .models import CrimeReport
import json
from datetime import datetime, timezone


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            description TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            status TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            name TEXT,
            contact_no TEXT,
            witness_info TEXT,
            location TEXT,
            category TEXT,
            priority TEXT,
            summary TEXT,
            authenticity_score INTEGER,
            suspicious_status TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS agent_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            goal TEXT NOT NULL,
            input_json TEXT,
            status TEXT NOT NULL,
            final_output TEXT,
            created_at TEXT NOT NULL,
            completed_at TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS agent_steps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            step_no INTEGER NOT NULL,
            tool_name TEXT NOT NULL,
            tool_input TEXT,
            tool_output TEXT,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(run_id) REFERENCES agent_runs(id)
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS agent_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            action_type TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id INTEGER,
            payload_json TEXT,
            status TEXT NOT NULL,
            reason TEXT,
            created_at TEXT NOT NULL,
            resolved_at TEXT,
            FOREIGN KEY(run_id) REFERENCES agent_runs(id)
        )
    ''')
    conn.commit()
    conn.close()

def drop_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DROP TABLE IF EXISTS reports')
    conn.commit()
    conn.close()

def insert_report(report: CrimeReport) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO reports (description, latitude, longitude, status, timestamp, 
                             name, contact_no, witness_info, location,
                             category, priority, summary, authenticity_score, suspicious_status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        report.description, report.latitude, report.longitude, report.status, report.timestamp,
        report.name, report.contact_no, report.witness_info, report.location,
        report.category, report.priority, report.summary, report.authenticity_score, report.suspicious_status
    ))
    conn.commit()
    report_id = cursor.lastrowid
    conn.close()
    return report_id

def get_all_reports():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM reports ORDER BY id DESC')
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_report_by_id(report_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM reports WHERE id = ?', (report_id,))
    row = cursor.fetchone()
    conn.close()
    return row

def update_report_status(report_id: int, new_status: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('UPDATE reports SET status = ? WHERE id = ?', (new_status, report_id))
    conn.commit()
    conn.close()

def update_ai_insights(report_id: int, summary: str, authenticity_score: int, suspicious_status: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE reports 
        SET summary = ?, authenticity_score = ?, suspicious_status = ? 
        WHERE id = ?
    ''', (summary, authenticity_score, suspicious_status, report_id))
    conn.commit()
    conn.close()

def update_report_analysis(report_id: int, category: str = None, priority: str = None,
                            summary: str = None, authenticity_score: int = None,
                            suspicious_status: str = None, status: str = None):
    conn = get_db_connection()
    cursor = conn.cursor()
    fields = []
    values = []
    if category is not None:
        fields.append("category = ?")
        values.append(category)
    if priority is not None:
        fields.append("priority = ?")
        values.append(priority)
    if summary is not None:
        fields.append("summary = ?")
        values.append(summary)
    if authenticity_score is not None:
        fields.append("authenticity_score = ?")
        values.append(authenticity_score)
    if suspicious_status is not None:
        fields.append("suspicious_status = ?")
        values.append(suspicious_status)
    if status is not None:
        fields.append("status = ?")
        values.append(status)
    if not fields:
        conn.close()
        return
    values.append(report_id)
    cursor.execute(f"UPDATE reports SET {', '.join(fields)} WHERE id = ?", values)
    conn.commit()
    conn.close()


def get_recent_reports(limit: int = 10):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM reports ORDER BY id DESC LIMIT ?', (limit,))
    rows = cursor.fetchall()
    conn.close()
    return rows


def create_agent_run(goal: str, input_payload: dict = None, status: str = "running") -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''INSERT INTO agent_runs (goal, input_json, status, final_output, created_at, completed_at)
           VALUES (?, ?, ?, ?, ?, ?)''',
        (goal, json.dumps(input_payload or {}), status, None, _utc_now(), None)
    )
    conn.commit()
    run_id = cursor.lastrowid
    conn.close()
    return run_id


def complete_agent_run(run_id: int, status: str, final_output: str = None):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''UPDATE agent_runs SET status = ?, final_output = ?, completed_at = ? WHERE id = ?''',
        (status, final_output, _utc_now(), run_id)
    )
    conn.commit()
    conn.close()


def log_agent_step(run_id: int, step_no: int, tool_name: str, tool_input: dict = None,
                   tool_output: dict = None, status: str = "completed"):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''INSERT INTO agent_steps (run_id, step_no, tool_name, tool_input, tool_output, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (
            run_id,
            step_no,
            tool_name,
            json.dumps(tool_input or {}, default=str),
            json.dumps(tool_output or {}, default=str),
            status,
            _utc_now(),
        )
    )
    conn.commit()
    conn.close()


def create_agent_action(run_id: int, action_type: str, target_type: str, target_id: int = None,
                        payload: dict = None, status: str = "pending", reason: str = None) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''INSERT INTO agent_actions (run_id, action_type, target_type, target_id, payload_json, status, reason, created_at, resolved_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (
            run_id,
            action_type,
            target_type,
            target_id,
            json.dumps(payload or {}, default=str),
            status,
            reason,
            _utc_now(),
            None,
        )
    )
    conn.commit()
    action_id = cursor.lastrowid
    conn.close()
    return action_id


def get_agent_runs(limit: int = 20):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM agent_runs ORDER BY id DESC LIMIT ?', (limit,))
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_agent_steps(run_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM agent_steps WHERE run_id = ? ORDER BY step_no ASC, id ASC', (run_id,))
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_agent_actions(status: str = None, limit: int = 50):
    conn = get_db_connection()
    cursor = conn.cursor()
    if status:
        cursor.execute('SELECT * FROM agent_actions WHERE status = ? ORDER BY id DESC LIMIT ?', (status, limit))
    else:
        cursor.execute('SELECT * FROM agent_actions ORDER BY id DESC LIMIT ?', (limit,))
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_agent_action_by_id(action_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM agent_actions WHERE id = ?', (action_id,))
    row = cursor.fetchone()
    conn.close()
    return row


def resolve_agent_action(action_id: int, status: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        'UPDATE agent_actions SET status = ?, resolved_at = ? WHERE id = ?',
        (status, _utc_now(), action_id)
    )
    conn.commit()
    conn.close()


def apply_agent_action(action_id: int) -> dict:
    row = get_agent_action_by_id(action_id)
    if not row:
        return {"ok": False, "message": "Action not found"}
    action = dict(row)
    if action.get("status") != "pending":
        return {"ok": False, "message": f"Action is already {action.get('status')}"}

    payload = {}
    try:
        payload = json.loads(action.get("payload_json") or "{}")
    except Exception:
        payload = {}

    action_type = action.get("action_type")
    target_type = action.get("target_type")
    target_id = action.get("target_id")

    if target_type == "report" and target_id:
        if action_type == "escalate_report_for_review":
            update_report_status(int(target_id), payload.get("recommended_status", "Pending Review"))
        elif action_type == "mark_report_triaged":
            update_report_status(int(target_id), payload.get("recommended_status", "Confirmed"))
        elif action_type == "set_report_status":
            new_status = payload.get("status") or payload.get("recommended_status")
            if new_status:
                update_report_status(int(target_id), new_status)
        else:
            # no-op but still mark approved
            pass
    # patrol dispatch recommendation currently has no execution target; approval records operator acknowledgement

    resolve_agent_action(action_id, "approved")
    return {"ok": True, "message": "Action approved and applied"}


def delete_report(report_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM reports WHERE id = ?', (report_id,))
    conn.commit()
    conn.close()
