import json

from fastapi import APIRouter, Depends, HTTPException, status

from moodle_ai_agent.api.deps import current_user_id, get_application
from moodle_ai_agent.api.schemas import (
    ChatReplyResponse,
    ConversationResponse,
    MeResponse,
    MessageOut,
    MessageRequest,
    SourceOut,
)
from moodle_ai_agent.application.application import Application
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
        status=user["status"],
        indexing=application.indexing_progress(user_id),
    )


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
