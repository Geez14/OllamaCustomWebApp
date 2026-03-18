import json
from typing import Any

from flask import Blueprint, Response, current_app, jsonify, request, session, stream_with_context

from app.utils.upload import save_uploaded_file

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _sse(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def _get_prompt() -> str:
    form_prompt = request.form.get("prompt")
    if form_prompt:
        return form_prompt.strip()

    json_body = request.get_json(silent=True) or {}
    json_prompt = json_body.get("prompt", "")
    return str(json_prompt).strip()


def _get_request_value(key: str, default: str = "") -> str:
    form_value = request.form.get(key)
    if form_value is not None:
        return str(form_value).strip()

    json_body = request.get_json(silent=True) or {}
    value = json_body.get(key, default)
    if value is None:
        return ""
    return str(value).strip()


def _session_context_id(service, requested_context_id: str | None) -> str:
    context_id = requested_context_id or session.get("chat_context_id")
    context_key = service.ensure_context(context_id if context_id else None)
    session["chat_context_id"] = context_key
    return context_key


def _reset_session_context(service) -> str:
    previous_context_id = session.pop("chat_context_id", None)
    if previous_context_id:
        service.clear_context(previous_context_id)

    context_key = service.ensure_context()
    session["chat_context_id"] = context_key
    return context_key


@api_bp.get("/status")
def status() -> Response:
    service = current_app.config["OLLAMA_SERVICE"]
    current_model = session.get("selected_model") or service.get_active_model()
    try:
        service.is_online()
        return jsonify(
            {
                "status": "online",
                "host": current_app.config["OLLAMA_HOST"],
                "port": current_app.config["OLLAMA_PORT"],
                "model": current_model,
            }
        )
    except Exception:
        return jsonify(
            {
                "status": "offline",
                "host": current_app.config["OLLAMA_HOST"],
                "port": current_app.config["OLLAMA_PORT"],
                "model": current_model,
            }
        )


@api_bp.get("/models")
def models() -> Response:
    service = current_app.config["OLLAMA_SERVICE"]
    available = service.refresh_models()
    selected = session.get("selected_model") or service.get_active_model()
    if selected not in available and available:
        selected = available[0]
    return jsonify({"models": available, "selected": selected})


@api_bp.post("/models/select")
def select_model() -> Response:
    service = current_app.config["OLLAMA_SERVICE"]
    model = _get_request_value("model")
    if not model:
        return jsonify({"error": "Model is required."}), 400

    try:
        switch_result = service.switch_model(model)
    except ValueError as exc:
        return jsonify({"error": str(exc), "models": service.list_models()}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc), "models": service.list_models()}), 503

    selected = switch_result["selected"]
    session["selected_model"] = selected
    context_id = _reset_session_context(service)
    return jsonify(
        {
            "selected": selected,
            "models": service.list_models(),
            "contextId": context_id,
            "switch": switch_result,
        }
    )


@api_bp.post("/context/clear")
def clear_context() -> Response:
    service = current_app.config["OLLAMA_SERVICE"]
    context_id = _get_request_value("contextId")
    context_key = context_id or session.get("chat_context_id")
    if context_key:
        cleared = service.clear_context(context_key)
    else:
        cleared = True

    session["chat_context_id"] = service.ensure_context()
    return jsonify({"ok": True, "cleared": cleared, "contextId": session["chat_context_id"]})


@api_bp.post("/generate/stream")
def generate_stream() -> Response:
    prompt = _get_prompt()
    if not prompt:
        return jsonify({"error": "Prompt is required."}), 400

    requested_model = _get_request_value("model")
    context_id = _get_request_value("contextId")

    image_file = request.files.get("image")
    image_path = save_uploaded_file(image_file, current_app.config["UPLOAD_FOLDER"])
    image_paths = [image_path] if image_path else []
    service = current_app.config["OLLAMA_SERVICE"]
    active_model = service.get_active_model()
    selected_model = requested_model or session.get("selected_model") or active_model

    if selected_model != active_model:
        try:
            service.switch_model(selected_model)
        except ValueError as exc:
            return jsonify({"error": str(exc), "models": service.list_models()}), 400
        except RuntimeError as exc:
            return jsonify({"error": str(exc), "models": service.list_models()}), 503

        session["selected_model"] = selected_model
        context_key = _reset_session_context(service)
    else:
        session["selected_model"] = selected_model
        context_key = _session_context_id(service, context_id if context_id else None)

    @stream_with_context
    def event_stream():
        yield _sse(
            "meta",
            {
                "hasImage": bool(image_paths),
                "contextId": context_key,
                "model": selected_model or service.get_active_model(),
            },
        )
        try:
            for token in service.stream_chat(
                prompt=prompt,
                image_paths=image_paths,
                model=selected_model,
                context_id=context_key,
            ):
                yield _sse("token", {"token": token})
            yield _sse("done", {"ok": True})
        except Exception as exc:
            yield _sse("error", {"error": str(exc)})

    response = Response(event_stream(), mimetype="text/event-stream")
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Connection"] = "keep-alive"
    response.headers["X-Accel-Buffering"] = "no"
    return response
