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

function el(id) {
  return document.getElementById(id);
}

function setResult(title, data) {
  const view = el("resultView");
  if (!view) return;
  view.textContent = `${title}\n${JSON.stringify(data, null, 2)}`;
}

function fillSelect(id, items, valueKey, labelFn) {
  const select = el(id);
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
  return String(value || "")
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
}

function getAgentName(agentUid) {
  const matched = state.agents.find((a) => a.agent_uid === agentUid);
  return matched ? matched.name : agentUid;
}

function renderRoomsSummary() {
  const list = el("activeRoomsList");
  if (!list) return;
  list.innerHTML = "";

  if (!state.chatRooms.length) {
    const li = document.createElement("li");
    li.className = "list-empty";
    li.textContent = "No active rooms";
    list.appendChild(li);
    return;
  }

  state.chatRooms.slice(0, 6).forEach((room) => {
    const li = document.createElement("li");
    li.textContent = room.name;
    list.appendChild(li);
  });
}

function renderAgentsSummary() {
  const list = el("selectedAgentsList");
  if (!list) return;
  list.innerHTML = "";

  if (!state.agents.length) {
    const li = document.createElement("li");
    li.className = "list-empty";
    li.textContent = "No agents";
    list.appendChild(li);
    return;
  }

  state.agents.slice(0, 8).forEach((agent) => {
    const li = document.createElement("li");
    li.textContent = agent.name;
    list.appendChild(li);
  });
}

function renderChatMessages(messages) {
  const container = el("chatMessagesView");
  if (!container) return;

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
  const senderType = el("chatSenderType")?.value;
  const humanWrap = el("chatHumanSenderWrap");
  const agentWrap = el("chatAgentSenderWrap");
  if (!humanWrap || !agentWrap) return;

  if (senderType === "agent") {
    humanWrap.classList.add("hidden");
    agentWrap.classList.remove("hidden");
  } else {
    humanWrap.classList.remove("hidden");
    agentWrap.classList.add("hidden");
  }
}

function toggleOpsPanel(forceOpen) {
  const panel = el("opsPanel");
  if (!panel) return;

  if (typeof forceOpen === "boolean") {
    panel.classList.toggle("is-collapsed", !forceOpen);
    return;
  }
  panel.classList.toggle("is-collapsed");
}

async function refreshAgents() {
  state.agents = await api("/api/agents");

  fillSelect("agentSelectForMember", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);
  fillSelect("fromAgentSelect", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);
  fillSelect("toAgentSelect", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);
  fillSelect("agentDeleteSelect", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);
  fillSelect("chatSenderAgentSelect", state.agents, "agent_uid", (a) => `${a.name} (${a.agent_uid})`);

  const debug = el("agentsView");
  if (debug) debug.textContent = JSON.stringify(state.agents, null, 2);
  renderAgentsSummary();
}

async function refreshWorkspaces() {
  state.workspaces = await api("/api/workspaces");

  fillSelect("workspaceSelectForMember", state.workspaces, "workspace_uid", (w) => `${w.name} (${w.workspace_uid})`);
  fillSelect("workspaceSelectForCall", state.workspaces, "workspace_uid", (w) => `${w.name} (${w.workspace_uid})`);
  fillSelect("workspaceDeleteSelect", state.workspaces, "workspace_uid", (w) => `${w.name} (${w.workspace_uid})`);
  fillSelect("workspaceSelectForRoom", state.workspaces, "workspace_uid", (w) => `${w.name} (${w.workspace_uid})`);

  const debug = el("workspacesView");
  if (debug) debug.textContent = JSON.stringify(state.workspaces, null, 2);
}

async function refreshChatRooms() {
  const allRooms = [];
  for (const workspace of state.workspaces) {
    const rooms = await api(`/api/workspaces/${workspace.workspace_uid}/chat-rooms`);
    rooms.forEach((r) => allRooms.push(r));
  }

  state.chatRooms = allRooms;
  fillSelect("chatRoomSelect", state.chatRooms, "room_uid", (r) => `${r.name} (${r.room_uid})`);

  const debug = el("chatRoomsView");
  if (debug) debug.textContent = JSON.stringify(state.chatRooms, null, 2);

  renderRoomsSummary();

  const roomUid = el("chatRoomSelect")?.value;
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

function on(id, event, handler) {
  const node = el(id);
  if (!node) return;
  node.addEventListener(event, handler);
}

on("openOpsBtn", "click", () => toggleOpsPanel(true));
on("openOpsBtn2", "click", () => toggleOpsPanel(true));
on("closeOpsBtn", "click", () => toggleOpsPanel(false));

on("agentForm", "submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  try {
    const payload = {
      name: form.get("name"),
      owner: form.get("owner"),
      capabilities: parseCapabilities(form.get("capabilities")),
      execution_mode: "gemini",
      is_public: form.get("is_public") === "on",
    };
    const data = await api("/api/agents", { method: "POST", body: JSON.stringify(payload) });
    setResult("Agent 创建成功", data);
    e.target.reset();
    await refreshAll();
  } catch (err) {
    setResult("Agent 创建失败", { error: String(err) });
  }
});

on("deleteAgentForm", "submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  const agentUid = form.get("agent_uid");
  if (!agentUid) {
    setResult("删除 Agent 失败", { error: "没有可删除的 Agent" });
    return;
  }
  if (!confirm(`确认删除 Agent: ${agentUid} ?`)) return;

  try {
    const data = await api(`/api/agents/${agentUid}`, { method: "DELETE" });
    setResult("删除 Agent 成功", data);
    await refreshAll();
  } catch (err) {
    setResult("删除 Agent 失败", { error: String(err) });
  }
});

on("workspaceForm", "submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  try {
    const payload = {
      name: form.get("name"),
      owner: form.get("owner"),
      description: form.get("description") || null,
    };
    const data = await api("/api/workspaces", { method: "POST", body: JSON.stringify(payload) });
    setResult("空间创建成功", data);
    e.target.reset();
    await refreshAll();
  } catch (err) {
    setResult("空间创建失败", { error: String(err) });
  }
});

on("deleteWorkspaceForm", "submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  const workspaceUid = form.get("workspace_uid");
  if (!workspaceUid) {
    setResult("删除空间失败", { error: "没有可删除的空间" });
    return;
  }
  if (!confirm(`确认删除空间: ${workspaceUid} ?`)) return;

  try {
    const data = await api(`/api/workspaces/${workspaceUid}`, { method: "DELETE" });
    setResult("删除空间成功", data);
    await refreshAll();
  } catch (err) {
    setResult("删除空间失败", { error: String(err) });
  }
});

on("memberForm", "submit", async (e) => {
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

on("callForm", "submit", async (e) => {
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

on("chatRoomForm", "submit", async (e) => {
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

on("chatSenderType", "change", () => toggleChatSenderFields());

on("chatRoomSelect", "change", async (e) => {
  await loadChatMessages(e.target.value);
});

on("chatMessageForm", "submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  const roomUid = el("chatRoomSelect")?.value;
  if (!roomUid) {
    setResult("发送失败", { error: "请先创建并选择群聊房间" });
    return;
  }

  const senderType = el("chatSenderType")?.value || "human";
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
    e.target.reset();
    await loadChatMessages(roomUid);
  } catch (err) {
    setResult("群聊消息发送失败", { error: String(err) });
  }
});

refreshAll().catch((err) => {
  setResult("初始化失败", { error: String(err) });
});
