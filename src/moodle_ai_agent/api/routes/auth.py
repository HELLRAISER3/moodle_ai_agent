import hmac

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from moodle_ai_agent.api.deps import get_application
from moodle_ai_agent.api.schemas import (
    AuthConfig,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)
from moodle_ai_agent.application.application import Application
from moodle_ai_agent.application.databases import user_database
from moodle_ai_agent.application.schemas.user import User
from moodle_ai_agent.enviroment_config import INVITE_CODE
from moodle_ai_agent.logger import logger

router = APIRouter(prefix="/auth", tags=["auth"])


def _connect_moodle(application: Application, user_id: int, payload: User) -> None:
    try:
        application.onboarding_service.run(user_id, payload)
    except Exception:
        # Already logged, and the failure is visible as the user's status.
        logger.warning("Onboarding of user %s did not complete.", user_id)


@router.get("/config", response_model=AuthConfig, summary="What the sign-up form must ask for")
def auth_config():
    return AuthConfig(invite_required=bool(INVITE_CODE))


@router.post(
    "/register",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=RegisterResponse,
    summary="Create an account and start downloading the Moodle files",
)
def register(
    body: RegisterRequest,
    background: BackgroundTasks,
    application: Application = Depends(get_application),
):
    if INVITE_CODE and not hmac.compare_digest(
        (body.invite_code or "").encode("utf-8"), INVITE_CODE.encode("utf-8")
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "A valid invite code is required")

    payload = User(
        email=body.email,
        app_password=body.app_password,
        moodle_url=body.moodle_url,
        moodle_login=body.moodle_login,
        moodle_pass=body.moodle_pass,
    )

    try:
        user_id = application.onboarding_service.register(payload)
    except ValueError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")

    # Connecting to Moodle and the first download take minutes, so they run in
    # the background; follow them with GET /me.
    background.add_task(_connect_moodle, application, user_id, payload)

    return RegisterResponse(
        user_id=user_id,
        status="pending",
        detail="Account created. Log in, then follow progress with GET /me.",
    )


@router.post("/login", response_model=TokenResponse, summary="Get an access token")
def login(body: LoginRequest):
    user_id = user_database.verify_login(body.email, body.app_password)

    if user_id is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return TokenResponse(token=user_database.create_session(user_id))
