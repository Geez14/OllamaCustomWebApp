import io
import json
from pathlib import Path
from uuid import uuid4

from app import create_app


class FakeOllamaService:
    def __init__(
        self,
        online=True,
        tokens=None,
        fail_stream=False,
        models=None,
        process_check_available=True,
        running_models=None,
    ):
        self.online = online
        self.tokens = tokens or ["hello", " world"]
        self.fail_stream = fail_stream
        self.models = models or ["gemma3:1b-it-qat", "gemma3:1b", "gemma3:4b"]
        self.active_model = self.models[0]
        self.process_check_available = process_check_available
        self.running_models = list(running_models or [])
        self.calls = []
        self.contexts = {}
        self.switch_calls = []
        self.unload_calls = []

    def is_online(self):
        if not self.online:
            raise RuntimeError("offline")
        return True

    def refresh_models(self):
        return list(self.models)

    def list_models(self):
        return list(self.models)

    def get_active_model(self):
        return self.active_model

    def set_active_model(self, model):
        if model not in self.models:
            raise ValueError(f"Model '{model}' is not available.")
        self.active_model = model
        return self.active_model

    def switch_model(self, model):
        if model not in self.models:
            raise ValueError(f"Model '{model}' is not available.")

        previous_model = self.active_model
        result = {
            "previous": previous_model,
            "selected": model,
            "checkAvailable": self.process_check_available,
            "activeProcessFound": False,
            "stopIssued": False,
            "purged": previous_model == model,
            "message": "Model already selected." if previous_model == model else "Ready to switch.",
        }

        if previous_model != model:
            active_process_found = self.process_check_available and previous_model in self.running_models
            result["activeProcessFound"] = active_process_found
            if active_process_found:
                result["stopIssued"] = True
                result["purged"] = True
                self.unload_calls.append(previous_model)
                self.running_models = [item for item in self.running_models if item != previous_model]
                result["message"] = f"Purged '{previous_model}' from RAM before switching."
            elif self.process_check_available:
                result["purged"] = True
                result["message"] = "No running model process was found, so stop was skipped."
            else:
                result["purged"] = False
                result["message"] = "Process check unavailable, so stop was skipped."

            self.active_model = model

        self.switch_calls.append(result)
        return result

    def ensure_context(self, context_id=None):
        key = context_id or str(uuid4())
        self.contexts.setdefault(key, [])
        return key

    def clear_context(self, context_id=None):
        if context_id is None:
            self.contexts.clear()
            return True
        return self.contexts.pop(context_id, None) is not None

    def stream_chat(self, prompt, image_paths=None, model=None, context_id=None):
        selected_model = model or self.active_model
        key = self.ensure_context(context_id)
        history = list(self.contexts.get(key, []))

        self.calls.append(
            {
                "prompt": prompt,
                "images": image_paths or [],
                "model": selected_model,
                "context_id": key,
                "history_size": len(history),
            }
        )

        if self.fail_stream:
            raise RuntimeError("stream failed")

        assistant = []
        for token in self.tokens:
            assistant.append(token)
            yield token

        self.contexts[key] = history + [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": "".join(assistant)},
        ]


def _create_test_client(tmp_path, service):
    app = create_app(
        {
            "TESTING": True,
            "UPLOAD_FOLDER": str(tmp_path),
            "SECRET_KEY": "test-secret",
            "OLLAMA_SERVICE": service,
        }
    )
    return app.test_client(), service


def _parse_sse_events(body):
    events = []
    for block in body.strip().split("\n\n"):
        if not block.strip():
            continue

        event_name = None
        payload = {}
        for line in block.split("\n"):
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            if line.startswith("data:"):
                payload = json.loads(line.split(":", 1)[1].strip())

        events.append((event_name, payload))
    return events


def test_status_online(tmp_path):
    client, _ = _create_test_client(tmp_path, FakeOllamaService(online=True))

    response = client.get("/api/status")

    assert response.status_code == 200
    assert response.json["status"] == "online"
    assert response.json["model"] == "gemma3:1b-it-qat"


def test_status_offline(tmp_path):
    client, _ = _create_test_client(tmp_path, FakeOllamaService(online=False))

    response = client.get("/api/status")

    assert response.status_code == 200
    assert response.json["status"] == "offline"


def test_models_endpoint(tmp_path):
    client, _ = _create_test_client(tmp_path, FakeOllamaService())

    response = client.get("/api/models")

    assert response.status_code == 200
    assert "gemma3:4b" in response.json["models"]


def test_select_model_endpoint(tmp_path):
    client, service = _create_test_client(
        tmp_path,
        FakeOllamaService(running_models=["gemma3:1b-it-qat"]),
    )

    response = client.post("/api/models/select", json={"model": "gemma3:4b"})

    assert response.status_code == 200
    assert response.json["selected"] == "gemma3:4b"
    assert service.active_model == "gemma3:4b"
    assert response.json["switch"]["stopIssued"] is True
    assert response.json["switch"]["purged"] is True
    assert service.unload_calls == ["gemma3:1b-it-qat"]
    assert response.json["contextId"]


def test_select_model_skips_stop_when_process_check_unavailable(tmp_path):
    client, service = _create_test_client(
        tmp_path,
        FakeOllamaService(process_check_available=False),
    )

    response = client.post("/api/models/select", json={"model": "gemma3:4b"})

    assert response.status_code == 200
    assert response.json["selected"] == "gemma3:4b"
    assert response.json["switch"]["checkAvailable"] is False
    assert response.json["switch"]["stopIssued"] is False
    assert response.json["switch"]["purged"] is False
    assert service.unload_calls == []


def test_generate_stream_success_with_context(tmp_path):
    client, service = _create_test_client(tmp_path, FakeOllamaService(tokens=["A", "B", "C"]))

    first = client.post("/api/generate/stream", data={"prompt": "hello", "model": "gemma3:4b"}, buffered=True)
    assert first.status_code == 200
    first_events = _parse_sse_events(first.get_data(as_text=True))
    first_meta = next(payload for event, payload in first_events if event == "meta")
    context_id = first_meta["contextId"]

    second = client.post("/api/generate/stream", data={"prompt": "follow up"}, buffered=True)
    assert second.status_code == 200
    assert service.calls[0]["model"] == "gemma3:4b"
    assert service.calls[1]["context_id"] == context_id
    assert service.calls[1]["history_size"] == 2


def test_generate_stream_resets_context_when_model_changes(tmp_path):
    client, service = _create_test_client(tmp_path, FakeOllamaService(tokens=["A"]))

    first = client.post("/api/generate/stream", data={"prompt": "hello"}, buffered=True)
    first_meta = next(payload for event, payload in _parse_sse_events(first.get_data(as_text=True)) if event == "meta")

    second = client.post(
        "/api/generate/stream",
        data={"prompt": "switch", "model": "gemma3:4b"},
        buffered=True,
    )
    second_meta = next(payload for event, payload in _parse_sse_events(second.get_data(as_text=True)) if event == "meta")

    assert first_meta["contextId"] != second_meta["contextId"]
    assert service.calls[1]["history_size"] == 0
    assert service.calls[1]["model"] == "gemma3:4b"


def test_generate_stream_with_image_upload(tmp_path):
    client, service = _create_test_client(tmp_path, FakeOllamaService(tokens=["ok"]))

    response = client.post(
        "/api/generate/stream",
        data={
            "prompt": "vision",
            "image": (io.BytesIO(b"fake-image-content"), "scan.png"),
        },
        buffered=True,
    )

    assert response.status_code == 200
    assert len(service.calls) == 1
    assert len(service.calls[0]["images"]) == 1
    uploaded_file = Path(service.calls[0]["images"][0])
    assert uploaded_file.exists()


def test_clear_context_restarts_conversation(tmp_path):
    client, service = _create_test_client(tmp_path, FakeOllamaService(tokens=["x"]))

    first = client.post("/api/generate/stream", data={"prompt": "one"}, buffered=True)
    first_meta = next(payload for event, payload in _parse_sse_events(first.get_data(as_text=True)) if event == "meta")
    first_context = first_meta["contextId"]

    clear_response = client.post("/api/context/clear", json={"contextId": first_context})
    assert clear_response.status_code == 200

    second = client.post("/api/generate/stream", data={"prompt": "two"}, buffered=True)
    second_meta = next(payload for event, payload in _parse_sse_events(second.get_data(as_text=True)) if event == "meta")
    second_context = second_meta["contextId"]

    assert first_context != second_context
    assert service.calls[1]["history_size"] == 0


def test_generate_stream_missing_prompt(tmp_path):
    client, _ = _create_test_client(tmp_path, FakeOllamaService())

    response = client.post("/api/generate/stream", data={"prompt": "   "})

    assert response.status_code == 400
    assert "error" in response.json


def test_generate_stream_error_event(tmp_path):
    client, _ = _create_test_client(tmp_path, FakeOllamaService(fail_stream=True))

    response = client.post("/api/generate/stream", data={"prompt": "fail"}, buffered=True)

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "event: error" in body
    assert "stream failed" in body
