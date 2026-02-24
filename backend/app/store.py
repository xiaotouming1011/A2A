from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from .adapters import execute_agent
from .db import get_conn
from .schemas import (
    A2ACallRequest,
    AgentCreate,
    ChatMessageCreate,
    ChatRoomCreate,
    MemberAdd,
    WorkflowCreate,
    WorkflowRunRequest,
    WorkspaceCreate,
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decode_json_list(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    if isinstance(parsed, list):
        return [str(v) for v in parsed]
    return []


def _row_to_agent(row: Any) -> dict[str, Any]:
    return {
        "agent_uid": row["agent_uid"],
        "name": row["name"],
        "owner": row["owner"],
        "capabilities": _decode_json_list(row["capabilities"]),
        "endpoint": row["endpoint"],
        "execution_mode": row["execution_mode"],
        "is_public": bool(row["is_public"]),
        "created_at": row["created_at"],
    }


def _row_to_workspace(row: Any) -> dict[str, Any]:
    return {
        "workspace_uid": row["workspace_uid"],
        "name": row["name"],
        "owner": row["owner"],
        "description": row["description"],
        "created_at": row["created_at"],
    }


def _row_to_chat_room(row: Any) -> dict[str, Any]:
    return {
        "room_uid": row["room_uid"],
        "workspace_uid": row["workspace_uid"],
        "name": row["name"],
        "created_by": row["created_by"],
        "created_at": row["created_at"],
    }


def _row_to_chat_message(row: Any) -> dict[str, Any]:
    return {
        "message_uid": row["message_uid"],
        "room_uid": row["room_uid"],
        "sender_type": row["sender_type"],
        "sender_id": row["sender_id"],
        "content": row["content"],
        "mentions": _decode_json_list(row["mentions"]),
        "created_at": row["created_at"],
    }


def _extract_mentions(content: str) -> list[str]:
    matches = re.findall(r"@([A-Za-z0-9_-]+)", content or "")
    uniq: list[str] = []
    seen: set[str] = set()
    for m in matches:
        if m not in seen:
            uniq.append(m)
            seen.add(m)
    return uniq


def _build_room_history_text(conn: Any, room_id: int, limit: int = 60) -> str:
    rows = conn.execute(
        """
        SELECT
            cm.sender_type,
            cm.sender_id,
            cm.content,
            a.name AS agent_name
        FROM chat_messages cm
        LEFT JOIN agents a
          ON cm.sender_type = 'agent' AND a.agent_uid = cm.sender_id
        WHERE cm.room_id = ?
        ORDER BY cm.created_at DESC
        LIMIT ?
        """,
        (room_id, max(1, min(limit, 200))),
    ).fetchall()

    if not rows:
        return "(empty)"

    lines: list[str] = []
    for row in reversed(rows):
        if row["sender_type"] == "agent":
            sender_label = row["agent_name"] or row["sender_id"]
        else:
            sender_label = row["sender_id"]
        lines.append(f"{sender_label}: {row['content']}")
    return "\n".join(lines)


def create_agent(payload: AgentCreate) -> dict[str, Any]:
    agent_uid = f"agt_{uuid4().hex[:12]}"
    created_at = now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO agents (
                agent_uid, name, owner, capabilities, endpoint,
                execution_mode, is_public, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                agent_uid,
                payload.name,
                payload.owner,
                json.dumps(payload.capabilities, ensure_ascii=False),
                payload.endpoint,
                payload.execution_mode,
                int(payload.is_public),
                created_at,
            ),
        )
        row = conn.execute(
            "SELECT * FROM agents WHERE agent_uid = ?", (agent_uid,)
        ).fetchone()
    return _row_to_agent(row)


def list_agents(public_only: bool = False) -> list[dict[str, Any]]:
    query = "SELECT * FROM agents"
    params: tuple[Any, ...] = ()
    if public_only:
        query += " WHERE is_public = 1"
    query += " ORDER BY created_at DESC"

    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_agent(r) for r in rows]


def delete_agent(agent_uid: str) -> dict[str, Any]:
    with get_conn() as conn:
        agent = _get_agent_row(conn, agent_uid)
        conn.execute("DELETE FROM agents WHERE id = ?", (agent["id"],))
    return {"deleted": True, "agent_uid": agent_uid}


def create_workspace(payload: WorkspaceCreate) -> dict[str, Any]:
    workspace_uid = f"wsp_{uuid4().hex[:12]}"
    created_at = now_iso()

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO workspaces (workspace_uid, name, owner, description, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (workspace_uid, payload.name, payload.owner, payload.description, created_at),
        )
        row = conn.execute(
            "SELECT * FROM workspaces WHERE workspace_uid = ?", (workspace_uid,)
        ).fetchone()
    return _row_to_workspace(row)


def list_workspaces() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM workspaces ORDER BY created_at DESC"
        ).fetchall()
    return [_row_to_workspace(r) for r in rows]


def delete_workspace(workspace_uid: str) -> dict[str, Any]:
    with get_conn() as conn:
        workspace = _get_workspace_row(conn, workspace_uid)
        conn.execute("DELETE FROM workspaces WHERE id = ?", (workspace["id"],))
    return {"deleted": True, "workspace_uid": workspace_uid}


def _get_workspace_row(conn: Any, workspace_uid: str) -> Any:
    row = conn.execute(
        "SELECT * FROM workspaces WHERE workspace_uid = ?", (workspace_uid,)
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return row


def _get_agent_row(conn: Any, agent_uid: str) -> Any:
    row = conn.execute("SELECT * FROM agents WHERE agent_uid = ?", (agent_uid,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Agent not found: {agent_uid}")
    return row


def add_workspace_member(workspace_uid: str, payload: MemberAdd) -> dict[str, Any]:
    created_at = now_iso()
    with get_conn() as conn:
        workspace = _get_workspace_row(conn, workspace_uid)
        agent = _get_agent_row(conn, payload.agent_uid)

        conn.execute(
            """
            INSERT INTO workspace_members (
                workspace_id, agent_id, role, can_call, can_share_data, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(workspace_id, agent_id)
            DO UPDATE SET
                role = excluded.role,
                can_call = excluded.can_call,
                can_share_data = excluded.can_share_data
            """,
            (
                workspace["id"],
                agent["id"],
                payload.role,
                int(payload.can_call),
                int(payload.can_share_data),
                created_at,
            ),
        )

    return get_workspace_detail(workspace_uid)


def get_workspace_detail(workspace_uid: str) -> dict[str, Any]:
    with get_conn() as conn:
        workspace = _get_workspace_row(conn, workspace_uid)
        rows = conn.execute(
            """
            SELECT
                a.agent_uid,
                a.name AS agent_name,
                wm.role,
                wm.can_call,
                wm.can_share_data
            FROM workspace_members wm
            JOIN agents a ON a.id = wm.agent_id
            WHERE wm.workspace_id = ?
            ORDER BY wm.created_at ASC
            """,
            (workspace["id"],),
        ).fetchall()

    members = [
        {
            "agent_uid": r["agent_uid"],
            "agent_name": r["agent_name"],
            "role": r["role"],
            "can_call": bool(r["can_call"]),
            "can_share_data": bool(r["can_share_data"]),
        }
        for r in rows
    ]
    result = _row_to_workspace(workspace)
    result["members"] = members
    return result


def _get_chat_room_row(conn: Any, room_uid: str) -> Any:
    row = conn.execute(
        """
        SELECT cr.*, ws.workspace_uid
        FROM chat_rooms cr
        JOIN workspaces ws ON ws.id = cr.workspace_id
        WHERE cr.room_uid = ?
        """,
        (room_uid,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Chat room not found")
    return row


def create_chat_room(workspace_uid: str, payload: ChatRoomCreate) -> dict[str, Any]:
    room_uid = f"room_{uuid4().hex[:12]}"
    created_at = now_iso()
    with get_conn() as conn:
        workspace = _get_workspace_row(conn, workspace_uid)
        conn.execute(
            """
            INSERT INTO chat_rooms (room_uid, workspace_id, name, created_by, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (room_uid, workspace["id"], payload.name, payload.created_by, created_at),
        )
        room = conn.execute(
            """
            SELECT cr.*, ws.workspace_uid
            FROM chat_rooms cr
            JOIN workspaces ws ON ws.id = cr.workspace_id
            WHERE cr.room_uid = ?
            """,
            (room_uid,),
        ).fetchone()
    return _row_to_chat_room(room)


def list_chat_rooms(workspace_uid: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        workspace = _get_workspace_row(conn, workspace_uid)
        rows = conn.execute(
            """
            SELECT cr.*, ws.workspace_uid
            FROM chat_rooms cr
            JOIN workspaces ws ON ws.id = cr.workspace_id
            WHERE cr.workspace_id = ?
            ORDER BY cr.created_at DESC
            """,
            (workspace["id"],),
        ).fetchall()
    return [_row_to_chat_room(r) for r in rows]


def list_chat_messages(room_uid: str, limit: int = 200) -> list[dict[str, Any]]:
    fetch_limit = min(max(limit, 1), 500)
    with get_conn() as conn:
        room = _get_chat_room_row(conn, room_uid)
        rows = conn.execute(
            """
            SELECT cm.*, cr.room_uid
            FROM chat_messages cm
            JOIN chat_rooms cr ON cr.id = cm.room_id
            WHERE cm.room_id = ?
            ORDER BY cm.created_at ASC
            LIMIT ?
            """,
            (room["id"], fetch_limit),
        ).fetchall()
    return [_row_to_chat_message(r) for r in rows]


def post_chat_message(room_uid: str, payload: ChatMessageCreate) -> dict[str, Any]:
    created_at = now_iso()
    message_uid = f"msg_{uuid4().hex[:12]}"
    mentions = _extract_mentions(payload.content)

    with get_conn() as conn:
        room = _get_chat_room_row(conn, room_uid)
        workspace_id = room["workspace_id"]

        if payload.sender_type == "agent":
            _resolve_member(conn, workspace_id, payload.sender_id)

        conn.execute(
            """
            INSERT INTO chat_messages (
                message_uid, room_id, sender_type, sender_id, content, mentions, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message_uid,
                room["id"],
                payload.sender_type,
                payload.sender_id,
                payload.content,
                json.dumps(mentions, ensure_ascii=False),
                created_at,
            ),
        )
        created = {
            "message_uid": message_uid,
            "room_uid": room_uid,
            "sender_type": payload.sender_type,
            "sender_id": payload.sender_id,
            "content": payload.content,
            "mentions": mentions,
            "created_at": created_at,
        }

        member_rows = conn.execute(
            """
            SELECT a.*
            FROM workspace_members wm
            JOIN agents a ON a.id = wm.agent_id
            WHERE wm.workspace_id = ? AND wm.can_call = 1
            ORDER BY wm.created_at ASC
            """,
            (workspace_id,),
        ).fetchall()

        agent_replies: list[dict[str, Any]] = []
        mention_text = ", ".join(mentions) if mentions else "none"
        directory = ", ".join(f"{m['name']}({m['agent_uid']})" for m in member_rows) or "none"
        for member in member_rows:
            agent_uid = member["agent_uid"]
            if payload.sender_type == "agent" and payload.sender_id == agent_uid:
                continue

            history_text = _build_room_history_text(conn, room["id"], limit=80)
            task = (
                "你在一个平权群聊中，所有成员都能看到完整聊天历史（包含其他agent发言）。"
                f"\n发送者: {payload.sender_type}:{payload.sender_id}"
                f"\n消息内容: {payload.content}"
                f"\n被@成员: {mention_text}"
                f"\n群成员目录: {directory}"
                f"\n最近聊天历史:\n{history_text}"
                "\n请输出简洁中文回复。如需点名请使用 @agent_uid。"
            )
            try:
                reply_content = execute_agent(
                    agent_name=member["name"],
                    capabilities=_decode_json_list(member["capabilities"]),
                    task=task,
                    execution_mode=member["execution_mode"],
                )
            except Exception as exc:  # noqa: BLE001
                reply_content = f"执行失败: {exc}"

            reply_mentions = _extract_mentions(reply_content)
            reply_uid = f"msg_{uuid4().hex[:12]}"
            reply_at = now_iso()
            conn.execute(
                """
                INSERT INTO chat_messages (
                    message_uid, room_id, sender_type, sender_id, content, mentions, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    reply_uid,
                    room["id"],
                    "agent",
                    agent_uid,
                    reply_content,
                    json.dumps(reply_mentions, ensure_ascii=False),
                    reply_at,
                ),
            )
            agent_replies.append(
                {
                    "message_uid": reply_uid,
                    "room_uid": room_uid,
                    "sender_type": "agent",
                    "sender_id": agent_uid,
                    "content": reply_content,
                    "mentions": reply_mentions,
                    "created_at": reply_at,
                }
            )

    return {"room_uid": room_uid, "created": created, "agent_replies": agent_replies}


def _resolve_member(conn: Any, workspace_id: int, agent_uid: str) -> Any:
    row = conn.execute(
        """
        SELECT a.*, wm.role, wm.can_call, wm.can_share_data
        FROM workspace_members wm
        JOIN agents a ON a.id = wm.agent_id
        WHERE wm.workspace_id = ? AND a.agent_uid = ?
        """,
        (workspace_id, agent_uid),
    ).fetchone()
    if not row:
        raise HTTPException(
            status_code=403,
            detail=f"Agent {agent_uid} is not a member of this workspace",
        )
    return row


def call_agent_a2a(payload: A2ACallRequest) -> dict[str, Any]:
    call_uid = f"call_{uuid4().hex[:12]}"
    created_at = now_iso()
    with get_conn() as conn:
        workspace = _get_workspace_row(conn, payload.workspace_uid)
        from_member = _resolve_member(conn, workspace["id"], payload.from_agent_uid)
        to_member = _resolve_member(conn, workspace["id"], payload.to_agent_uid)

        if not bool(from_member["can_call"]):
            raise HTTPException(status_code=403, detail="Caller does not have call permission")

        try:
            response = execute_agent(
                agent_name=to_member["name"],
                capabilities=_decode_json_list(to_member["capabilities"]),
                task=payload.task,
                execution_mode=to_member["execution_mode"],
            )
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"Agent execution failed: {exc}") from exc

        conn.execute(
            """
            INSERT INTO a2a_calls (
                call_uid, workspace_id, from_agent_id, to_agent_id,
                task, response, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                call_uid,
                workspace["id"],
                from_member["id"],
                to_member["id"],
                payload.task,
                response,
                "success",
                created_at,
            ),
        )

    return {
        "call_uid": call_uid,
        "status": "success",
        "from_agent_uid": payload.from_agent_uid,
        "to_agent_uid": payload.to_agent_uid,
        "response": response,
        "created_at": created_at,
    }


def create_workflow(workspace_uid: str, payload: WorkflowCreate) -> dict[str, Any]:
    workflow_uid = f"wfl_{uuid4().hex[:12]}"
    created_at = now_iso()

    with get_conn() as conn:
        workspace = _get_workspace_row(conn, workspace_uid)

        for agent_uid in payload.chain_agent_uids:
            _resolve_member(conn, workspace["id"], agent_uid)

        conn.execute(
            """
            INSERT INTO workflows (
                workflow_uid, workspace_id, name,
                chain_agent_uids, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                workflow_uid,
                workspace["id"],
                payload.name,
                json.dumps(payload.chain_agent_uids, ensure_ascii=False),
                payload.created_by,
                created_at,
            ),
        )

    return get_workflow(workflow_uid)


def get_workflow(workflow_uid: str) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT w.*, ws.workspace_uid
            FROM workflows w
            JOIN workspaces ws ON ws.id = w.workspace_id
            WHERE w.workflow_uid = ?
            """,
            (workflow_uid,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Workflow not found")

    return {
        "workflow_uid": row["workflow_uid"],
        "workspace_uid": row["workspace_uid"],
        "name": row["name"],
        "chain_agent_uids": _decode_json_list(row["chain_agent_uids"]),
        "created_by": row["created_by"],
        "created_at": row["created_at"],
    }


def list_workflows(workspace_uid: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        workspace = _get_workspace_row(conn, workspace_uid)
        rows = conn.execute(
            "SELECT workflow_uid FROM workflows WHERE workspace_id = ? ORDER BY created_at DESC",
            (workspace["id"],),
        ).fetchall()

    return [get_workflow(r["workflow_uid"]) for r in rows]


def run_workflow(workflow_uid: str, payload: WorkflowRunRequest) -> dict[str, Any]:
    run_uid = f"run_{uuid4().hex[:12]}"
    created_at = now_iso()

    with get_conn() as conn:
        workflow = conn.execute(
            "SELECT * FROM workflows WHERE workflow_uid = ?", (workflow_uid,)
        ).fetchone()
        if not workflow:
            raise HTTPException(status_code=404, detail="Workflow not found")

        chain = _decode_json_list(workflow["chain_agent_uids"])
        if not chain:
            raise HTTPException(status_code=400, detail="Workflow chain is empty")

        conn.execute(
            """
            INSERT INTO workflow_runs (run_uid, workflow_id, input_text, final_output, status, created_at)
            VALUES (?, ?, ?, NULL, ?, ?)
            """,
            (run_uid, workflow["id"], payload.input_text, "running", created_at),
        )

        run = conn.execute(
            "SELECT id FROM workflow_runs WHERE run_uid = ?", (run_uid,)
        ).fetchone()
        if not run:
            raise HTTPException(status_code=500, detail="Failed to start workflow run")

        current_input = payload.input_text
        steps: list[dict[str, Any]] = []

        for idx, agent_uid in enumerate(chain, start=1):
            member = _resolve_member(conn, workflow["workspace_id"], agent_uid)
            step_at = now_iso()
            try:
                output = execute_agent(
                    agent_name=member["name"],
                    capabilities=_decode_json_list(member["capabilities"]),
                    task=current_input,
                    execution_mode=member["execution_mode"],
                )
            except Exception as exc:  # noqa: BLE001
                error_text = f"Agent {agent_uid} execution failed: {exc}"
                conn.execute(
                    """
                    INSERT INTO workflow_run_steps (
                        run_id, step_index, agent_uid,
                        input_text, output_text, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (run["id"], idx, agent_uid, current_input, error_text, "failed", step_at),
                )
                conn.execute(
                    """
                    UPDATE workflow_runs
                    SET final_output = ?, status = ?
                    WHERE id = ?
                    """,
                    (error_text, "failed", run["id"]),
                )
                raise HTTPException(status_code=502, detail=error_text) from exc

            conn.execute(
                """
                INSERT INTO workflow_run_steps (
                    run_id, step_index, agent_uid,
                    input_text, output_text, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run["id"], idx, agent_uid, current_input, output, "success", step_at),
            )
            steps.append(
                {
                    "step_index": idx,
                    "agent_uid": agent_uid,
                    "input_text": current_input,
                    "output_text": output,
                    "status": "success",
                    "created_at": step_at,
                }
            )
            current_input = output

        conn.execute(
            """
            UPDATE workflow_runs
            SET final_output = ?, status = ?
            WHERE id = ?
            """,
            (current_input, "success", run["id"]),
        )

    result = {
        "run_uid": run_uid,
        "workflow_uid": workflow_uid,
        "status": "success",
        "input_text": payload.input_text,
        "final_output": current_input,
        "created_at": created_at,
        "steps": steps,
    }
    return result


def get_run(run_uid: str) -> dict[str, Any]:
    with get_conn() as conn:
        run = conn.execute(
            """
            SELECT wr.*, w.workflow_uid
            FROM workflow_runs wr
            JOIN workflows w ON w.id = wr.workflow_id
            WHERE wr.run_uid = ?
            """,
            (run_uid,),
        ).fetchone()

        if not run:
            raise HTTPException(status_code=404, detail="Run not found")

        step_rows = conn.execute(
            """
            SELECT step_index, agent_uid, input_text, output_text, status, created_at
            FROM workflow_run_steps
            WHERE run_id = ?
            ORDER BY step_index ASC
            """,
            (run["id"],),
        ).fetchall()

    steps = [
        {
            "step_index": s["step_index"],
            "agent_uid": s["agent_uid"],
            "input_text": s["input_text"],
            "output_text": s["output_text"],
            "status": s["status"],
            "created_at": s["created_at"],
        }
        for s in step_rows
    ]

    return {
        "run_uid": run["run_uid"],
        "workflow_uid": run["workflow_uid"],
        "status": run["status"],
        "input_text": run["input_text"],
        "final_output": run["final_output"],
        "created_at": run["created_at"],
        "steps": steps,
    }


def list_runs(workflow_uid: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        workflow = conn.execute(
            "SELECT id FROM workflows WHERE workflow_uid = ?", (workflow_uid,)
        ).fetchone()
        if not workflow:
            raise HTTPException(status_code=404, detail="Workflow not found")

        rows = conn.execute(
            "SELECT run_uid FROM workflow_runs WHERE workflow_id = ? ORDER BY created_at DESC",
            (workflow["id"],),
        ).fetchall()

    return [get_run(r["run_uid"]) for r in rows]
