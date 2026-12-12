from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from moodle_ai_agent.application.application import Application
from moodle_ai_agent.application.databases import user_database

bearer_scheme = HTTPBearer(auto_error=False, description="Token from POST /auth/login")


def get_application(request: Request) -> Application:
    return request.app.state.application


def current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> int:
    user_id = (
        user_database.get_session_user_id(credentials.credentials)
        if credentials is not None
        else None
    )

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user_id
