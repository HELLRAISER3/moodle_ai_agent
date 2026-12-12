import asyncio
from getpass import getpass

from moodle_ai_agent.application.application import Application
from moodle_ai_agent.application.databases import user_database
from moodle_ai_agent.application.schemas.user import User
from moodle_ai_agent.logger import logger

EXIT_COMMANDS = {"exit", "quit"}


def onboard_new_user(app: Application) -> int:
    payload = User(
        email=input("Email: ").strip(),
        app_password=getpass("App password: "),
        moodle_url=input("Moodle URL: ").strip(),
        moodle_login=input("Moodle login: ").strip(),
        moodle_pass=getpass("Moodle password: "),
    )

    user_id = app.onboarding_service.onboard(payload)
    print(f"User registered with id {user_id}.")

    return user_id


def choose_user(app: Application) -> int:
    users = user_database.get_active_users()

    print("\nActive users:")
    for user in users:
        print(f"  {user['id']}: {user['email']}")

    known_ids = {user["id"] for user in users}

    while True:
        choice = input("User id (or 'n' to register a new user): ").strip().lower()

        if choice == "n":
            return onboard_new_user(app)

        if choice.isdigit() and int(choice) in known_ids:
            return int(choice)

        print("Unknown user.")


def indexing_status(app: Application, user_id: int) -> str:
    progress = app.indexing_progress(user_id)

    if not progress["remaining"]:
        return ""

    ready = progress["completed"] + progress["failed"]

    return f"[Indexing course files: {ready}/{progress['total']} done, answers may be incomplete]"


def chat(app: Application, user_id: int) -> None:
    conversation_id = app.conversation_service.create_conversation(user_id)

    print("\nAsk about your course materials. Type 'exit' to quit.")

    # One loop for the whole session: the async LLM client is bound to it.
    loop = asyncio.new_event_loop()

    try:
        while True:
            status = indexing_status(app, user_id)

            if status:
                print(f"\n{status}")

            question = input("\nYou: ").strip()

            if question.lower() in EXIT_COMMANDS:
                break

            if not question:
                continue

            try:
                reply = loop.run_until_complete(
                    app.conversation_service.send_message(
                        user_id=user_id,
                        conversation_id=conversation_id,
                        content=question,
                    )
                )
            except Exception:
                logger.exception("Failed to get a reply.")
                continue

            print(f"\nAssistant: {reply.content}")

            if reply.sources:
                print("\nSources:")
                for index, source in enumerate(reply.sources, start=1):
                    location = f" ({source.location})" if source.location else ""
                    print(f"  [{index}] {source.label}{location}")
    finally:
        loop.close()


def main():
    app = Application()

    try:
        app.start()

        user_id = choose_user(app)
        chat(app, user_id)

    except (KeyboardInterrupt, EOFError):
        logger.info("Interrupted by user.")

    except Exception:
        logger.exception("Application failed.")

    finally:
        app.shutdown()


if __name__ == "__main__":
    main()
