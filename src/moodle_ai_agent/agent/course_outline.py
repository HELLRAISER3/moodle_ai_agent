import os
import re
from collections import defaultdict
from pathlib import Path

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.utils.names import clean_moodle_name

MAX_NAMES_PER_SECTION = 30
STEM_LENGTH = 5


def _natural_key(text: str):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def _stems(text: str) -> set[str]:
    """Word beginnings, so "історії" in a question matches the course "Історія"."""
    return {word[:STEM_LENGTH] for word in re.findall(r"[^\W\d_]{4,}", text.lower())}


def _scan(user_dir: Path) -> dict[str, dict[str, list[str]]]:
    """course -> section -> file titles, from the user's downloaded files."""
    supported = {extension.lower() for extension in DATA_PREP_CONFIG["supported_extensions"]}
    courses: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))

    for directory, _, filenames in os.walk(user_dir):
        for filename in filenames:
            stem, extension = os.path.splitext(filename)

            if extension.lower() not in supported:
                continue

            parts = Path(directory, filename).relative_to(user_dir).parts

            if len(parts) < 2:
                continue

            course = clean_moodle_name(parts[0])
            section = clean_moodle_name(parts[1]) if len(parts) > 2 else ""
            title = clean_moodle_name(stem)

            if title not in courses[course][section]:
                courses[course][section].append(title)

    return courses


def _render(courses: dict, details: dict[str, int]) -> str:
    """detail 0: course names, 1: plus sections, 2: plus file titles."""
    lines = []

    for course in sorted(courses, key=_natural_key):
        sections = courses[course]
        lines.append(f"{course} ({sum(len(titles) for titles in sections.values())} files)")

        if details[course] == 0:
            continue

        for section in sorted(sections, key=_natural_key):
            titles = sorted(sections[section], key=_natural_key)
            label = section or "(course root)"

            if details[course] == 1:
                lines.append(f"  - {label} ({len(titles)})")
                continue

            shown = titles[:MAX_NAMES_PER_SECTION]
            more = len(titles) - len(shown)
            names = "; ".join(shown) + (f"; +{more} more" if more else "")
            lines.append(f"  - {label}: {names}")

    return "\n".join(lines)


def build_outline(user_dir: Path, max_chars: int = 12000, query: str = "") -> str:
    """The structure of a student's courses as compact text.

    Courses the question is about (by name) get every file title; the others
    are summarized. Detail is reduced step by step until it fits max_chars.
    """
    courses = _scan(Path(user_dir))

    if not courses:
        return ""

    wanted = _stems(query)
    overlaps = {course: len(_stems(course) & wanted) for course in courses}
    best = max(overlaps.values())
    # Only the courses that share the most words with the question: "history
    # of state and law" must not also select "Theory of state and law".
    matched = {course for course, overlap in overlaps.items() if overlap == best} if best else set()

    if matched:
        plans = [(2, 1), (2, 0), (1, 0), (0, 0)]
    else:
        plans = [(2, 2), (1, 1), (0, 0)]

    for matched_detail, other_detail in plans:
        details = {
            course: matched_detail if course in matched else other_detail
            for course in courses
        }
        outline = _render(courses, details)

        if len(outline) <= max_chars:
            return outline

    return outline[:max_chars].rsplit("\n", 1)[0] + "\n..."


class CourseOutline:
    def __init__(self, data_root: Path | None = None, max_chars: int = 12000):
        self.data_root = Path(
            data_root or DATA_INGEST_CONFIG["moodle"]["download_dir"]
        ).resolve()
        self.max_chars = max_chars

    def for_user(self, user_id: int | str, query: str = "") -> str:
        return build_outline(self.data_root / str(user_id), self.max_chars, query)
