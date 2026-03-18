import os
from pathlib import Path
from typing import Any, Dict, Optional

from dotenv import load_dotenv


def _to_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_path(root: Path, path_value: str) -> str:
    candidate = Path(path_value)
    if candidate.is_absolute():
        return str(candidate)
    return str((root / candidate).resolve())
def load_settings(overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    load_dotenv()
    project_root = Path(__file__).resolve().parent.parent

    settings: Dict[str, Any] = {
        "FLASK_HOST": os.getenv("FLASK_HOST", "127.0.0.1"),
        "FLASK_PORT": int(os.getenv("FLASK_PORT", "5000")),
        "FLASK_DEBUG": _to_bool(os.getenv("FLASK_DEBUG", "false")),
        "SECRET_KEY": os.getenv("SECRET_KEY", "dev-secret-change-me"),
        "OLLAMA_HOST": os.getenv("OLLAMA_HOST", "127.0.0.1"),
        "OLLAMA_PORT": int(os.getenv("OLLAMA_PORT", "11434")),
        "OLLAMA_MODEL": os.getenv("OLLAMA_MODEL", "gemma3:4b"),
        "UPLOAD_FOLDER": _resolve_path(project_root, os.getenv("UPLOAD_FOLDER", "uploads")),
        "TEMPLATE_FOLDER": _resolve_path(project_root, os.getenv("TEMPLATE_FOLDER", "templates")),
        "STATIC_FOLDER": _resolve_path(project_root, os.getenv("STATIC_FOLDER", "static")),
    }

    if overrides:
        settings.update(overrides)

    return settings
