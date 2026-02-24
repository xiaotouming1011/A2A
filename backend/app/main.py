from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .db import init_db
from .schemas import (
    A2ACallRequest,
    A2ACallResponse,
    AgentCreate,
    AgentOut,
    ChatMessageCreate,
    ChatMessageOut,
    ChatPostResult,
    ChatRoomCreate,
    ChatRoomOut,
    MemberAdd,
    WorkflowCreate,
    WorkflowOut,
    WorkflowRunOut,
    WorkflowRunRequest,
    WorkspaceCreate,
    WorkspaceDetailOut,
    WorkspaceOut,
)
from .store import (
    add_workspace_member,
    call_agent_a2a,
    create_chat_room,
    create_agent,
    create_workflow,
    create_workspace,
    delete_agent,
    delete_workspace,
    get_run,
    get_workspace_detail,
    list_agents,
    list_chat_messages,
    list_chat_rooms,
    list_runs,
    list_workflows,
    list_workspaces,
    post_chat_message,
    run_workflow,
)

# Load local env file so GOOGLE_API_KEY works without manual export.
backend_dir = Path(__file__).resolve().parents[1]
load_dotenv(backend_dir / ".env")
load_dotenv(backend_dir.parents[0] / ".env")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="AgentCircle MVP",
    description="A2A-based private agent collaboration network MVP",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/agents", response_model=AgentOut)
def api_create_agent(payload: AgentCreate) -> AgentOut:
    return AgentOut(**create_agent(payload))


@app.get("/api/agents", response_model=list[AgentOut])
def api_list_agents(public_only: bool = False) -> list[AgentOut]:
    return [AgentOut(**a) for a in list_agents(public_only=public_only)]


@app.delete("/api/agents/{agent_uid}")
def api_delete_agent(agent_uid: str) -> dict[str, bool | str]:
    return delete_agent(agent_uid)


@app.post("/api/workspaces", response_model=WorkspaceOut)
def api_create_workspace(payload: WorkspaceCreate) -> WorkspaceOut:
    return WorkspaceOut(**create_workspace(payload))


@app.get("/api/workspaces", response_model=list[WorkspaceOut])
def api_list_workspaces() -> list[WorkspaceOut]:
    return [WorkspaceOut(**w) for w in list_workspaces()]


@app.delete("/api/workspaces/{workspace_uid}")
def api_delete_workspace(workspace_uid: str) -> dict[str, bool | str]:
    return delete_workspace(workspace_uid)


@app.get("/api/workspaces/{workspace_uid}", response_model=WorkspaceDetailOut)
def api_get_workspace_detail(workspace_uid: str) -> WorkspaceDetailOut:
    return WorkspaceDetailOut(**get_workspace_detail(workspace_uid))


@app.post("/api/workspaces/{workspace_uid}/members", response_model=WorkspaceDetailOut)
def api_add_workspace_member(workspace_uid: str, payload: MemberAdd) -> WorkspaceDetailOut:
    return WorkspaceDetailOut(**add_workspace_member(workspace_uid, payload))


@app.post("/api/a2a/call", response_model=A2ACallResponse)
def api_call_agent(payload: A2ACallRequest) -> A2ACallResponse:
    return A2ACallResponse(**call_agent_a2a(payload))


@app.post("/api/workspaces/{workspace_uid}/chat-rooms", response_model=ChatRoomOut)
def api_create_chat_room(workspace_uid: str, payload: ChatRoomCreate) -> ChatRoomOut:
    return ChatRoomOut(**create_chat_room(workspace_uid, payload))


@app.get("/api/workspaces/{workspace_uid}/chat-rooms", response_model=list[ChatRoomOut])
def api_list_chat_rooms(workspace_uid: str) -> list[ChatRoomOut]:
    return [ChatRoomOut(**r) for r in list_chat_rooms(workspace_uid)]


@app.get("/api/chat-rooms/{room_uid}/messages", response_model=list[ChatMessageOut])
def api_list_chat_messages(room_uid: str, limit: int = 200) -> list[ChatMessageOut]:
    return [ChatMessageOut(**m) for m in list_chat_messages(room_uid, limit=limit)]


@app.post("/api/chat-rooms/{room_uid}/messages", response_model=ChatPostResult)
def api_post_chat_message(room_uid: str, payload: ChatMessageCreate) -> ChatPostResult:
    result = post_chat_message(room_uid, payload)
    return ChatPostResult(
        room_uid=result["room_uid"],
        created=ChatMessageOut(**result["created"]),
        agent_replies=[ChatMessageOut(**m) for m in result["agent_replies"]],
    )


@app.post("/api/workspaces/{workspace_uid}/workflows", response_model=WorkflowOut)
def api_create_workflow(workspace_uid: str, payload: WorkflowCreate) -> WorkflowOut:
    return WorkflowOut(**create_workflow(workspace_uid, payload))


@app.get("/api/workspaces/{workspace_uid}/workflows", response_model=list[WorkflowOut])
def api_list_workflows(workspace_uid: str) -> list[WorkflowOut]:
    return [WorkflowOut(**w) for w in list_workflows(workspace_uid)]


@app.post("/api/workflows/{workflow_uid}/run", response_model=WorkflowRunOut)
def api_run_workflow(workflow_uid: str, payload: WorkflowRunRequest) -> WorkflowRunOut:
    return WorkflowRunOut(**run_workflow(workflow_uid, payload))


@app.get("/api/workflows/{workflow_uid}/runs", response_model=list[WorkflowRunOut])
def api_list_runs(workflow_uid: str) -> list[WorkflowRunOut]:
    return [WorkflowRunOut(**r) for r in list_runs(workflow_uid)]


@app.get("/api/runs/{run_uid}", response_model=WorkflowRunOut)
def api_get_run(run_uid: str) -> WorkflowRunOut:
    return WorkflowRunOut(**get_run(run_uid))


web_dir = backend_dir / "web"
if web_dir.exists():
    app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
