const state = {
  agents: [],
  workspaces: [],
  chatRooms: [],
};

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${text}`);
  }
  return res.json();
}

function setResult(title, data) {
  const view = document.getElementById("resultView");
  view.textContent = `${title}\n${JSON.stringify(data, null, 2)}`;
}

function fillSelect(id, items, valueKey, labelFn) {
  const select = document.getElementById(id);
  if (!select) return;

  const oldValue = select.value;
  select.innerHTML = "";

  if (!items.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "暂无数据";
    select.appendChild(opt);
    return;
  }

  items.forEach((item) => {
    const option = document.createElement("option");
    option.value = item[valueKey];
    option.textContent = labelFn(item);
    select.appendChild(option);
  });

  if (oldValue && items.some((i) => i[valueKey] === oldValue)) {
    select.value = oldValue;
  }
}

function parseCapabilities(value) {
  return value
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
}

function getAgentName(agentUid) {
  const matched = state.agents.find((a) => a.agent_uid === agentUid);
  return matched ? matched.name : agentUid;
}

function renderChatMessages(messages) {
  const container = document.getElementById("chatMessagesView");
  container.innerHTML = "";

  if (!messages.length) {
    const empty = document.createElement("div");
    empty.className = "chat-empty";
    empty.textContent = "暂无消息";
    container.appendChild(empty);
    return;
  }

  for (const msg of messages) {
    const bubble = document.createElement("div");
    bubble.className = `chat-bubble ${msg.sender_type === "human" ? "human" : "agent"}`;

    const name = document.createElement("div");
    name.className = "name";
    name.textContent = msg.sender_type === "agent" ? getAgentName(msg.sender_id) : msg.sender_id;

    const text = document.createElement("div");
    text.className = "text";
    text.textContent = msg.content;

    bubble.appendChild(name);
    bubble.appendChild(text);
    container.appendChild(bubble);
  }

  container.scrollTop = container.scrollHeight;
}

function toggleChatSenderFields() {
  const senderType = document.getElementById("chatSenderType").value;
  const humanWrap = document.getElementById("chatHumanSenderWrap");
  const agentWrap = document.getElementById("chatAgentSenderWrap");

  if (senderType === "agent") {
    humanWrap.classList.add("hidden");
    agentWrap.classList.remove("hidden");
    return;
  }
  humanWrap.classList.remove("hidden");
  agentWrap.classList.add("hidden");
}

async function refreshAgents() {
  state.agents = await api("/api/agents");
  document.getElementById("agentsView").textContent = JSON.stringify(state.agents, null, 2);

  fillSelect("agentSelectForMember", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);
  fillSelect("fromAgentSelect", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);
  fillSelect("toAgentSelect", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);
  fillSelect("agentDeleteSelect", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);
  fillSelect("chatSenderAgentSelect", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);
}

async function refreshWorkspaces() {
  state.workspaces = await api("/api/workspaces");
  document.getElementById("workspacesView").textContent = JSON.stringify(state.workspaces, null, 2);

  fillSelect("workspaceSelectForMember", state.workspaces, "workspace_uid", (w) => `${w.name} (${w.workspace_uid})`);
  fillSelect("workspaceSelectForCall", state.workspaces, "workspace_uid", (w) => `${w.name} (${w.workspace_uid})`);
  fillSelect("workspaceDeleteSelect", state.workspaces, "workspace_uid", (w) => `${w.name} (${w.workspace_uid})`);
  fillSelect("workspaceSelectForRoom", state.workspaces, "workspace_uid", (w) => `${w.name} (${w.workspace_uid})`);
}

async function refreshChatRooms() {
  const allRooms = [];
  for (const workspace of state.workspaces) {
    const rooms = await api(`/api/workspaces/${workspace.workspace_uid}/chat-rooms`);
    rooms.forEach((room) => allRooms.push(room));
  }

  state.chatRooms = allRooms;
  document.getElementById("chatRoomsView").textContent = JSON.stringify(state.chatRooms, null, 2);
  fillSelect("chatRoomSelect", state.chatRooms, "room_uid", (r) => `${r.name} (${r.room_uid})`);

  const roomSelect = document.getElementById("chatRoomSelect");
  const roomUid = roomSelect?.value;
  if (roomUid) {
    await loadChatMessages(roomUid);
  } else {
    renderChatMessages([]);
  }
}

async function loadChatMessages(roomUid) {
  if (!roomUid) {
    renderChatMessages([]);
    return;
  }
  try {
    const messages = await api(`/api/chat-rooms/${roomUid}/messages?limit=200`);
    renderChatMessages(messages);
  } catch (err) {
    setResult("读取群聊消息失败", { error: String(err) });
  }
}

async function refreshAll() {
  await refreshAgents();
  await refreshWorkspaces();
  await refreshChatRooms();
  toggleChatSenderFields();
}

document.getElementById("agentForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  try {
    const payload = {
      name: form.get("name"),
      owner: form.get("owner"),
      capabilities: parseCapabilities(form.get("capabilities") || ""),
      execution_mode: "gemini",
      is_public: form.get("is_public") === "on",
    };
    const data = await api("/api/agents", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setResult("Agent 创建成功", data);
    e.target.reset();
    await refreshAll();
  } catch (err) {
    setResult("Agent 创建失败", { error: String(err) });
  }
});

document.getElementById("workspaceForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  try {
    const payload = {
      name: form.get("name"),
      owner: form.get("owner"),
      description: form.get("description") || null,
    };
    const data = await api("/api/workspaces", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setResult("空间创建成功", data);
    e.target.reset();
    await refreshAll();
  } catch (err) {
    setResult("空间创建失败", { error: String(err) });
  }
});

document.getElementById("deleteAgentForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  const agentUid = form.get("agent_uid");
  if (!agentUid) {
    setResult("删除 Agent 失败", { error: "没有可删除的 Agent" });
    return;
  }
  if (!confirm(`确认删除 Agent: ${agentUid} ?`)) {
    return;
  }
  try {
    const data = await api(`/api/agents/${agentUid}`, { method: "DELETE" });
    setResult("删除 Agent 成功", data);
    await refreshAll();
  } catch (err) {
    setResult("删除 Agent 失败", { error: String(err) });
  }
});

document.getElementById("deleteWorkspaceForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  const workspaceUid = form.get("workspace_uid");
  if (!workspaceUid) {
    setResult("删除空间失败", { error: "没有可删除的空间" });
    return;
  }
  if (!confirm(`确认删除空间: ${workspaceUid} ?`)) {
    return;
  }
  try {
    const data = await api(`/api/workspaces/${workspaceUid}`, { method: "DELETE" });
    setResult("删除空间成功", data);
    await refreshAll();
  } catch (err) {
    setResult("删除空间失败", { error: String(err) });
  }
});

document.getElementById("memberForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  try {
    const workspaceUid = form.get("workspace_uid");
    const payload = {
      agent_uid: form.get("agent_uid"),
      role: form.get("role"),
      can_call: form.get("can_call") === "on",
      can_share_data: form.get("can_share_data") === "on",
    };
    const data = await api(`/api/workspaces/${workspaceUid}/members`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setResult("成员更新成功", data);
    await refreshAll();
  } catch (err) {
    setResult("成员更新失败", { error: String(err) });
  }
});

document.getElementById("callForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  try {
    const payload = {
      workspace_uid: form.get("workspace_uid"),
      from_agent_uid: form.get("from_agent_uid"),
      to_agent_uid: form.get("to_agent_uid"),
      task: form.get("task"),
    };
    const data = await api("/api/a2a/call", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setResult("A2A 调用成功", data);
  } catch (err) {
    setResult("A2A 调用失败", { error: String(err) });
  }
});

document.getElementById("chatSenderType").addEventListener("change", () => {
  toggleChatSenderFields();
});

document.getElementById("chatRoomSelect").addEventListener("change", async (e) => {
  await loadChatMessages(e.target.value);
});

document.getElementById("chatRoomForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  try {
    const workspaceUid = form.get("workspace_uid");
    const payload = {
      name: form.get("name"),
      created_by: form.get("created_by"),
    };
    const data = await api(`/api/workspaces/${workspaceUid}/chat-rooms`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setResult("群聊房间创建成功", data);
    e.target.reset();
    await refreshAll();
  } catch (err) {
    setResult("群聊房间创建失败", { error: String(err) });
  }
});

document.getElementById("chatMessageForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  const roomUid = form.get("room_uid");
  if (!roomUid) {
    setResult("发送失败", { error: "请先创建并选择群聊房间" });
    return;
  }

  const senderType = form.get("sender_type");
  const senderId = senderType === "agent" ? form.get("sender_agent") : form.get("sender_human");

  try {
    const payload = {
      sender_type: senderType,
      sender_id: String(senderId || "").trim() || "user",
      content: form.get("content"),
    };
    const data = await api(`/api/chat-rooms/${roomUid}/messages`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setResult("群聊消息发送成功", data);
    await loadChatMessages(roomUid);
  } catch (err) {
    setResult("群聊消息发送失败", { error: String(err) });
  }
});

refreshAll().catch((err) => {
  setResult("初始化失败", { error: String(err) });
});
