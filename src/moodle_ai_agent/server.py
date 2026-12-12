import os

import uvicorn


def main() -> None:
    """Run the HTTP API: http://127.0.0.1:8000/docs

    One process only: the file indexer and Moodle sync live inside it.
    """
    uvicorn.run(
        "moodle_ai_agent.api.app:create_app",
        factory=True,
        host=os.getenv("API_HOST", "127.0.0.1"),
        port=int(os.getenv("API_PORT", "8000")),
    )


if __name__ == "__main__":
    main()
