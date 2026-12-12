import os
import re
from collections import defaultdict
from pathlib import Path

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.utils.names import clean_moodle_name

MAX_NAMES_PER_SECTION = 12


def _natural_key(text: str):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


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


def _render(courses: dict, detail: int) -> str:
    lines = []

    for course in sorted(courses, key=_natural_key):
        sections = courses[course]
        lines.append(f"{course} ({sum(len(titles) for titles in sections.values())} files)")

        if detail == 0:
            continue

        for section in sorted(sections, key=_natural_key):
            titles = sorted(sections[section], key=_natural_key)
            label = section or "(course root)"

            if detail == 1:
                lines.append(f"  - {label} ({len(titles)})")
                continue

            shown = titles[:MAX_NAMES_PER_SECTION]
            more = len(titles) - len(shown)
            names = "; ".join(shown) + (f"; +{more} more" if more else "")
            lines.append(f"  - {label}: {names}")

    return "\n".join(lines)


def build_outline(user_dir: Path, max_chars: int = 5000) -> str:
    """The structure of a student's courses as compact text.

    Gives as much detail as fits: sections with file titles, else sections
    with counts, else just the courses.
    """
    courses = _scan(Path(user_dir))

    if not courses:
        return ""

    for detail in (2, 1, 0):
        outline = _render(courses, detail)

        if len(outline) <= max_chars:
            return outline

    return outline[:max_chars].rsplit("\n", 1)[0] + "\n..."


class CourseOutline:
    def __init__(self, data_root: Path | None = None, max_chars: int = 5000):
        self.data_root = Path(
            data_root or DATA_INGEST_CONFIG["moodle"]["download_dir"]
        ).resolve()
        self.max_chars = max_chars

    def for_user(self, user_id: int | str) -> str:
        return build_outline(self.data_root / str(user_id), self.max_chars)
