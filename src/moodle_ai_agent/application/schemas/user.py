from dataclasses import dataclass

@dataclass
class User:
    email: str
    app_password: str
    moodle_url: str | None = None
    moodle_login: str | None = None
    moodle_pass: str | None = None