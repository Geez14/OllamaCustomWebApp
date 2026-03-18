import time
from typing import Any, Generator, Iterable, List
from uuid import uuid4

from ollama import Client


class OllamaService:
    def __init__(
        self,
        host: str,
        port: int,
        model: str,
        client: Client | None = None,
        unload_timeout_seconds: float = 10.0,
        unload_poll_interval_seconds: float = 0.25,
    ) -> None:
        self.host = host
        self.port = port
        self.model = model
        self._available_models: List[str] = []
        self._chat_contexts: dict[str, List[dict]] = {}
        self._unload_timeout_seconds = unload_timeout_seconds
        self._unload_poll_interval_seconds = unload_poll_interval_seconds
        self._client = client or Client(host=f"http://{host}:{port}")
        self.refresh_models()

    @staticmethod
    def _extract_model_names(response: Any) -> List[str]:
        if isinstance(response, dict):
            raw_models = response.get("models", [])
        else:
            raw_models = getattr(response, "models", [])

        names: List[str] = []
        for item in raw_models:
            if isinstance(item, dict):
                model_name = item.get("model") or item.get("name")
            else:
                model_name = getattr(item, "model", None) or getattr(item, "name", None)

            if model_name:
                model_name_str = str(model_name)
                if model_name_str not in names:
                    names.append(model_name_str)

        return names

    def is_online(self) -> bool:
        self._client.ps()
        return True

    def refresh_models(self) -> List[str]:
        try:
            response = self._client.list()
            self._available_models = self._extract_model_names(response)
        except Exception:
            return list(self._available_models)

        if self.model not in self._available_models and self._available_models:
            self.model = self._available_models[0]

        return list(self._available_models)

    def list_models(self) -> List[str]:
        return list(self._available_models)

    def get_active_model(self) -> str:
        return self.model

    def _get_running_models(self) -> tuple[List[str], bool]:
        try:
            response = self._client.ps()
        except Exception:
            return [], False

        return self._extract_model_names(response), True

    def _purge_model_from_memory(self, model: str) -> bool:
        self._client.generate(model=model, keep_alive=0)

        deadline = time.monotonic() + self._unload_timeout_seconds
        while time.monotonic() < deadline:
            running_models, check_available = self._get_running_models()
            if check_available and model not in running_models:
                return True
            time.sleep(self._unload_poll_interval_seconds)

        return False

    def switch_model(self, model: str) -> dict[str, Any]:
        if not model:
            raise ValueError("Model is required.")

        available_models = self.refresh_models()
        if available_models and model not in available_models:
            raise ValueError(f"Model '{model}' is not available.")

        previous_model = self.model
        result = {
            "previous": previous_model,
            "selected": model,
            "checkAvailable": False,
            "activeProcessFound": False,
            "stopIssued": False,
            "purged": previous_model == model,
            "message": "Model already selected." if previous_model == model else "Ready to switch.",
        }

        if previous_model == model:
            return result

        running_models, check_available = self._get_running_models()
        result["checkAvailable"] = check_available
        result["activeProcessFound"] = previous_model in running_models if check_available else False

        if result["activeProcessFound"]:
            result["stopIssued"] = True
            result["purged"] = self._purge_model_from_memory(previous_model)
            if not result["purged"]:
                raise RuntimeError(
                    f"Timed out while unloading model '{previous_model}' from memory."
                )
            result["message"] = f"Purged '{previous_model}' from RAM before switching."
        elif check_available:
            result["purged"] = True
            result["message"] = "No running model process was found, so stop was skipped."
        else:
            result["purged"] = False
            result["message"] = "Process check unavailable, so stop was skipped."

        self.model = model
        return result

    def set_active_model(self, model: str) -> str:
        self.switch_model(model)
        if model not in self._available_models:
            self._available_models.append(model)
        return self.model

    def ensure_context(self, context_id: str | None = None) -> str:
        candidate = context_id or str(uuid4())
        self._chat_contexts.setdefault(candidate, [])
        return candidate

    def clear_context(self, context_id: str | None = None) -> bool:
        if context_id:
            return self._chat_contexts.pop(context_id, None) is not None

        self._chat_contexts.clear()
        return True

    def stream_chat(
        self,
        prompt: str,
        image_paths: List[str] | None = None,
        model: str | None = None,
        context_id: str | None = None,
    ) -> Generator[str, None, None]:
        selected_model = model or self.model
        context_key = self.ensure_context(context_id) if context_id else None
        history = list(self._chat_contexts.get(context_key, [])) if context_key else []

        message = {
            "role": "user",
            "content": prompt,
        }
        if image_paths:
            message["images"] = image_paths

        messages = history + [message]

        stream: Iterable[dict] = self._client.chat(
            model=selected_model,
            messages=messages,
            stream=True,
        )

        assistant_parts: List[str] = []
        for chunk in stream:
            token = chunk.get("message", {}).get("content", "")
            if token:
                assistant_parts.append(token)
                yield token

        if context_key:
            assistant_message = {
                "role": "assistant",
                "content": "".join(assistant_parts),
            }
            self._chat_contexts[context_key] = history + [message, assistant_message]
