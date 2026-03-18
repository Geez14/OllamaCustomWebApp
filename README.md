# Ollama Stream Studio

A Flask-based web application for streaming responses from an Ollama model with optional image input, live markdown rendering, model switching, and per-session chat context management.

## Overview

This application provides a browser UI for interacting with a remote or local Ollama server. It supports:

- Real-time token streaming from Ollama to the browser
- Optional image upload for vision-capable models
- Safe model switching with unload-before-switch behavior
- Session-scoped chat context
- Live model discovery from the Ollama server
- Markdown-rendered responses in the frontend
- Backend tests with a mocked Ollama service

## Features

- Streaming responses over `text/event-stream`
- Modern single-page frontend using vanilla JavaScript
- Session-managed model selection and chat context
- Safe model switching with RAM purge polling
- Image upload persistence in the `uploads/` folder
- Markdown rendering with sanitization via `marked` and `DOMPurify`
- Pytest coverage for API behavior and switching logic

## Tech Stack

- Python 3
- Flask
- Ollama Python client
- python-dotenv
- Vanilla JavaScript
- CSS
- pytest

## Project Structure

```text
.
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── api.py
│   │   └── web.py
│   ├── services/
│   │   └── ollama_service.py
│   └── utils/
│       └── upload.py
├── static/
│   ├── css/
│   │   └── styles.css
│   └── js/
│       └── app.js
├── templates/
│   └── index.html
├── tests/
│   └── test_api.py
├── .env
├── .env.example
├── main.py
├── Modelfile
└── requirements.txt
```

## Configuration

The app reads its configuration from `.env`.

### Environment Variables

| Variable | Description | Example |
|---|---|---|
| `FLASK_HOST` | Flask bind host | `0.0.0.0` |
| `FLASK_PORT` | Flask port | `5000` |
| `FLASK_DEBUG` | Debug mode | `true` |
| `SECRET_KEY` | Flask session secret | `replace-with-a-secure-random-string` |
| `OLLAMA_HOST` | Ollama server IP or host | `192.168.45.143` |
| `OLLAMA_PORT` | Ollama API port | `11434` |
| `OLLAMA_MODEL` | Initial model selected at startup | `gemma3:4b` |
| `UPLOAD_FOLDER` | Folder for uploaded images | `uploads` |
| `TEMPLATE_FOLDER` | Flask template folder | `templates` |
| `STATIC_FOLDER` | Flask static folder | `static` |

## Installation

1. Create and activate a virtual environment.
2. Install dependencies.
3. Update `.env` to point to your Ollama server.
4. Start the Flask app.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python .\main.py
```

## Running Tests

```powershell
python -m pytest -q
```

## HTTP API

### `GET /`
Returns the main web UI.

### `GET /api/status`
Checks whether the Ollama server is reachable and returns the selected model.

Response:

```json
{
  "status": "online",
  "host": "192.168.45.143",
  "port": 11434,
  "model": "gemma3:4b"
}
```

### `GET /api/models`
Fetches the list of models from Ollama and returns the currently selected model for the session.

### `POST /api/models/select`
Switches to a new model.

Behavior:

- Validates the requested model against the live Ollama model list
- Checks whether the currently active model process exists
- If a process exists, sends an unload request with `keep_alive=0`
- Polls Ollama until the old model disappears from the process list
- Resets the session chat context after a successful switch

Response includes switch metadata:

```json
{
  "selected": "gemma3:4b",
  "models": ["gemma3:1b", "gemma3:4b"],
  "contextId": "...",
  "switch": {
    "previous": "gemma3:1b",
    "selected": "gemma3:4b",
    "checkAvailable": true,
    "activeProcessFound": true,
    "stopIssued": true,
    "purged": true,
    "message": "Purged 'gemma3:1b' from RAM before switching."
  }
}
```

### `POST /api/context/clear`
Clears the current chat context and starts a new one.

### `POST /api/generate/stream`
Streams model output as Server-Sent Events.

Form fields:

- `prompt`: required user prompt
- `model`: optional selected model
- `contextId`: optional chat context id
- `image`: optional uploaded image file

SSE events:

- `meta`: stream metadata, selected model, context id, image flag
- `token`: streamed token chunk
- `done`: stream completed
- `error`: stream failed

## Architecture

### Backend Modules

- `main.py`: entrypoint that boots the Flask app
- `app/__init__.py`: application factory and service registration
- `app/config.py`: environment loading and path resolution
- `app/routes/web.py`: HTML route for the frontend
- `app/routes/api.py`: status, models, context, and streaming endpoints
- `app/services/ollama_service.py`: Ollama client wrapper, model switching, context state, and streaming
- `app/utils/upload.py`: upload filename sanitization and persistence

### Frontend Modules

- `templates/index.html`: root page and static asset loading
- `static/js/app.js`: UI event handlers, SSE consumption, model switching, markdown rendering, and control state management
- `static/css/styles.css`: layout, button states, markdown styling, and responsive rules

## Dataflow

### High-Level Dataflow

```mermaid
flowchart LR
    Browser[Browser UI] -->|HTTP GET| Flask[Flask App]
    Browser -->|POST /api/models/select| Flask
    Browser -->|POST /api/generate/stream| Flask
    Flask -->|ollama.list / ollama.ps / ollama.chat / ollama.generate| Ollama[Ollama Server]
    Flask -->|SSE token stream| Browser
    Browser -->|Render markdown| UI[Response Panel]
```

### Stream Request Dataflow

```mermaid
sequenceDiagram
    participant U as User
    participant B as Browser
    participant F as Flask API
    participant S as OllamaService
    participant O as Ollama Server

    U->>B: Submit prompt and optional image
    B->>F: POST /api/generate/stream
    F->>S: Resolve active model and session context
    S->>O: chat(stream=True)
    O-->>S: Token chunks
    S-->>F: Yield tokens
    F-->>B: SSE token events
    B->>B: Buffer output and render markdown
```

## Technical Flow Control

### 1. App Startup

1. `main.py` calls `create_app()`.
2. `app/config.py` loads `.env` values.
3. The Flask app is initialized with template and static folders.
4. `OllamaService` is created using the configured Ollama host, port, and startup model.
5. Blueprints are registered.

### 2. Initial Frontend Load

1. Browser requests `/`.
2. Flask returns `templates/index.html`.
3. Frontend loads CSS and JavaScript.
4. Frontend requests `/api/models` and `/api/status`.
5. UI shows the current model and server state.

### 3. Model Refresh Flow

1. User clicks `Refresh Models`.
2. Frontend calls `GET /api/models`.
3. Backend queries `ollama.list()`.
4. Response updates the dropdown with the live model list.

### 4. Model Switch Flow

1. User changes the selected model.
2. Frontend locks model-related controls.
3. Browser sends `POST /api/models/select`.
4. Backend validates the model against the live Ollama list.
5. `OllamaService.switch_model()` checks `ollama.ps()`.
6. If the active model is running, backend sends `generate(..., keep_alive=0)` to unload it.
7. Backend polls `ollama.ps()` until the previous model is no longer present or a timeout occurs.
8. Backend updates the selected model and resets the session chat context.
9. Frontend receives the new context id and unlocks the UI.

### 5. Streaming Flow

1. User submits the prompt.
2. Frontend disables Start Stream, Refresh Models, Clear Context, Clear Image, prompt input, image input, and model selector.
3. Browser posts `multipart/form-data` to `/api/generate/stream`.
4. Backend optionally stores the uploaded image in `uploads/`.
5. Backend resolves the selected model and session context.
6. Backend starts an SSE response.
7. `OllamaService.stream_chat()` forwards the prompt and optional image path to Ollama.
8. Each token is sent to the browser as an SSE `token` event.
9. Frontend appends raw text, schedules markdown rendering, sanitizes HTML, and updates the response panel.
10. On completion or failure, the frontend unlocks the controls.

### 6. Context Clear Flow

1. User clicks `Clear Context`.
2. Frontend calls `POST /api/context/clear`.
3. Backend clears the current in-memory session context.
4. Backend creates a new context id and returns it.
5. Frontend resets the output panel and uses the new context for future prompts.

## Session and State Model

The application keeps state in two places:

- Flask session cookie stores the selected model and current chat context id
- `OllamaService` stores in-memory message history per context id

This means:

- Context persists only while the Flask process is running
- Restarting the Flask app clears in-memory chat history
- Uploaded files remain on disk until removed manually

## Frontend Rendering Notes

The response panel uses:

- `marked` to convert markdown to HTML
- `DOMPurify` to sanitize rendered HTML
- `requestAnimationFrame` to avoid re-rendering on every single token synchronously

## Testing Strategy

The backend test suite uses a fake Ollama service to validate:

- status reporting
- model listing
- safe model switching
- stop-skip behavior when process checks are unavailable
- context reset behavior
- streaming success and failure cases
- image upload handling

## Known Constraints

- Chat history is stored in memory and is not persistent
- Uploaded files are not automatically cleaned up
- Markdown rendering libraries are loaded from a CDN
- The frontend does not currently include syntax highlighting for fenced code blocks

## GitHub Summary

This project is suitable for a lightweight self-hosted AI UI where Flask handles session state and transport while Ollama performs model inference on a local or remote server.
