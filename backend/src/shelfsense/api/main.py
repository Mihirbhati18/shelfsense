"""ASGI entry point: ``uvicorn shelfsense.api.main:app``."""

from .app import create_app

app = create_app()
