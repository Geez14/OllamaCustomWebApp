import os
from typing import Any

from flask import Flask

from app.config import load_settings
from app.routes import register_blueprints
from app.services.ollama_service import OllamaService


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    settings = load_settings(test_config)

    app = Flask(
        __name__,
        template_folder=settings["TEMPLATE_FOLDER"],
        static_folder=settings["STATIC_FOLDER"],
    )
    app.config.update(settings)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    if app.config.get("OLLAMA_SERVICE") is None:
        app.config["OLLAMA_SERVICE"] = OllamaService(
            host=app.config["OLLAMA_HOST"],
            port=app.config["OLLAMA_PORT"],
            model=app.config["OLLAMA_MODEL"],
        )

    register_blueprints(app)
    return app
