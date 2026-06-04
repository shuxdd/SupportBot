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

// ── DOM refs ───────────────────────────────────────────

const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const chatImageInput = document.getElementById("chatImageInput");
const chatImagePreview = document.getElementById("chatImagePreview");
const chatSpeechVoiceSelect = document.getElementById("chatSpeechVoiceSelect");
const sendChatButton = document.getElementById("sendChatButton");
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

// ── State ──────────────────────────────────────────────

const chatState = {
  messages: [],
  imageFile: null,
};

const convState = {
  currentConvId: null,
  conversations: [],
};

const sidebar = document.getElementById("sidebar");
const convList = document.getElementById("convList");
const newConvBtn = document.getElementById("newConvBtn");

const VOICE_LABELS = {
  longanyang: "龙安洋",
  longanhuan: "龙安欢",
  longxiaochun_v3: "龙小淳",
  longxiaoxia_v3: "龙小夏",
  longyumi_v3: "YUMI",
  longanwen_v3: "龙安温",
  longanli_v3: "龙安莉",
  longanyun_v3: "龙安昀",
};

// ── Helpers ────────────────────────────────────────────

function showUserBar() {
  if (!AUTH.isLoggedIn()) return;
  const info = AUTH.getCustomerInfo();
  userBarInfo.textContent = `${info.full_name}（${info.customer_code}）`;
  userBar.classList.remove("hidden");
}

function isSpeechEnabled() {
  return chatSpeechVoiceSelect.value !== "none";
}

function setChatStatus(text, variant = "") {
  chatStatusBadge.textContent = text;
  chatStatusBadge.className = `status-badge${variant ? ` ${variant}` : ""}`;
}

function escapeHtml(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

// Configure marked for safe rendering
if (typeof marked !== "undefined") {
  marked.setOptions({
    breaks: true,
    gfm: true,
  });
}

function renderMarkdown(text) {
  if (typeof marked !== "undefined" && marked.parse) {
    try {
      return marked.parse(text);
    } catch (e) {
      return escapeHtml(text).replaceAll("\n", "<br />");
    }
  }
  return escapeHtml(text).replaceAll("\n", "<br />");
}

// ── Data card rendering ───────────────────────────────

const ORDER_STATUS_LABELS = {
  pending: "待付款", paid: "已付款", shipped: "已发货",
  delivered: "已送达", refunding: "退款中", cancelled: "已取消",
};

const TICKET_STATUS_LABELS = {
  open: "待处理", in_progress: "处理中", resolved: "已解决", closed: "已关闭",
};

const PRIORITY_LABELS = { low: "低", medium: "中", high: "高", urgent: "紧急" };

function renderOrderCard(order) {
  const status = ORDER_STATUS_LABELS[order.order_status] || order.order_status;
  const amount = order.total_amount != null ? `¥${order.total_amount}` : "—";
  const date = order.order_date ? formatTime(order.order_date) : "";
  return `
    <div class="data-card order-card">
      <div class="card-header">
        <span class="card-title">${escapeHtml(order.product_name)}</span>
        <span class="card-badge order-status-${escapeHtml(order.order_status)}">${status}</span>
      </div>
      <div class="card-body">
        <div class="card-row"><span class="card-label">订单号</span><span class="card-value">${escapeHtml(order.order_code)}</span></div>
        <div class="card-row"><span class="card-label">数量</span><span class="card-value">${order.quantity}</span></div>
        <div class="card-row"><span class="card-label">金额</span><span class="card-value card-amount">${amount}</span></div>
        ${date ? `<div class="card-row"><span class="card-label">下单时间</span><span class="card-value">${date}</span></div>` : ""}
        ${order.shipping_company ? `<div class="card-row"><span class="card-label">物流</span><span class="card-value">${escapeHtml(order.shipping_company)} ${escapeHtml(order.tracking_number || "")}</span></div>` : ""}
        ${order.shipping_address ? `<div class="card-row"><span class="card-label">地址</span><span class="card-value">${escapeHtml(order.shipping_address)}</span></div>` : ""}
      </div>
    </div>`;
}

function renderTicketCard(ticket) {
  const status = TICKET_STATUS_LABELS[ticket.status] || ticket.status;
  const priority = PRIORITY_LABELS[ticket.priority] || ticket.priority;
  return `
    <div class="data-card ticket-card">
      <div class="card-header">
        <span class="card-title">${escapeHtml(ticket.subject)}</span>
        <span class="card-badge ticket-status-${escapeHtml(ticket.status)}">${status}</span>
      </div>
      <div class="card-body">
        <div class="card-row"><span class="card-label">工单号</span><span class="card-value">${escapeHtml(ticket.ticket_code)}</span></div>
        <div class="card-row"><span class="card-label">类型</span><span class="card-value">${escapeHtml(ticket.issue_type)}</span></div>
        <div class="card-row"><span class="card-label">优先级</span><span class="card-value priority-${escapeHtml(ticket.priority)}">${priority}</span></div>
        ${ticket.description ? `<div class="card-row"><span class="card-label">描述</span><span class="card-value">${escapeHtml(ticket.description).substring(0, 100)}</span></div>` : ""}
        ${ticket.resolution ? `<div class="card-row"><span class="card-label">解决</span><span class="card-value">${escapeHtml(ticket.resolution).substring(0, 100)}</span></div>` : ""}
      </div>
    </div>`;
}

function renderToolCards(toolOutputs) {
  if (!toolOutputs || toolOutputs.length === 0) return "";
  const cards = [];
  for (const t of toolOutputs) {
    const r = t.result || {};
    if (t.tool_name === "get_customer_orders" && r.orders) {
      for (const order of r.orders) cards.push(renderOrderCard(order));
    } else if (t.tool_name === "create_order" && r.order) {
      cards.push(renderOrderCard(r.order));
    } else if (t.tool_name === "update_order" && r.order) {
      cards.push(renderOrderCard(r.order));
    } else if (t.tool_name === "cancel_order" && r.order) {
      cards.push(renderOrderCard(r.order));
    } else if (t.tool_name === "get_customer_tickets" && r.tickets) {
      for (const ticket of r.tickets) cards.push(renderTicketCard(ticket));
    }
  }
  if (cards.length === 0) return "";
  return `<div class="data-cards">${cards.join("")}</div>`;
}

function formatTime(isoString) {
  if (!isoString) return "";
  const d = new Date(isoString);
  const now = new Date();
  const isToday = d.toDateString() === now.toDateString();
  const time = d.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
  if (isToday) return time;
  return d.toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" }) + " " + time;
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

const API_BASE = "/api";

// ── Conversation API ─────────────────────────────────

async function fetchConversations() {
  const res = await fetch(`${API_BASE}/conversations`, {
    headers: getAuthHeaders(),
  });
  if (res.status === 401) { AUTH.logout(); return []; }
  if (!res.ok) return [];
  const data = await res.json();
  return data.conversations || [];
}

async function createConversation() {
  const res = await fetch(`${API_BASE}/conversations`, {
    method: "POST",
    headers: getAuthHeaders(),
    body: JSON.stringify({ title: "新会话" }),
  });
  if (res.status === 401) { AUTH.logout(); return null; }
  if (!res.ok) return null;
  return res.json();
}

async function fetchConversationMessages(convId) {
  const res = await fetch(`${API_BASE}/conversations/${convId}/messages`, {
    headers: getAuthHeaders(),
  });
  if (res.status === 401) { AUTH.logout(); return null; }
  if (!res.ok) return null;
  return res.json();
}

async function deleteConversation(convId) {
  const res = await fetch(`${API_BASE}/conversations/${convId}`, {
    method: "DELETE",
    headers: getAuthHeaders(),
  });
  return res.ok;
}

// ── Image preview ──────────────────────────────────────

function updateImagePreview() {
  const file = chatState.imageFile;
  if (!file) {
    chatImagePreview.classList.add("hidden");
    chatImagePreview.innerHTML = "";
    return;
  }
  const url = URL.createObjectURL(file);
  chatImagePreview.classList.remove("hidden");
  chatImagePreview.innerHTML = `
    <img src="${url}" alt="预览" />
    <button type="button" class="remove-preview" title="移除">✕</button>
  `;
  chatImagePreview.querySelector(".remove-preview").addEventListener("click", () => {
    chatState.imageFile = null;
    chatImageInput.value = "";
    updateImagePreview();
  });
}

// ── Render chat ────────────────────────────────────────

function renderChat() {
  if (chatState.messages.length === 0) {
    chatTimeline.innerHTML = `
      <div class="empty-chat-state">
        <div class="empty-icon">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
        </div>
        <h3>有什么可以帮您？</h3>
        <p>输入问题，Agent 会实时展示思考过程和最终回答。</p>
        <div class="prompt-chips">
          <button class="prompt-chip" data-prompt="帮我查一下我最近的订单">查最近订单</button>
          <button class="prompt-chip" data-prompt="我的售后工单处理得怎么样了？">查看工单</button>
          <button class="prompt-chip" data-prompt="退货退款政策是怎样的？">退货政策</button>
        </div>
      </div>
    `;
    bindPromptChips();
    return;
  }

  chatTimeline.innerHTML = chatState.messages
    .map((message) => {
      const isUser = message.role === "user";

      // Avatar
      const avatar = isUser
        ? `<span class="message-avatar">你</span>`
        : `<span class="message-avatar">AI</span>`;

      // Time
      const time = message.created_at
        ? `<span class="message-time">${formatTime(message.created_at)}</span>`
        : "";

      // Content
      let contentHtml;
      if (message.streaming) {
        contentHtml = `<p class="streaming-placeholder"><span class="streaming-dots">Agent 正在处理</span></p>`;
      } else if (isUser) {
        contentHtml = `<p>${escapeHtml(message.content).replaceAll("\n", "<br />")}</p>`;
      } else {
        contentHtml = renderMarkdown(message.content);
      }

      // Image
      const imageHtml = message.imageUrl
        ? `<img class="message-image" src="${message.imageUrl}" alt="消息图片" />`
        : "";

      // Audio
      const audioHtml = message.audioUrl
        ? `<p class="audio-meta">声音：${escapeHtml(message.voiceLabel || "默认")}</p>
           <audio controls class="message-audio" src="${message.audioUrl}"></audio>`
        : "";

      // Stream log
      const streamHtml = message.streamLog && message.streamLog.length > 0
        ? `<div class="stream-log-inline">${message.streamLog.map((e) => {
            let icon = "●";
            if (e.type === "status") icon = "◌";
            else if (e.type === "tool_call") icon = "→";
            else if (e.type === "tool_result") icon = "✓";
            else if (e.type === "handoff") icon = "▲";
            return `<span class="stream-entry-inline stream-${e.type}"><span class="stream-icon">${icon}</span>${escapeHtml(e.text)}</span>`;
          }).join("")}</div>`
        : "";

      // Tool outputs
      const toolCardsHtml = renderToolCards(message.toolOutputs);
      const toolsHtml = message.toolOutputs && message.toolOutputs.length > 0
        ? `<details class="tool-steps">
            <summary>工具调用（${message.toolOutputs.length} 步）</summary>
            <div class="tool-step-list">
              ${message.toolOutputs.map((t) => {
                const args = Object.keys(t.arguments || {}).length > 0
                  ? JSON.stringify(t.arguments)
                  : "";
                const ok = t.result && !t.result.error;
                return `<div class="tool-step">
                  <span class="tool-step-icon">⚡</span>
                  <span class="tool-step-name">${escapeHtml(t.tool_name)}</span>
                  ${args ? `<span class="tool-step-args">${escapeHtml(args)}</span>` : ""}
                  <span class="tool-step-badge ${ok ? "ok" : "err"}">${ok ? "成功" : "失败"}</span>
                </div>`;
              }).join("")}
            </div>
          </details>`
        : "";

      return `
        <article class="message-bubble ${isUser ? "user-bubble" : "assistant-bubble"}">
          <div class="message-header">
            ${avatar}
            ${time}
          </div>
          <div class="message-content">
            ${contentHtml}
            ${imageHtml}
            ${audioHtml}
          </div>
          ${toolCardsHtml}
          ${streamHtml}
          ${toolsHtml}
        </article>
      `;
    })
    .join("");

  chatTimeline.scrollTop = chatTimeline.scrollHeight;
  bindPromptChips();
}

function bindPromptChips() {
  document.querySelectorAll(".prompt-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      chatInput.value = btn.dataset.prompt || "";
      chatInput.focus();
      autoResizeInput();
    });
  });
}

// ── Input auto-resize ──────────────────────────────────

function autoResizeInput() {
  chatInput.style.height = "auto";
  chatInput.style.height = Math.min(chatInput.scrollHeight, 150) + "px";
}

// ── Context builder ────────────────────────────────────

function buildContextualQuery(nextMessage) {
  const recentMessages = chatState.messages.slice(-6);
  if (recentMessages.length === 0) return nextMessage;

  const transcript = recentMessages
    .map((m) => `${m.role === "user" ? "用户" : "助手"}：${m.content}`)
    .join("\n");

  return `以下是最近对话上下文，请结合上下文回答最后一个问题。\n\n${transcript}\n用户：${nextMessage}`;
}

function getAuthHeaders() {
  const headers = { "Content-Type": "application/json" };
  const token = AUTH.getToken();
  if (token) headers["Authorization"] = "Bearer " + token;
  return headers;
}

async function buildPayload(message) {
  const payload = {
    query: buildContextualQuery(message),
    images: [],
    debug_planner: false,
    enable_speech: isSpeechEnabled(),
    speech_voice: isSpeechEnabled() ? chatSpeechVoiceSelect.value : "longanyang",
    speech_format: "mp3",
  };

  if (chatState.imageFile) {
    const imageBase64 = await fileToBase64(chatState.imageFile);
    payload.images.push({
      image_base64: imageBase64,
      mime_type: chatState.imageFile.type || "image/png",
    });
  }

  return payload;
}

// ── Submit ─────────────────────────────────────────────

async function onSubmit(event) {
  event.preventDefault();

  const text = chatInput.value.trim();
  if (!text) {
    setChatStatus("请输入消息", "error");
    return;
  }

  // Add user message
  chatState.messages.push({
    role: "user",
    content: text,
    imageUrl: chatState.imageFile ? URL.createObjectURL(chatState.imageFile) : "",
    created_at: new Date().toISOString(),
  });
  renderChat();
  
  // Clear input immediately after sending (before building payload)
  chatInput.value = "";
  autoResizeInput();
  chatState.imageFile = null;
  chatImageInput.value = "";
  updateImagePreview();
  
  sendChatButton.disabled = true;

  // Add placeholder assistant message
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
    created_at: "",
  });
  renderChat();
  setChatStatus("回复中", "loading");

  try {
    const payload = await buildPayload(text);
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
          conversation_id: convState.currentConvId,
          original_message: text,
        }));
      };

      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);

        switch (data.type) {
          case "status": {
            const labels = {
              received: "正在为您处理...",
              classifying: "正在分类意图...",
              planning: "正在规划工具链...",
              finalizing: "正在生成最终回答...",
              executing: "正在执行...",
              fast_track: "正在生成回答...",
            };
            const label = labels[data.stage] || data.stage;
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
          case "conversation_title":
            const conv = convState.conversations.find((c) => c.id === convState.currentConvId);
            if (conv) {
              conv.title = data.title;
              renderConversationList();
            }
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

    // Update with final data
    const msg = chatState.messages[streamMsgId];
    msg.content = result.answer || "接口未返回 answer。";
    msg.streaming = false;
    msg.toolOutputs = result.tool_outputs && result.tool_outputs.length > 0 ? result.tool_outputs : null;
    msg.audioUrl = result.speech_download_url || "";
    msg.voiceCode = result.speech_voice || chatSpeechVoiceSelect.value;
    msg.voiceLabel = VOICE_LABELS[result.speech_voice || chatSpeechVoiceSelect.value] || "";
    msg.created_at = new Date().toISOString();
    renderChat();
    setChatStatus("已完成", "success");
  } catch (error) {
    const message = error instanceof Error ? error.message : "请求失败";
    const msg = chatState.messages[streamMsgId];
    if (msg) {
      msg.content = `请求失败：${message}`;
      msg.streaming = false;
      msg.created_at = new Date().toISOString();
    }
    renderChat();
    setChatStatus("请求失败", "error");
  } finally {
    sendChatButton.disabled = false;
  }
}

// ── Event listeners ────────────────────────────────────

chatForm.addEventListener("submit", onSubmit);

chatImageInput.addEventListener("change", (event) => {
  chatState.imageFile = event.target.files[0] || null;
  updateImagePreview();
});

chatInput.addEventListener("input", autoResizeInput);

chatInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    chatForm.requestSubmit();
  }
});

logoutBtn.addEventListener("click", () => AUTH.logout());

// ── Memory sidebar ─────────────────────────────────────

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

// ── Conversation list rendering ─────────────────────────

function renderConversationList() {
  if (convState.conversations.length === 0) {
    convList.innerHTML = '<div class="conv-empty">暂无会话</div>';
    return;
  }

  convList.innerHTML = convState.conversations
    .map((conv) => `
      <div class="conv-item ${conv.id === convState.currentConvId ? "active" : ""}"
           data-conv-id="${conv.id}">
        <span class="conv-item-title">${escapeHtml(conv.title)}</span>
        <button class="conv-item-delete" data-conv-id="${conv.id}" title="删除会话">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>
        </button>
      </div>
    `)
    .join("");

  convList.querySelectorAll(".conv-item").forEach((item) => {
    item.addEventListener("click", (e) => {
      if (e.target.closest(".conv-item-delete")) return;
      const convId = parseInt(item.dataset.convId);
      switchConversation(convId);
    });
  });

  convList.querySelectorAll(".conv-item-delete").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const convId = parseInt(btn.dataset.convId);
      handleDeleteConversation(convId);
    });
  });
}

async function switchConversation(convId) {
  if (convId === convState.currentConvId) return;

  convState.currentConvId = convId;
  renderConversationList();

  const data = await fetchConversationMessages(convId);
  if (!data) return;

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
    created_at: m.created_at || "",
  }));
  renderChat();
}

async function handleNewConversation() {
  const conv = await createConversation();
  if (!conv) return;

  convState.currentConvId = conv.id;
  convState.conversations.unshift({
    id: conv.id,
    title: conv.title,
    created_at: conv.created_at,
    updated_at: conv.updated_at,
    message_count: 0,
  });
  renderConversationList();

  chatState.messages = [];
  renderChat();
  chatInput.focus();
}

async function handleDeleteConversation(convId) {
  if (!confirm("确定删除这个会话吗？")) return;

  const ok = await deleteConversation(convId);
  if (!ok) return;

  convState.conversations = convState.conversations.filter((c) => c.id !== convId);
  renderConversationList();

  if (convId === convState.currentConvId) {
    if (convState.conversations.length > 0) {
      switchConversation(convState.conversations[0].id);
    } else {
      handleNewConversation();
    }
  }
}

// ── Init ───────────────────────────────────────────────

async function initApp() {
  showUserBar();

  const conversations = await fetchConversations();
  convState.conversations = conversations;

  if (conversations.length > 0) {
    convState.currentConvId = conversations[0].id;
    const data = await fetchConversationMessages(conversations[0].id);
    if (data && data.messages.length > 0) {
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
        created_at: m.created_at || "",
      }));
    }
  } else {
    await handleNewConversation();
  }

  renderConversationList();
  renderChat();
}

newConvBtn.addEventListener("click", handleNewConversation);

// ── Notifications ────────────────────────────────────────

const notificationBar = document.getElementById("notificationBar");
const notificationList = document.getElementById("notificationList");
const notifMarkAllBtn = document.getElementById("notifMarkAllBtn");

async function fetchNotifications() {
  const customerId = localStorage.getItem("customer_id");
  if (!customerId) return [];
  try {
    const resp = await fetch(`${API_BASE}/notifications?customer_id=${customerId}&unread_only=true`);
    if (!resp.ok) return [];
    return await resp.json();
  } catch {
    return [];
  }
}

async function markNotificationRead(id) {
  const customerId = localStorage.getItem("customer_id");
  if (!customerId) return;
  try {
    await fetch(`${API_BASE}/notifications/${id}/read?customer_id=${customerId}`, { method: "PUT" });
  } catch {}
}

async function markAllNotificationsRead() {
  const customerId = localStorage.getItem("customer_id");
  if (!customerId) return;
  try {
    await fetch(`${API_BASE}/notifications/read-all?customer_id=${customerId}`, { method: "PUT" });
    renderNotifications([]);
  } catch {}
}

function formatNotifTime(isoStr) {
  if (!isoStr) return "";
  const d = new Date(isoStr);
  const now = new Date();
  const diffMs = now - d;
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return "刚刚";
  if (diffMin < 60) return `${diffMin}分钟前`;
  const diffHour = Math.floor(diffMin / 60);
  if (diffHour < 24) return `${diffHour}小时前`;
  return `${d.getMonth() + 1}/${d.getDate()} ${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function renderNotifications(notifications) {
  if (!notifications || notifications.length === 0) {
    notificationBar.classList.add("hidden");
    return;
  }
  notificationBar.classList.remove("hidden");
  notificationList.innerHTML = notifications
    .map(
      (n) => `
    <div class="notification-item" data-id="${n.id}">
      <div class="notification-item-content">
        <span class="notification-item-title">${escapeHtml(n.title)}</span>
        <span class="notification-item-text">${escapeHtml(n.content)}</span>
      </div>
      <span class="notification-item-time">${formatNotifTime(n.created_at)}</span>
      <button class="notification-read-btn" data-id="${n.id}">已读</button>
    </div>`
    )
    .join("");

  notificationList.querySelectorAll(".notification-read-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-id");
      await markNotificationRead(Number(id));
      const item = btn.closest(".notification-item");
      if (item) item.remove();
      if (notificationList.children.length === 0) {
        notificationBar.classList.add("hidden");
      }
    });
  });
}

notifMarkAllBtn.addEventListener("click", markAllNotificationsRead);

async function pollNotifications() {
  const notifications = await fetchNotifications();
  renderNotifications(notifications);
}

// Poll every 30 seconds
setInterval(pollNotifications, 30000);

initApp();
pollNotifications();
