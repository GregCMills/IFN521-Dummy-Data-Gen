from __future__ import annotations

from dotenv import load_dotenv
from nicegui import app, ui


def run_web(host: str = "0.0.0.0", port: int = 8080) -> None:
    load_dotenv()

    app.add_static_files('/lib', str(__import__('pathlib').Path(__file__).parent / 'static'))

    import src.web.pages.dashboard  # noqa: F401
    import src.web.pages.login  # noqa: F401

    ui.run(
        host=host,
        port=port,
        title="Survey Data Generator",
        reload=False,
        show=False,
        storage_secret="ifn526-survey-generator-secret",
        dark=True,
    )
