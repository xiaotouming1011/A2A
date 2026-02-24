from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    owner: str = Field(min_length=1, max_length=80)
    capabilities: list[str] = Field(default_factory=list)
    endpoint: str | None = None
    execution_mode: Literal["gemini"] = "gemini"
    is_public: bool = False


class AgentOut(BaseModel):
    agent_uid: str
    name: str
    owner: str
    capabilities: list[str]
    endpoint: str | None
    execution_mode: str
    is_public: bool
    created_at: str


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    owner: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class WorkspaceOut(BaseModel):
    workspace_uid: str
    name: str
    owner: str
    description: str | None
    created_at: str


class MemberAdd(BaseModel):
    agent_uid: str
    role: Literal["coordinator", "worker", "observer"] = "worker"
    can_call: bool = True
    can_share_data: bool = True


class WorkspaceMemberOut(BaseModel):
    agent_uid: str
    agent_name: str
    role: str
    can_call: bool
    can_share_data: bool


class WorkspaceDetailOut(WorkspaceOut):
    members: list[WorkspaceMemberOut]


class A2ACallRequest(BaseModel):
    workspace_uid: str
    from_agent_uid: str
    to_agent_uid: str
    task: str = Field(min_length=1, max_length=4000)


class A2ACallResponse(BaseModel):
    call_uid: str
    status: str
    from_agent_uid: str
    to_agent_uid: str
    response: str
    created_at: str


class ChatRoomCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    created_by: str = Field(min_length=1, max_length=80)


class ChatRoomOut(BaseModel):
    room_uid: str
    workspace_uid: str
    name: str
    created_by: str
    created_at: str


class ChatMessageCreate(BaseModel):
    sender_type: Literal["human", "agent"]
    sender_id: str = Field(min_length=1, max_length=80)
    content: str = Field(min_length=1, max_length=4000)


class ChatMessageOut(BaseModel):
    message_uid: str
    room_uid: str
    sender_type: str
    sender_id: str
    content: str
    mentions: list[str]
    created_at: str


class ChatPostResult(BaseModel):
    room_uid: str
    created: ChatMessageOut
    agent_replies: list[ChatMessageOut]


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    chain_agent_uids: list[str] = Field(min_length=1)
    created_by: str = Field(min_length=1, max_length=80)


class WorkflowOut(BaseModel):
    workflow_uid: str
    workspace_uid: str
    name: str
    chain_agent_uids: list[str]
    created_by: str
    created_at: str


class WorkflowRunRequest(BaseModel):
    input_text: str = Field(min_length=1, max_length=4000)


class WorkflowStepOut(BaseModel):
    step_index: int
    agent_uid: str
    input_text: str
    output_text: str
    status: str
    created_at: str


class WorkflowRunOut(BaseModel):
    run_uid: str
    workflow_uid: str
    status: str
    input_text: str
    final_output: str | None
    created_at: str
    steps: list[WorkflowStepOut]
