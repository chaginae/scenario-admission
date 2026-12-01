from __future__ import annotations

import uvicorn

from scenario_admission.app import create_app
from scenario_admission.config import load_settings


def main() -> None:
    settings = load_settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level=settings.log_level.lower())
