import time

from fastapi import APIRouter, Depends, HTTPException, Response, status

from moodle_ai_agent.api.deps import current_user_id
from moodle_ai_agent.api.schemas import (
    DeadlineOut,
    DismissRequest,
    TimelineResponse,
    UpdateOut,
    UpdatesResponse,
)
from moodle_ai_agent.application.databases import timeline_database

router = APIRouter(tags=["timeline"])

DONE_VISIBLE_DAYS = 7


@router.get(
    "/me/timeline",
    response_model=TimelineResponse,
    summary="Deadlines from Moodle, soonest first",
)
def timeline(user_id: int = Depends(current_user_id)):
    since = int(time.time()) - DONE_VISIBLE_DAYS * 86400

    return TimelineResponse(
        items=[
            DeadlineOut(
                id=row["id"],
                title=row["title"],
                course=row["course"],
                kind=row["kind"],
                due_ts=row["due_ts"],
                url=row["url"],
                done=row["status"] == "done",
                dismissed=bool(row["dismissed"]),
            )
            for row in timeline_database.list_deadlines(user_id, since)
        ],
        synced_at=timeline_database.synced_at(user_id),
    )


@router.patch(
    "/me/timeline/{deadline_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Hide a deadline from the timeline, or bring it back",
)
def dismiss_deadline(
    deadline_id: int,
    body: DismissRequest,
    user_id: int = Depends(current_user_id),
):
    if not timeline_database.set_dismissed(user_id, deadline_id, body.dismissed):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Deadline not found")

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me/updates", response_model=UpdatesResponse, summary="What changed in Moodle")
def updates(user_id: int = Depends(current_user_id)):
    return UpdatesResponse(
        items=[
            UpdateOut(
                id=row["id"],
                kind=row["kind"],
                title=row["title"],
                body=row["body"],
                url=row["url"],
                created_ts=row["created_ts"],
                read=bool(row["read"]),
            )
            for row in timeline_database.list_updates(user_id)
        ],
        unread=timeline_database.unread_updates(user_id),
    )


@router.post(
    "/me/updates/read",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Mark all updates as read",
)
def read_updates(user_id: int = Depends(current_user_id)):
    timeline_database.mark_updates_read(user_id)

    return Response(status_code=status.HTTP_204_NO_CONTENT)
