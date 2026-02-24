from __future__ import annotations

from pathlib import Path
import re
import sys

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


PROMPT_LOG: list[str] = []


@pytest.fixture(autouse=True)
def patch_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    PROMPT_LOG.clear()

    def fake_generate(prompt: str) -> str:
        PROMPT_LOG.append(prompt)
        match = re.search(r"You are agent '([^']+)'", prompt)
        agent_name = match.group(1) if match else "agent"
        return f"{agent_name}: 我已读到群聊历史"

    monkeypatch.setattr("app.adapters._gemini_generate", fake_generate)


def build_client(tmp_path: Path) -> TestClient:
    import os

    os.environ["AGENTCIRCLE_DB"] = str(tmp_path / "test.db")
    from app.db import init_db
    from app.main import app

    init_db()
    return TestClient(app)


def create_agent(client: TestClient, name: str, owner: str = "team-alpha") -> str:
    response = client.post(
        "/api/agents",
        json={
            "name": name,
            "owner": owner,
            "capabilities": ["analysis"],
            "execution_mode": "gemini",
            "is_public": False,
        },
    )
    assert response.status_code == 200
    return response.json()["agent_uid"]


def test_a2a_call_happy_path(tmp_path: Path) -> None:
    client = build_client(tmp_path)

    a1 = create_agent(client, "planner")
    a2 = create_agent(client, "executor")

    wsp = client.post(
        "/api/workspaces",
        json={"name": "private-net", "owner": "team-alpha", "description": "demo"},
    ).json()["workspace_uid"]

    r1 = client.post(
        f"/api/workspaces/{wsp}/members",
        json={"agent_uid": a1, "role": "coordinator", "can_call": True, "can_share_data": True},
    )
    assert r1.status_code == 200

    r2 = client.post(
        f"/api/workspaces/{wsp}/members",
        json={"agent_uid": a2, "role": "worker", "can_call": True, "can_share_data": True},
    )
    assert r2.status_code == 200

    call = client.post(
        "/api/a2a/call",
        json={
            "workspace_uid": wsp,
            "from_agent_uid": a1,
            "to_agent_uid": a2,
            "task": "输出一个行动建议",
        },
    )
    assert call.status_code == 200
    data = call.json()
    assert data["status"] == "success"
    assert data["to_agent_uid"] == a2
    assert data["response"].startswith("executor:")


def test_workflow_run(tmp_path: Path) -> None:
    client = build_client(tmp_path)

    a1 = create_agent(client, "researcher")
    a2 = create_agent(client, "writer")

    wsp = client.post(
        "/api/workspaces",
        json={"name": "private-net", "owner": "team-alpha", "description": "demo"},
    ).json()["workspace_uid"]

    client.post(
        f"/api/workspaces/{wsp}/members",
        json={"agent_uid": a1, "role": "coordinator", "can_call": True, "can_share_data": True},
    )
    client.post(
        f"/api/workspaces/{wsp}/members",
        json={"agent_uid": a2, "role": "worker", "can_call": True, "can_share_data": True},
    )

    workflow = client.post(
        f"/api/workspaces/{wsp}/workflows",
        json={
            "name": "report-flow",
            "chain_agent_uids": [a1, a2],
            "created_by": "team-alpha",
        },
    )
    assert workflow.status_code == 200
    wf_uid = workflow.json()["workflow_uid"]

    run = client.post(
        f"/api/workflows/{wf_uid}/run",
        json={"input_text": "产出周报草案"},
    )
    assert run.status_code == 200
    data = run.json()
    assert data["status"] == "success"
    assert len(data["steps"]) == 2
    assert data["steps"][0]["agent_uid"] == a1
    assert data["steps"][1]["agent_uid"] == a2
    assert data["final_output"]


def test_delete_agent_and_workspace(tmp_path: Path) -> None:
    client = build_client(tmp_path)

    a1 = create_agent(client, "to-delete-agent")
    wsp = client.post(
        "/api/workspaces",
        json={"name": "to-delete-space", "owner": "team-alpha", "description": "demo"},
    ).json()["workspace_uid"]

    delete_agent_resp = client.delete(f"/api/agents/{a1}")
    assert delete_agent_resp.status_code == 200
    assert delete_agent_resp.json()["deleted"] is True

    agent_list = client.get("/api/agents")
    assert agent_list.status_code == 200
    assert all(agent["agent_uid"] != a1 for agent in agent_list.json())

    delete_workspace_resp = client.delete(f"/api/workspaces/{wsp}")
    assert delete_workspace_resp.status_code == 200
    assert delete_workspace_resp.json()["deleted"] is True

    workspace_list = client.get("/api/workspaces")
    assert workspace_list.status_code == 200
    assert all(space["workspace_uid"] != wsp for space in workspace_list.json())


def test_group_chat_broadcast(tmp_path: Path) -> None:
    client = build_client(tmp_path)

    a1 = create_agent(client, "agent-one")
    a2 = create_agent(client, "agent-two")

    wsp = client.post(
        "/api/workspaces",
        json={"name": "chat-space", "owner": "team-alpha", "description": "demo"},
    ).json()["workspace_uid"]

    client.post(
        f"/api/workspaces/{wsp}/members",
        json={"agent_uid": a1, "role": "worker", "can_call": True, "can_share_data": True},
    )
    client.post(
        f"/api/workspaces/{wsp}/members",
        json={"agent_uid": a2, "role": "worker", "can_call": True, "can_share_data": True},
    )

    room = client.post(
        f"/api/workspaces/{wsp}/chat-rooms",
        json={"name": "team-hub", "created_by": "team-alpha"},
    )
    assert room.status_code == 200
    room_uid = room.json()["room_uid"]

    post = client.post(
        f"/api/chat-rooms/{room_uid}/messages",
        json={
            "sender_type": "human",
            "sender_id": "user",
            "content": f"大家一起讨论这个问题，并请 @{a1} 先给意见",
        },
    )
    assert post.status_code == 200
    result = post.json()
    assert result["created"]["sender_type"] == "human"
    assert len(result["agent_replies"]) == 2
    assert {r["sender_id"] for r in result["agent_replies"]} == {a1, a2}

    messages = client.get(f"/api/chat-rooms/{room_uid}/messages?limit=50")
    assert messages.status_code == 200
    history = messages.json()
    assert len(history) == 3
    assert history[0]["sender_type"] == "human"


def test_group_chat_agents_can_see_peer_history(tmp_path: Path) -> None:
    client = build_client(tmp_path)

    a1 = create_agent(client, "chat-a")
    a2 = create_agent(client, "chat-b")

    wsp = client.post(
        "/api/workspaces",
        json={"name": "chat-visible", "owner": "team-alpha", "description": "demo"},
    ).json()["workspace_uid"]

    client.post(
        f"/api/workspaces/{wsp}/members",
        json={"agent_uid": a1, "role": "worker", "can_call": True, "can_share_data": True},
    )
    client.post(
        f"/api/workspaces/{wsp}/members",
        json={"agent_uid": a2, "role": "worker", "can_call": True, "can_share_data": True},
    )

    room_uid = client.post(
        f"/api/workspaces/{wsp}/chat-rooms",
        json={"name": "history-room", "created_by": "team-alpha"},
    ).json()["room_uid"]

    first_round = client.post(
        f"/api/chat-rooms/{room_uid}/messages",
        json={"sender_type": "human", "sender_id": "user", "content": "第一轮消息"},
    )
    assert first_round.status_code == 200
    first_replies = [m["content"] for m in first_round.json()["agent_replies"]]

    before = len(PROMPT_LOG)
    second_round = client.post(
        f"/api/chat-rooms/{room_uid}/messages",
        json={"sender_type": "human", "sender_id": "user", "content": "请复述上一轮其他agent说了什么"},
    )
    assert second_round.status_code == 200
    new_prompts = PROMPT_LOG[before:]
    assert new_prompts

    for reply in first_replies:
        assert any(reply in prompt for prompt in new_prompts)
