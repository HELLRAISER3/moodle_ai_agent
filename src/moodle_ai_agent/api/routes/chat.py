import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status

from moodle_ai_agent.api.deps import current_user_id, get_application
from moodle_ai_agent.api.routes.auth import _connect_moodle
from moodle_ai_agent.api.schemas import (
    ChatReplyResponse,
    ConversationResponse,
    ConversationSummary,
    MeResponse,
    MessageOut,
    MessageRequest,
    MoodleCredentialsRequest,
    RenameRequest,
    SourceOut,
)
from moodle_ai_agent.application.application import Application
from moodle_ai_agent.application.schemas.user import User
from moodle_ai_agent.application.conversation_service import ConversationNotFoundError
from moodle_ai_agent.application.databases import conversation_database, user_database
from moodle_ai_agent.logger import logger

router = APIRouter(tags=["chat"])


@router.get("/me", response_model=MeResponse, summary="Account status and indexing progress")
def me(
    user_id: int = Depends(current_user_id),
    application: Application = Depends(get_application),
):
    user = user_database.get_user(user_id)

    return MeResponse(
        id=user["id"],
        email=user["email"],
        moodle_url=user["moodle_url"],
        moodle_login=user["moodle_login"],
        status=user["status"],
        indexing=application.indexing_progress(user_id),
    )


@router.post(
    "/me/moodle",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Fix the Moodle address or login and connect again",
)
def reconnect_moodle(
    body: MoodleCredentialsRequest,
    background: BackgroundTasks,
    user_id: int = Depends(current_user_id),
    application: Application = Depends(get_application),
):
    user = user_database.get_user(user_id)

    # Not while a connection is in progress: two Moodle downloads of one account would collide.
    if user["status"] in ("pending", "authenticating", "syncing"):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Moodle is still connecting. Try again in a moment."
        )

    user_database.update_moodle_credentials(
        user_id, body.moodle_url, body.moodle_login, body.moodle_pass
    )
    payload = User(
        email=user["email"],
        app_password="",
        moodle_url=body.moodle_url,
        moodle_login=body.moodle_login,
        moodle_pass=body.moodle_pass,
    )
    background.add_task(_connect_moodle, application, user_id, payload)

    return {"detail": "Connecting again. Follow it with GET /me."}


@router.post(
    "/me/sync",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Check Moodle for new files now instead of waiting for the next sync",
)
def sync_now(
    user_id: int = Depends(current_user_id),
    application: Application = Depends(get_application),
):
    if not application.moodle_scheduler.run_now(user_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Moodle sync is not set up for this account yet (status must be 'active')",
        )

    return {"detail": "Sync started. Follow it with GET /me."}


@router.post(
    "/conversations",
    status_code=status.HTTP_201_CREATED,
    response_model=ConversationResponse,
)
def create_conversation(
    user_id: int = Depends(current_user_id),
    application: Application = Depends(get_application),
):
    return ConversationResponse(
        conversation_id=application.conversation_service.create_conversation(user_id)
    )


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(user_id: int = Depends(current_user_id)):
    return [
        ConversationSummary(id=c["id"], title=c["title"], updated_at=c["updated_at"])
        for c in conversation_database.list_conversations(user_id)
    ]


@router.patch("/conversations/{conversation_id}", response_model=ConversationSummary)
def rename_conversation(
    conversation_id: int,
    body: RenameRequest,
    user_id: int = Depends(current_user_id),
):
    title = " ".join(body.title.split())

    if not title or not conversation_database.rename_conversation(conversation_id, user_id, title):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")

    conversation = conversation_database.get_conversation(conversation_id, user_id)

    return ConversationSummary(
        id=conversation["id"], title=conversation["title"], updated_at=conversation["updated_at"]
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_conversation(conversation_id: int, user_id: int = Depends(current_user_id)):
    if not conversation_database.delete_conversation(conversation_id, user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")

    # An explicit empty response: a 204 must not carry a body.
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _sources(metadata: str | None) -> list[SourceOut]:
    if not metadata:
        return []

    return [SourceOut(**source) for source in json.loads(metadata).get("sources", [])]


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessageOut],
)
def list_messages(conversation_id: int, user_id: int = Depends(current_user_id)):
    if conversation_database.get_conversation(conversation_id, user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")

    return [
        MessageOut(
            role=message["role"],
            content=message["content"],
            sources=_sources(message["metadata"]),
            created_at=message["created_at"],
        )
        for message in conversation_database.get_messages(conversation_id, limit=200)
    ]


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ChatReplyResponse,
    summary="Ask a question; the answer cites the course materials it used",
)
async def send_message(
    conversation_id: int,
    body: MessageRequest,
    user_id: int = Depends(current_user_id),
    application: Application = Depends(get_application),
):
    try:
        reply = await application.conversation_service.send_message(
            user_id=user_id,
            conversation_id=conversation_id,
            content=body.content,
        )
    except ConversationNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    except ValueError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error))
    except Exception:
        logger.exception("Chat request failed for user %s", user_id)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The language model request failed. Try again."
        )

    return ChatReplyResponse(
        content=reply.content,
        sources=[
            SourceOut(label=s.label, location=s.location, score=s.score)
            for s in reply.sources
        ],
    )
