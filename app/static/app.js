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

const queryForm = document.getElementById("queryForm");
const queryInput = document.getElementById("queryInput");
const imageInput = document.getElementById("imageInput");
const imagePreview = document.getElementById("imagePreview");
const speechVoiceSelect = document.getElementById("speechVoiceSelect");
const submitButton = document.getElementById("submitButton");
const statusBadge = document.getElementById("statusBadge");
const answerOutput = document.getElementById("answerOutput");
const audioVoiceMeta = document.getElementById("audioVoiceMeta");
const audioPlayer = document.getElementById("audioPlayer");
const userBar = document.getElementById("userBar");
const userBarInfo = document.getElementById("userBarInfo");
const logoutBtn = document.getElementById("logoutBtn");
const streamLog = document.getElementById("streamLog");
const streamLogEntries = document.getElementById("streamLogEntries");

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
  return speechVoiceSelect.value !== "none";
}

function setStatus(text, variant = "") {
  statusBadge.textContent = text;
  statusBadge.className = `status-badge${variant ? ` ${variant}` : ""}`;
}

function setBlockContent(element, content, placeholder = false) {
  element.textContent = content;
  element.classList.toggle("placeholder", placeholder);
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

function renderImagePreview(file) {
  if (!file) {
    imagePreview.classList.add("is-empty");
    imagePreview.innerHTML = "<span>未选择图片</span>";
    return;
  }

  const previewUrl = URL.createObjectURL(file);
  imagePreview.classList.remove("is-empty");
  imagePreview.innerHTML = `<img src="${previewUrl}" alt="预览图片" />`;
}

async function buildPayload() {
  const payload = {
    query: queryInput.value.trim(),
    images: [],
    debug_planner: false,
    enable_speech: isSpeechEnabled(),
    speech_voice: isSpeechEnabled() ? speechVoiceSelect.value : "longanyang",
    speech_format: "mp3",
  };

  const file = imageInput.files[0];
  if (file) {
    const imageBase64 = await fileToBase64(file);
    payload.images.push({
      image_base64: imageBase64,
      mime_type: file.type || "image/png",
    });
  }

  return payload;
}

function getAuthHeaders() {
  const headers = { "Content-Type": "application/json" };
  const token = AUTH.getToken();
  if (token) {
    headers["Authorization"] = "Bearer " + token;
  }
  return headers;
}

function escapeHtml(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function addStreamEntry(type, content) {
  streamLog.classList.remove("hidden");
  const entry = document.createElement("div");
  entry.className = `stream-entry stream-${type}`;

  let icon = "●";
  let label = "";
  switch (type) {
    case "status":
      icon = "◌";
      label = content;
      break;
    case "tool_call":
      icon = "→";
      label = `调用工具: ${content}`;
      break;
    case "tool_result":
      icon = "✓";
      label = `工具完成: ${content}`;
      break;
    case "handoff":
      icon = "▲";
      label = `转接人工: ${content}`;
      break;
    case "error":
      icon = "✕";
      label = content;
      break;
  }

  entry.innerHTML = `<span class="stream-icon">${icon}</span><span class="stream-text">${escapeHtml(label)}</span>`;
  streamLogEntries.appendChild(entry);
  entry.scrollIntoView({ behavior: "smooth", block: "end" });
}

function clearStreamLog() {
  streamLogEntries.innerHTML = "";
  streamLog.classList.add("hidden");
}

function renderToolOutputs(toolOutputs) {
  const existing = document.getElementById("toolOutputsBlock");
  if (existing) existing.remove();

  const block = document.createElement("details");
  block.id = "toolOutputsBlock";
  block.className = "tool-outputs-block";
  block.innerHTML = `
    <summary>查看工具调用详情 (${toolOutputs.length} 次)</summary>
    <pre>${escapeHtml(JSON.stringify(toolOutputs, null, 2))}</pre>
  `;
  answerOutput.parentNode.insertBefore(block, answerOutput.nextSibling);
}

async function submitQuery(event) {
  event.preventDefault();

  if (!queryInput.value.trim()) {
    setStatus("请输入问题", "error");
    return;
  }

  submitButton.disabled = true;
  clearStreamLog();
  setStatus("正在连接", "loading");
  setBlockContent(answerOutput, "等待 Agent 响应...");
  document.getElementById("toolOutputsBlock")?.remove();
  audioVoiceMeta.classList.add("hidden");
  audioVoiceMeta.textContent = "";
  audioPlayer.classList.add("hidden");
  audioPlayer.removeAttribute("src");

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
            };
            const label = labels[stage] || stage;
            setStatus(label, "loading");
            addStreamEntry("status", label);
            break;
          }
          case "tool_call":
            setStatus(`调用: ${data.tool_name}`, "loading");
            addStreamEntry("tool_call", data.tool_name + "(" + JSON.stringify(data.arguments || {}) + ")");
            break;
          case "tool_result":
            addStreamEntry("tool_result", data.tool_name);
            break;
          case "handoff":
            addStreamEntry("handoff", `${data.ticket_code || ""} ${data.message || ""}`);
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

      ws.onerror = () => {
        reject(new Error("WebSocket 连接失败"));
      };

      ws.onclose = () => {
        if (lastResult) resolve(lastResult);
        else reject(new Error("连接异常关闭"));
      };
    });

    setBlockContent(answerOutput, result.answer || "接口未返回 answer。");

    if (result.speech_download_url) {
      const voiceCode = result.speech_voice || speechVoiceSelect.value;
      const voiceLabel = VOICE_LABELS[voiceCode] || voiceCode;
      audioVoiceMeta.textContent = `当前声音：${voiceLabel}`;
      audioVoiceMeta.classList.remove("hidden");
      audioPlayer.src = result.speech_download_url;
      audioPlayer.classList.remove("hidden");
    }

    if (result.tool_outputs && result.tool_outputs.length > 0) {
      renderToolOutputs(result.tool_outputs);
    }

    setStatus("查询完成", "success");
  } catch (error) {
    const message = error instanceof Error ? error.message : "请求失败";
    setBlockContent(answerOutput, message);
    addStreamEntry("error", message);
    setStatus("查询失败", "error");
  } finally {
    submitButton.disabled = false;
  }
}

queryForm.addEventListener("submit", submitQuery);
imageInput.addEventListener("change", (event) => {
  const file = event.target.files[0];
  renderImagePreview(file);
});

document.querySelectorAll(".prompt-chip").forEach((button) => {
  button.addEventListener("click", () => {
    queryInput.value = button.dataset.prompt || "";
    queryInput.focus();
  });
});

logoutBtn.addEventListener("click", () => AUTH.logout());

showUserBar();
