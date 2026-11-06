from getpass import getpass

from moodle_ai_agent.application.application import Application
from moodle_ai_agent.application.schemas.user import User
from moodle_ai_agent.logger import logger


def main():

    app = Application()

    try:
        app.start()

        logger.info("\n=== Moodle AI Agent: First User Registration ===\n")

        email = "lohebuchiy1488@gmail.com"
        app_password = "legenda_tsoy"

        logger.info("\n=== Moodle Credentials ===\n")

        moodle_url = "url"
        moodle_login = "login"
        moodle_pass = "pass"

        payload = User(
            email=email,
            app_password=app_password,
            moodle_login=moodle_login,
            moodle_pass=moodle_pass,
            moodle_url=moodle_url,
        )

        logger.info("\nStarting onboarding...\n")

        user_id = app.onboarding_service.onboard(payload)

        logger.info(f"\nUser successfully registered! ID: {user_id}")

        logger.info("\nApplication is running.")
        logger.info("Press ENTER to stop the application.")

        input()

    except KeyboardInterrupt:
        logger.info("\nInterrupted by user.")

    except Exception:
        logger.exception("Registration test failed.")

    finally:
        app.shutdown()


if __name__ == "__main__":
    main()