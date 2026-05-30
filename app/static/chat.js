/* 作者：小红书@人间清醒的李某人 */

const AUTH = {
  getToken() {
    return localStorage.getItem("token");
  },
  getCustomerInfo() {
    return {
      customer_code: localStorage.getItem("customer_code") || "",
      full_name: localStorage.getItem("full_name") || "",
    };
  },
  isLoggedIn() {
    return !!this.getToken();
  },
  logout() {
    localStorage.removeItem("token");
    localStorage.removeItem("customer_id");
    localStorage.removeItem("customer_code");
    localStorage.removeItem("full_name");
    window.location.href = "/login";
  },
};

(function guardPage() {
  if (!AUTH.isLoggedIn()) {
    window.location.href = "/login?redirect=" + encodeURIComponent(window.location.pathname);
  }
})();

const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const chatImageInput = document.getElementById("chatImageInput");
const chatImagePreview = document.getElementById("chatImagePreview");
const chatSpeechVoiceSelect = document.getElementById("chatSpeechVoiceSelect");
const sendChatButton = document.getElementById("sendChatButton");
const clearChatButton = document.getElementById("clearChatButton");
const chatStatusBadge = document.getElementById("chatStatusBadge");
const chatTimeline = document.getElementById("chatTimeline");
const userBar = document.getElementById("userBar");
const userBarInfo = document.getElementById("userBarInfo");
const logoutBtn = document.getElementById("logoutBtn");
const memoryToggleBtn = document.getElementById("memoryToggleBtn");
const memoryCloseBtn = document.getElementById("memoryCloseBtn");
const memorySidebar = document.getElementById("memorySidebar");
const memoryOverlay = document.getElementById("memoryOverlay");
const memoryContent = document.getElementById("memoryContent");

const chatState = {
  messages: [],
};

const VOICE_LABELS = {
  longanyang: "龙安洋 · 阳光大男孩",
  longanhuan: "龙安欢 · 欢脱元气女",
  longxiaochun_v3: "龙小淳 · 知性积极女",
  longxiaoxia_v3: "龙小夏 · 沉稳权威女",
  longyumi_v3: "YUMI · 正经青年女",
  longanwen_v3: "龙安温 · 优雅知性女",
  longanli_v3: "龙安莉 · 利落从容女",
  longanyun_v3: "龙安昀 · 居家暖男",
};

function showUserBar() {
  if (!AUTH.isLoggedIn()) return;
  const info = AUTH.getCustomerInfo();
  userBarInfo.innerHTML =
    `<span class="user-bar-info">[ ${info.full_name}（${info.customer_code}）]</span>`;
  userBar.classList.remove("hidden");
}

function isSpeechEnabled() {
  return chatSpeechVoiceSelect.value !== "none";
}

function setChatStatus(text, variant = "") {
  chatStatusBadge.textContent = text;
  chatStatusBadge.className = `status-badge${variant ? ` ${variant}` : ""}`;
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : "";
      const [, base64 = ""] = result.split(",");
      resolve(base64);
    };
    reader.onerror = () => reject(new Error("图片读取失败"));
    reader.readAsDataURL(file);
  });
}

function renderPreview(container, file, emptyText) {
  if (!file) {
    container.classList.add("is-empty");
    container.innerHTML = `<span>${emptyText}</span>`;
    return;
  }

  const previewUrl = URL.createObjectURL(file);
  container.classList.remove("is-empty");
  container.innerHTML = `<img src="${previewUrl}" alt="预览图片" />`;
}

function escapeHtml(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderChat() {
  if (chatState.messages.length === 0) {
    chatTimeline.innerHTML = `
      <div class="empty-chat-state">
        <h3>还没有消息</h3>
        <p>输入问题，Agent 会实时展示思考过程和最终回答。</p>
      </div>
    `;
    return;
  }

  chatTimeline.innerHTML = chatState.messages
    .map((message) => {
      const toolsBlock = message.toolOutputs
        ? `<details class="message-meta"><summary>工具调用详情 (${message.toolOutputs.length} 次)</summary><pre>${escapeHtml(
            JSON.stringify(message.toolOutputs, null, 2)
          )}</pre></details>`
        : "";

      const streamBlock = message.streamLog && message.streamLog.length > 0
        ? `<div class="stream-log-inline">${message.streamLog.map((entry) => {
            let icon = "●";
            switch (entry.type) {
              case "status": icon = "◌"; break;
              case "tool_call": icon = "→"; break;
              case "tool_result": icon = "✓"; break;
              case "handoff": icon = "▲"; break;
            }
            return `<span class="stream-entry-inline stream-${entry.type}"><span class="stream-icon">${icon}</span>${escapeHtml(entry.text)}</span>`;
          }).join("")}</div>`
        : "";

      const imageBlock = message.imageUrl
        ? `<img class="message-image" src="${message.imageUrl}" alt="消息图片" />`
        : "";
      const audioBlock = message.audioUrl
        ? `<p class="audio-meta">当前声音：${escapeHtml(message.voiceLabel || message.voiceCode || "默认音色")}</p><audio controls class="message-audio" src="${message.audioUrl}"></audio>`
        : "";

      const contentText = message.streaming
        ? `<p class="streaming-placeholder"><span class="streaming-dots">Agent 正在处理</span></p>`
        : `<p>${escapeHtml(message.content).replaceAll("\n", "<br />")}</p>`;

      return `
        <article class="message-bubble ${message.role === "user" ? "user-bubble" : "assistant-bubble"}">
          <header>
            <span>${message.role === "user" ? "你" : "助手"}</span>
          </header>
          ${contentText}
          ${streamBlock}
          ${imageBlock}
          ${audioBlock}
          ${toolsBlock}
        </article>
      `;
    })
    .join("");

  chatTimeline.scrollTop = chatTimeline.scrollHeight;
}

function buildContextualQuery(nextMessage) {
  const recentMessages = chatState.messages.slice(-6);
  if (recentMessages.length === 0) {
    return nextMessage;
  }

  const transcript = recentMessages
    .map((message) => `${message.role === "user" ? "用户" : "助手"}：${message.content}`)
    .join("\n");

  return `以下是最近对话上下文，请结合上下文回答最后一个问题。\n\n${transcript}\n用户：${nextMessage}`;
}

function getAuthHeaders() {
  const headers = { "Content-Type": "application/json" };
  const token = AUTH.getToken();
  if (token) {
    headers["Authorization"] = "Bearer " + token;
  }
  return headers;
}

async function buildPayload() {
  const file = chatImageInput.files[0];
  const payload = {
    query: buildContextualQuery(chatInput.value.trim()),
    images: [],
    debug_planner: false,
    enable_speech: isSpeechEnabled(),
    speech_voice: isSpeechEnabled() ? chatSpeechVoiceSelect.value : "longanyang",
    speech_format: "mp3",
  };

  if (file) {
    const imageBase64 = await fileToBase64(file);
    payload.images.push({
      image_base64: imageBase64,
      mime_type: file.type || "image/png",
    });
  }

  return payload;
}

function addUserMessage(content, file) {
  chatState.messages.push({
    role: "user",
    content,
    imageUrl: file ? URL.createObjectURL(file) : "",
  });
  renderChat();
}

function addAssistantMessage(data) {
  chatState.messages.push({
    role: "assistant",
    content: data.answer || "接口未返回 answer。",
    toolOutputs: data.tool_outputs && data.tool_outputs.length > 0 ? data.tool_outputs : null,
    audioUrl: data.speech_download_url || "",
    voiceCode: data.speech_voice || chatSpeechVoiceSelect.value,
    voiceLabel: VOICE_LABELS[data.speech_voice || chatSpeechVoiceSelect.value] || (data.speech_voice || chatSpeechVoiceSelect.value),
  });
  renderChat();
}

async function onSubmit(event) {
  event.preventDefault();

  const text = chatInput.value.trim();
  if (!text) {
    setChatStatus("请输入消息", "error");
    return;
  }

  const imageFile = chatImageInput.files[0];
  addUserMessage(text, imageFile);
  sendChatButton.disabled = true;

  // Add a placeholder assistant message for streaming
  const streamMsgId = chatState.messages.length;
  chatState.messages.push({
    role: "assistant",
    content: "",
    streamLog: [],
    toolOutputs: null,
    audioUrl: "",
    voiceCode: "",
    voiceLabel: "",
    streaming: true,
  });
  renderChat();
  setChatStatus("回复中", "loading");

  try {
    const payload = await buildPayload();
    const token = AUTH.getToken();
    const wsUrl = `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/api/agent/query/ws`;

    const result = await new Promise((resolve, reject) => {
      const ws = new WebSocket(wsUrl);
      let lastResult = null;

      ws.onopen = () => {
        ws.send(JSON.stringify({
          query: payload.query,
          images: payload.images,
          debug_planner: payload.debug_planner,
          token: token || "",
        }));
      };

      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);

        switch (data.type) {
          case "status": {
            const stage = data.stage;
            const labels = {
              classifying: "正在分类意图...",
              planning: "正在规划工具链...",
              finalizing: "正在生成最终回答...",
              executing: "正在执行...",
            };
            const label = labels[stage] || stage;
            setChatStatus(label, "loading");
            chatState.messages[streamMsgId].streamLog.push({ type: "status", text: label });
            renderChat();
            break;
          }
          case "tool_call":
            chatState.messages[streamMsgId].streamLog.push({
              type: "tool_call",
              text: data.tool_name + "(" + JSON.stringify(data.arguments || {}) + ")",
            });
            renderChat();
            break;
          case "tool_result":
            chatState.messages[streamMsgId].streamLog.push({
              type: "tool_result",
              text: data.tool_name,
            });
            renderChat();
            break;
          case "handoff":
            chatState.messages[streamMsgId].streamLog.push({
              type: "handoff",
              text: `${data.ticket_code || ""} ${data.message || ""}`,
            });
            renderChat();
            break;
          case "answer_token":
            chatState.messages[streamMsgId].content += data.token;
            chatState.messages[streamMsgId].streaming = false;
            renderChat();
            break;
          case "complete":
            lastResult = data;
            break;
          case "error":
            reject(new Error(data.detail));
            ws.close();
            return;
        }
      };

      ws.onerror = () => reject(new Error("WebSocket 连接失败"));
      ws.onclose = () => {
        if (lastResult) resolve(lastResult);
        else reject(new Error("连接异常关闭"));
      };
    });

    // Update the streaming message with final data
    const msg = chatState.messages[streamMsgId];
    msg.content = result.answer || "接口未返回 answer。";
    msg.streaming = false;
    msg.toolOutputs = result.tool_outputs && result.tool_outputs.length > 0 ? result.tool_outputs : null;
    msg.audioUrl = result.speech_download_url || "";
    msg.voiceCode = result.speech_voice || chatSpeechVoiceSelect.value;
    msg.voiceLabel = VOICE_LABELS[result.speech_voice || chatSpeechVoiceSelect.value] || "";
    renderChat();

    chatInput.value = "";
    chatImageInput.value = "";
    renderPreview(chatImagePreview, null, "本轮未选择图片");
    setChatStatus("已完成", "success");
  } catch (error) {
    const message = error instanceof Error ? error.message : "请求失败";
    const msg = chatState.messages[streamMsgId];
    if (msg) {
      msg.content = `请求失败：${message}`;
      msg.streaming = false;
    }
    renderChat();
    setChatStatus("请求失败", "error");
  } finally {
    sendChatButton.disabled = false;
  }
}

function clearChat() {
  chatState.messages = [];
  chatInput.value = "";
  chatImageInput.value = "";
  renderPreview(chatImagePreview, null, "本轮未选择图片");
  renderChat();
  setChatStatus("空闲");
}

chatForm.addEventListener("submit", onSubmit);
chatImageInput.addEventListener("change", (event) => {
  renderPreview(chatImagePreview, event.target.files[0], "本轮未选择图片");
});
clearChatButton.addEventListener("click", clearChat);
logoutBtn.addEventListener("click", () => AUTH.logout());

document.querySelectorAll(".prompt-chip").forEach((button) => {
  button.addEventListener("click", () => {
    chatInput.value = button.dataset.prompt || "";
    chatInput.focus();
  });
});

// ── Memory sidebar ────────────────────────────────────────
const API_BASE = "/api";

async function fetchJSON(url) {
  const res = await fetch(url, { headers: getAuthHeaders() });
  if (!res.ok) {
    if (res.status === 401) { AUTH.logout(); return null; }
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json();
}

function renderMemoryContent(data) {
  const parts = [];

  // 用户画像
  if (data.profile) {
    const p = data.profile;
    parts.push(`<details class="memory-section" open>
      <summary>📋 用户画像</summary>
      <div class="memory-section-content">
        ${p.profile_summary ? `<div class="memory-field"><span class="memory-field-label">摘要</span><span class="memory-field-value">${escapeHtml(p.profile_summary)}</span></div>` : ""}
        ${p.stable_preferences ? `<div class="memory-field"><span class="memory-field-label">偏好</span><span class="memory-field-value">${escapeHtml(p.stable_preferences)}</span></div>` : ""}
        ${p.preferred_topics ? `<div class="memory-field"><span class="memory-field-label">关注</span><span class="memory-field-value">${escapeHtml(p.preferred_topics)}</span></div>` : ""}
      </div>
    </details>`);
  } else {
    parts.push(`<details class="memory-section">
      <summary>📋 用户画像</summary>
      <div class="memory-section-content"><div class="memory-empty">暂无画像数据</div></div>
    </details>`);
  }

  // 偏好设置
  if (data.preferences) {
    const p = data.preferences;
    const items = [];
    if (p.preferred_name) items.push(`<div class="memory-field"><span class="memory-field-label">称呼</span><span class="memory-field-value">${escapeHtml(p.preferred_name)}</span></div>`);
    if (p.response_style) items.push(`<div class="memory-field"><span class="memory-field-label">风格</span><span class="memory-field-value">${escapeHtml(p.response_style)}</span></div>`);
    if (p.response_length) items.push(`<div class="memory-field"><span class="memory-field-label">长度</span><span class="memory-field-value">${escapeHtml(p.response_length)}</span></div>`);
    if (p.preferred_language) items.push(`<div class="memory-field"><span class="memory-field-label">语言</span><span class="memory-field-value">${escapeHtml(p.preferred_language)}</span></div>`);
    if (p.focus_topics) items.push(`<div class="memory-field"><span class="memory-field-label">关注</span><span class="memory-field-value">${escapeHtml(p.focus_topics)}</span></div>`);
    if (p.additional_preferences) items.push(`<div class="memory-field"><span class="memory-field-label">备注</span><span class="memory-field-value">${escapeHtml(p.additional_preferences)}</span></div>`);
    parts.push(`<details class="memory-section" open>
      <summary>⚙️ 偏好设置</summary>
      <div class="memory-section-content">${items.join("") || `<div class="memory-empty">暂无偏好配置</div>`}</div>
    </details>`);
  }

  // 关键事件
  if (data.events && data.events.length > 0) {
    const eventsHtml = data.events.map(e => `
      <div class="memory-event">
        <div class="memory-event-date">${escapeHtml(e.event_time || "")}</div>
        <div class="memory-event-title">${escapeHtml(e.title)}</div>
        <div class="memory-event-summary">${escapeHtml(e.summary || "")}</div>
      </div>
    `).join("");
    parts.push(`<details class="memory-section" open>
      <summary>📌 关键事件 (${data.events.length})</summary>
      <div class="memory-section-content">${eventsHtml}</div>
    </details>`);
  } else {
    parts.push(`<details class="memory-section">
      <summary>📌 关键事件</summary>
      <div class="memory-section-content"><div class="memory-empty">暂无关键事件</div></div>
    </details>`);
  }

  // 对话历史
  if (data.conversations && data.conversations.length > 0) {
    const convHtml = data.conversations.map(c => `
      <div class="memory-conv">
        <span class="memory-conv-role">${c.role === "user" ? "你" : "助手"}</span>
        <span class="memory-conv-text">${escapeHtml(c.content).substring(0, 120)}${c.content.length > 120 ? "…" : ""}</span>
      </div>
    `).join("");
    parts.push(`<details class="memory-section">
      <summary>💬 对话历史 (${data.conversations.length})</summary>
      <div class="memory-section-content">${convHtml}</div>
    </details>`);
  } else {
    parts.push(`<details class="memory-section">
      <summary>💬 对话历史</summary>
      <div class="memory-section-content"><div class="memory-empty">暂无对话记录</div></div>
    </details>`);
  }

  memoryContent.innerHTML = parts.join("");
}

async function loadMemoryData() {
  const customerId = localStorage.getItem("customer_id");
  const customerCode = localStorage.getItem("customer_code");
  if (!customerId && !customerCode) {
    memoryContent.innerHTML = '<div class="memory-error">未登录，无法加载记忆</div>';
    return;
  }

  memoryContent.innerHTML = '<div class="memory-loading">加载中...</div>';

  try {
    const results = await Promise.allSettled([
      customerId ? fetchJSON(`${API_BASE}/memory/profile?customer_id=${customerId}`) : Promise.resolve(null),
      customerCode ? fetchJSON(`${API_BASE}/memory/preferences?customer_code=${customerCode}`) : Promise.resolve(null),
      customerId ? fetchJSON(`${API_BASE}/memory/events?customer_id=${customerId}`) : Promise.resolve(null),
      customerId ? fetchJSON(`${API_BASE}/memory/conversations?customer_id=${customerId}&limit=20`) : Promise.resolve(null),
    ]);

    renderMemoryContent({
      profile: results[0].status === "fulfilled" ? results[0].value : null,
      preferences: results[1].status === "fulfilled" ? results[1].value : null,
      events: results[2].status === "fulfilled" ? results[2].value : null,
      conversations: results[3].status === "fulfilled" ? results[3].value : null,
    });
  } catch (err) {
    memoryContent.innerHTML = `<div class="memory-error">加载失败：${escapeHtml(err.message)}</div>`;
  }
}

function openMemorySidebar() {
  memorySidebar.classList.remove("hidden");
  memoryOverlay.classList.remove("hidden");
  loadMemoryData();
}

function closeMemorySidebar() {
  memorySidebar.classList.add("hidden");
  memoryOverlay.classList.add("hidden");
}

memoryToggleBtn.addEventListener("click", openMemorySidebar);
memoryCloseBtn.addEventListener("click", closeMemorySidebar);
memoryOverlay.addEventListener("click", closeMemorySidebar);

async function loadConversationHistory() {
  if (!AUTH.isLoggedIn()) return;

  try {
    const res = await fetch(`${API_BASE}/conversations/history?limit=30`, {
      headers: getAuthHeaders(),
    });
    if (res.status === 401) { AUTH.logout(); return; }
    if (!res.ok) return;

    const data = await res.json();
    if (!data.messages || data.messages.length === 0) return;

    chatState.messages = data.messages.map((m) => ({
      role: m.role,
      content: m.content || "",
      imageUrl: m.image_url || "",
      toolOutputs: null,
      audioUrl: "",
      voiceCode: "",
      voiceLabel: "",
      streamLog: [],
      streaming: false,
    }));
    renderChat();
  } catch (err) {
    console.error("加载对话历史失败:", err);
  }
}

showUserBar();
loadConversationHistory();
