import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from moodle_ai_agent.api.routes import auth, chat, timeline
from moodle_ai_agent.application.application import Application


def create_app(application: Application | None = None) -> FastAPI:
    """The HTTP API. Pass an application in tests; otherwise one is started
    (and stopped) together with the server."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        owned = application is None
        app.state.application = application or Application()

        if owned:
            # Blocking: waits for Qdrant and queues the files already on disk.
            await asyncio.to_thread(app.state.application.start)

        try:
            yield
        finally:
            if owned:
                await asyncio.to_thread(app.state.application.shutdown)

    app = FastAPI(
        title="Moodle AI Agent",
        description="Register with Moodle credentials, wait for the files to be "
        "indexed (GET /me), then ask questions about your courses.",
        lifespan=lifespan,
    )
    app.include_router(auth.router)
    app.include_router(chat.router)
    app.include_router(timeline.router)

    @app.get("/health", tags=["system"])
    def health():
        return {"status": "ok"}

    return app
