from pydantic import BaseModel, Field, field_validator


def _check_moodle_url(value: str) -> str:
    value = value.strip()

    if not value.lower().startswith(("http://", "https://")):
        raise ValueError("Moodle URL must start with http:// or https://")

    return value


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    app_password: str = Field(min_length=8, max_length=128)
    moodle_url: str = Field(description="e.g. https://moodle.university.edu")
    moodle_login: str = Field(min_length=1, max_length=200)
    moodle_pass: str = Field(min_length=1, max_length=200)
    invite_code: str | None = Field(
        default=None,
        description="Required when the server was started with INVITE_CODE.",
    )

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        if "@" not in value.strip().strip("@"):
            raise ValueError("Not a valid email address")

        return value.strip()

    @field_validator("moodle_url")
    @classmethod
    def _moodle_url(cls, value: str) -> str:
        return _check_moodle_url(value)


class RegisterResponse(BaseModel):
    user_id: int
    status: str
    detail: str


class LoginRequest(BaseModel):
    email: str
    app_password: str


class TokenResponse(BaseModel):
    token: str
    token_type: str = "bearer"


class IndexingProgress(BaseModel):
    total: int
    completed: int
    failed: int
    remaining: int


class MeResponse(BaseModel):
    id: int
    email: str
    moodle_url: str
    moodle_login: str
    # pending -> authenticating -> syncing -> active (or action_required / error)
    status: str
    indexing: IndexingProgress


class MoodleCredentialsRequest(BaseModel):
    moodle_url: str = Field(description="e.g. https://moodle.university.edu")
    moodle_login: str = Field(min_length=1, max_length=200)
    moodle_pass: str = Field(min_length=1, max_length=200)

    @field_validator("moodle_url")
    @classmethod
    def _moodle_url(cls, value: str) -> str:
        return _check_moodle_url(value)


class AuthConfig(BaseModel):
    invite_required: bool


class ConversationSummary(BaseModel):
    id: int
    title: str
    # UTC, "YYYY-MM-DD HH:MM:SS"
    updated_at: str


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class ConversationResponse(BaseModel):
    conversation_id: int


class MessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class SourceOut(BaseModel):
    label: str
    location: str
    score: float


class ChatReplyResponse(BaseModel):
    content: str
    sources: list[SourceOut]


class MessageOut(BaseModel):
    role: str
    content: str
    sources: list[SourceOut] = []
    created_at: str


class DeadlineOut(BaseModel):
    id: int
    title: str
    course: str
    kind: str
    due_ts: int
    url: str | None = None
    done: bool
    dismissed: bool


class TimelineResponse(BaseModel):
    items: list[DeadlineOut]
    synced_at: int | None


class DismissRequest(BaseModel):
    dismissed: bool


class UpdateOut(BaseModel):
    id: int
    kind: str
    title: str
    body: str
    url: str | None = None
    created_ts: int
    read: bool


class UpdatesResponse(BaseModel):
    items: list[UpdateOut]
    unread: int
