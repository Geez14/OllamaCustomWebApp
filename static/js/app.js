const ui = {
    statusDot: document.getElementById("statusDot"),
    statusText: document.getElementById("statusText"),
    form: document.getElementById("promptForm"),
    submitBtn: document.querySelector('#promptForm button[type="submit"]'),
    modelSelect: document.getElementById("modelSelect"),
    refreshModelsBtn: document.getElementById("refreshModels"),
    prompt: document.getElementById("prompt"),
    imageInput: document.getElementById("imageInput"),
    preview: document.getElementById("preview"),
    output: document.getElementById("output"),
    loader: document.getElementById("loader"),
    clearImageBtn: document.getElementById("clearImage"),
    clearChatBtn: document.getElementById("clearChat"),
    saveHistoryBtn: document.getElementById("saveHistory"),
    stopBtn: document.getElementById("stopStream"),
    streamMeta: document.getElementById("streamMeta"),
};

const streamState = {
    controller: null,
    contextId: null,
    rawOutput: "",
    isStreaming: false,
    isSwitchingModel: false,
    renderFrameId: null,
};

const HISTORY_STORAGE_KEY = "ollama_prompt_response_history";
const HISTORY_MAX_ITEMS = 200;

function getClientHistory() {
    try {
        const raw = window.localStorage.getItem(HISTORY_STORAGE_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed) ? parsed : [];
    } catch (_error) {
        return [];
    }
}

function updateSaveHistoryButtonState() {
    const hasHistory = getClientHistory().length > 0;
    ui.saveHistoryBtn.disabled = !hasHistory;
}

function downloadHistoryAsJson() {
    const history = getClientHistory();
    if (!history.length) {
        ui.streamMeta.textContent = "No saved history available.";
        updateSaveHistoryButtonState();
        return;
    }

    const payload = {
        exportedAt: new Date().toISOString(),
        count: history.length,
        items: history,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    const stamp = new Date().toISOString().replace(/[:.]/g, "-");
    link.href = url;
    link.download = `ollama-chat-history-${stamp}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
    ui.streamMeta.textContent = "History JSON downloaded";
}

function savePromptResponseToClientHistory({ prompt, response, model, contextId, status }) {
    try {
        const normalizedHistory = getClientHistory();

        normalizedHistory.push({
            timestamp: new Date().toISOString(),
            model,
            contextId: contextId || null,
            prompt,
            response,
            status,
        });

        const trimmed = normalizedHistory.slice(-HISTORY_MAX_ITEMS);
        window.localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(trimmed));
        updateSaveHistoryButtonState();
    } catch (_error) {
        // Keep UX non-blocking if storage is unavailable.
    }
}

function isUiLocked() {
    return streamState.isStreaming || streamState.isSwitchingModel;
}

function syncControls() {
    const locked = isUiLocked();
    ui.submitBtn.disabled = locked;
    ui.modelSelect.disabled = locked;
    ui.refreshModelsBtn.disabled = locked;
    ui.clearChatBtn.disabled = locked;
    ui.clearImageBtn.disabled = locked || !ui.imageInput.files[0];
    ui.imageInput.disabled = locked;
    ui.prompt.disabled = locked;
    ui.stopBtn.disabled = !streamState.isStreaming;
}

function setStreamingState(isStreaming, text = "") {
    streamState.isStreaming = isStreaming;
    ui.loader.textContent = text;
    ui.loader.classList.toggle("active", isStreaming);
    syncControls();
}

function setSwitchingState(isSwitching, text = "") {
    streamState.isSwitchingModel = isSwitching;
    ui.loader.textContent = text || (streamState.isStreaming ? ui.loader.textContent : "Ready");
    ui.loader.classList.toggle("active", isSwitching || streamState.isStreaming);
    syncControls();
}

function sanitizeHtml(html) {
    if (window.DOMPurify) {
        return window.DOMPurify.sanitize(html);
    }
    return html;
}

function renderMarkdownOutput() {
    if (!streamState.rawOutput) {
        ui.output.textContent = "Response stream will appear here...";
        return;
    }

    if (window.marked) {
        const rendered = window.marked.parse(streamState.rawOutput, {
            breaks: true,
            gfm: true,
        });
        ui.output.innerHTML = sanitizeHtml(rendered);
    } else {
        ui.output.textContent = streamState.rawOutput;
    }

    ui.output.scrollTop = ui.output.scrollHeight;
}

function scheduleOutputRender() {
    if (streamState.renderFrameId !== null) {
        return;
    }

    streamState.renderFrameId = window.requestAnimationFrame(() => {
        streamState.renderFrameId = null;
        renderMarkdownOutput();
    });
}

function resetOutput(message = "Response stream will appear here...") {
    streamState.rawOutput = "";
    ui.output.textContent = message;
}

async function refreshStatus() {
    try {
        const response = await fetch("/api/status");
        const data = await response.json();

        const online = data.status === "online";
        ui.statusDot.classList.toggle("online", online);
        ui.statusText.textContent = `${data.status.toUpperCase()} | ${data.host}:${data.port} | ${data.model}`;
    } catch (_error) {
        ui.statusDot.classList.remove("online");
        ui.statusText.textContent = "OFFLINE | status endpoint unavailable";
    }
}

function renderModelOptions(models, selectedModel) {
    ui.modelSelect.innerHTML = "";
    for (const model of models) {
        const option = document.createElement("option");
        option.value = model;
        option.textContent = model;
        option.selected = model === selectedModel;
        ui.modelSelect.append(option);
    }
    ui.modelSelect.dataset.currentModel = selectedModel || "";
}

async function loadModels() {
    const response = await fetch("/api/models");
    const data = await response.json();

    renderModelOptions(data.models || [], data.selected || "");
    if (data.selected) {
        ui.modelSelect.value = data.selected;
        ui.modelSelect.dataset.currentModel = data.selected;
    }
}

async function changeModel() {
    const model = ui.modelSelect.value;
    const previousModel = ui.modelSelect.dataset.currentModel || model;
    if (!model) {
        return;
    }

    setSwitchingState(true, "Switching model and releasing RAM...");

    try {
        const response = await fetch("/api/models/select", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ model }),
        });
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Failed to change model");
        }

        renderModelOptions(data.models || [], data.selected || model);
        ui.modelSelect.value = data.selected || model;
        ui.modelSelect.dataset.currentModel = ui.modelSelect.value;
        streamState.contextId = data.contextId || null;
        resetOutput();
        ui.streamMeta.textContent = data.switch?.message || "Model updated";
        await refreshStatus();
    } catch (error) {
        ui.modelSelect.value = previousModel;
        ui.modelSelect.dataset.currentModel = previousModel;
        throw error;
    } finally {
        setSwitchingState(false, "Ready");
    }
}

function clearPreview() {
    ui.preview.src = "";
    ui.preview.style.display = "none";
    ui.imageInput.value = "";
    syncControls();
}

function showPreview(file) {
    const objectUrl = URL.createObjectURL(file);
    ui.preview.src = objectUrl;
    ui.preview.style.display = "block";
    ui.preview.onload = () => URL.revokeObjectURL(objectUrl);
    syncControls();
}

function parseSseEvent(rawEvent) {
    const lines = rawEvent.split("\n");
    let event = "message";
    let data = "";

    for (const line of lines) {
        if (line.startsWith("event:")) {
            event = line.slice(6).trim();
        }
        if (line.startsWith("data:")) {
            data += line.slice(5).trim();
        }
    }

    if (!data) {
        return null;
    }

    try {
        return { event, payload: JSON.parse(data) };
    } catch (_error) {
        return { event, payload: { raw: data } };
    }
}

async function consumeEventStream(response) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
        const { value, done } = await reader.read();
        if (done) {
            break;
        }

        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";

        for (const rawEvent of events) {
            const parsed = parseSseEvent(rawEvent);
            if (!parsed) {
                continue;
            }

            if (parsed.event === "meta") {
                if (parsed.payload.contextId) {
                    streamState.contextId = parsed.payload.contextId;
                }

                const streamMode = parsed.payload.hasImage ? "Image included" : "Prompt only";
                const modelText = parsed.payload.model ? ` | ${parsed.payload.model}` : "";
                ui.streamMeta.textContent = `${streamMode}${modelText}`;
            }

            if (parsed.event === "token") {
                streamState.rawOutput += parsed.payload.token || "";
                scheduleOutputRender();
            }

            if (parsed.event === "error") {
                streamState.rawOutput += `\n\n**Error:** ${parsed.payload.error || "Unknown error"}`;
                scheduleOutputRender();
            }
        }
    }
}

async function onSubmit(event) {
    event.preventDefault();

    const prompt = ui.prompt.value.trim();
    if (!prompt) {
        resetOutput("Please enter a prompt first.");
        return;
    }

    const formData = new FormData();
    formData.append("prompt", prompt);
    formData.append("model", ui.modelSelect.value);

    if (streamState.contextId) {
        formData.append("contextId", streamState.contextId);
    }

    const file = ui.imageInput.files[0];
    if (file) {
        formData.append("image", file, file.name);
    }

    resetOutput("");
    ui.streamMeta.textContent = "Connecting stream...";
    setStreamingState(true, "Generating with Ollama stream...");

    streamState.controller = new AbortController();
    let finalStatus = "completed";

    try {
        const response = await fetch("/api/generate/stream", {
            method: "POST",
            body: formData,
            signal: streamState.controller.signal,
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.error || "Failed to start stream.");
        }

        await consumeEventStream(response);
        ui.streamMeta.textContent = "Stream completed";
    } catch (error) {
        if (error.name === "AbortError") {
            finalStatus = "stopped";
            ui.streamMeta.textContent = "Stream stopped";
            streamState.rawOutput += "\n\n*Stopped by user.*";
        } else {
            finalStatus = "failed";
            ui.streamMeta.textContent = "Stream failed";
            streamState.rawOutput += `\n\n**Request error:** ${error.message}`;
        }
        scheduleOutputRender();
    } finally {
        savePromptResponseToClientHistory({
            prompt,
            response: streamState.rawOutput,
            model: ui.modelSelect.value,
            contextId: streamState.contextId,
            status: finalStatus,
        });
        setStreamingState(false, "Ready");
        streamState.controller = null;
    }
}

function stopStreaming() {
    if (streamState.controller) {
        streamState.controller.abort();
    }
}

async function clearChatContext() {
    if (streamState.controller) {
        streamState.controller.abort();
    }

    const response = await fetch("/api/context/clear", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ contextId: streamState.contextId }),
    });

    const data = await response.json();
    if (!response.ok) {
        throw new Error(data.error || "Failed to clear context.");
    }

    streamState.contextId = data.contextId || null;
    resetOutput();
    ui.streamMeta.textContent = "Context cleared";
}

function setup() {
    ui.form.addEventListener("submit", onSubmit);
    ui.imageInput.addEventListener("change", () => {
        const file = ui.imageInput.files[0];
        if (file) {
            showPreview(file);
        } else {
            clearPreview();
        }
    });
    ui.clearImageBtn.addEventListener("click", clearPreview);
    ui.stopBtn.addEventListener("click", stopStreaming);
    ui.saveHistoryBtn.addEventListener("click", downloadHistoryAsJson);
    ui.clearChatBtn.addEventListener("click", async () => {
        try {
            await clearChatContext();
        } catch (error) {
            ui.streamMeta.textContent = `Clear context failed: ${error.message}`;
        }
    });
    ui.refreshModelsBtn.addEventListener("click", async () => {
        try {
            await loadModels();
            await refreshStatus();
            ui.streamMeta.textContent = "Models refreshed";
        } catch (error) {
            ui.streamMeta.textContent = `Model refresh failed: ${error.message}`;
        }
    });
    ui.modelSelect.addEventListener("change", async () => {
        try {
            await changeModel();
        } catch (error) {
            ui.streamMeta.textContent = `Model update failed: ${error.message}`;
        }
    });

    setStreamingState(false, "Ready");
    updateSaveHistoryButtonState();
    clearPreview();
    loadModels()
        .then(refreshStatus)
        .catch(() => {
            ui.streamMeta.textContent = "Failed to load models";
            refreshStatus();
        });
    window.setInterval(refreshStatus, 10000);
}

setup();
