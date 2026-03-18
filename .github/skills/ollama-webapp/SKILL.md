---
name: ollama-webapp
description: 'Build, refactor, and harden Flask + Ollama streaming web apps with modern frontend UX, safe model switching, session context control, client-side history export, backend tests, and project documentation. Use when working on Ollama chat/vision apps, SSE token streaming, model management, or UI-state correctness.'
argument-hint: 'What outcome do you want for the Ollama web app? (feature, bugfix, refactor, review, docs)'
user-invocable: true
disable-model-invocation: false
---

# Ollama Webapp Engineering

## What This Skill Produces

A complete, production-lean implementation cycle for Ollama-powered Flask web apps:

- modular backend architecture
- token streaming over SSE
- safe model discovery and switching
- session chat-context lifecycle
- robust frontend control-state logic
- client-side prompt/response JSON history handling
- backend tests and final review
- GitHub-ready documentation

## When to Use

Use this skill when a user asks to:

- build or refactor an Ollama + Flask web UI
- add/repair streaming token output
- add model selection, unloading, or process-safe switching
- fix context reset/chat-memory behavior
- modernize UI while preserving behavior
- add tests for backend routes/services
- create final architecture/dataflow docs

## Inputs You Need

- current repo structure and key files
- Ollama connectivity details (host/port/model)
- expected UX behavior (buttons, locking, scrolling, rendering)
- test constraints (pytest, lightweight only)
- documentation scope (quick readme vs detailed technical flow)

## Workflow

### 1. Discover Current State

1. Read backend entrypoint, config, routes, services, frontend template/script/style, and tests.
2. Identify coupling points:
- route to service contracts
- streaming data path
- frontend event/state graph
3. Identify duplicated logic and inconsistent state transitions.

Completion check:
- You can explain end-to-end request flow from UI action to Ollama call and response rendering.

### 2. Enforce Backend Boundaries

1. Keep routes responsible for HTTP/session concerns.
2. Keep service responsible for Ollama interactions and model/runtime logic.
3. Keep utilities for isolated concerns (uploads/path helpers).

Decision point:
- If route contains business logic loops/retry logic, move to service.

Completion check:
- Route handlers are thin and service methods are reusable/testable.

### 3. Implement Streaming Correctly

1. Use SSE (`text/event-stream`) with explicit event types.
2. Emit `meta`, `token`, `done`, and `error` events.
3. Ensure streaming response headers prevent buffering.
4. Frontend consumes stream incrementally and updates output progressively.

Completion check:
- User sees token-by-token updates without waiting for full completion.

### 4. Model Discovery and Safe Switching

1. Discover models from live Ollama API (`list`).
2. On model switch:
- verify target model exists when list is available
- check running process list (`ps`)
- issue unload only if active process exists
- poll until previous model is purged from RAM (or timeout)
3. Return structured switch metadata to frontend.

Decision branches:
- Process check unavailable: skip stop safely and report reason.
- Purge timeout: return actionable error (do not silently continue).

Completion check:
- Switching never triggers secondary stop errors when no process exists.

### 5. Session Context Control

1. Maintain per-session context id.
2. Clear context explicitly via endpoint.
3. Reset context when model changes.
4. In streaming route, apply model change before selecting/creating context to avoid cross-model history bleed.

Completion check:
- New model requests start with fresh context unless explicitly overridden.

### 6. Frontend State and UX Reliability

1. Centralize UI lock state for streaming/switching.
2. During active stream disable at least:
- Start Stream
- Refresh Models
- Clear Context
- Clear Image
3. Keep Stop enabled only while streaming.
4. Keep output panel scrollable with fixed/max container sizing.

Completion check:
- No conflicting button states during async operations.

### 7. Response Rendering and Client Storage

1. Render streamed output as markdown.
2. Sanitize rendered HTML.
3. Save prompt/response entries on client as JSON (no image payload).
4. Provide explicit history export action (download JSON).

Completion check:
- History export includes text-only prompt/response records with metadata and timestamps.

### 8. Testing and Regression Protection

1. Add/maintain backend tests for:
- status
- models listing/switching
- switch edge cases (skip stop / purge behavior)
- context reset on clear and model change
- stream success and error events
- optional image upload path
2. Run tests after edits.

Completion check:
- Test suite passes and includes new behavior coverage.

### 9. Final Review and Documentation

1. Perform review with bug-risk focus first.
2. Fix critical/medium issues before documenting.
3. Update README with:
- architecture
- API contracts
- setup/run/test
- technical dataflow and control flow
- known constraints

Completion check:
- README is sufficient for a new contributor to run and extend the app.

## Quality Criteria

- No duplicated or contradictory state logic across route/service/frontend.
- Model list mirrors Ollama server truth when reachable.
- Model switch path is memory-safe and explicit about branch outcomes.
- Streaming UI remains responsive and non-blocking.
- Long responses scroll inside output card, not page growth.
- Frontend storage excludes image binary data.
- Tests pass after every substantial change.

## Example Prompts

- "Use ollama-webapp skill to add retry/backoff for status polling and update tests."
- "Use ollama-webapp skill to refactor SSE parsing and improve stream error UX."
- "Use ollama-webapp skill to add context timeline viewer from client history JSON."
- "Use ollama-webapp skill to perform final review and refresh README dataflow."
