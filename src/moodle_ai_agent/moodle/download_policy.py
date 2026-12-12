"""Decides which Moodle files are worth downloading for the RAG index.

Pure functions over moodle-dl `File` objects (duck-typed), so the policy can be
tested without moodle-dl. Uses stdlib logging because it runs inside the
moodle-dl subprocess, which configures the root logger itself.
"""

import logging
from dataclasses import dataclass

MB = 1024 * 1024

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DownloadPolicy:
    allowed_extensions: frozenset[str]
    max_file_bytes: int
    max_course_bytes: int

    @classmethod
    def from_config(cls, ingest_config: dict, prep_config: dict) -> "DownloadPolicy":
        limits = ingest_config["download"]

        return cls(
            allowed_extensions=frozenset(
                extension.lower() for extension in prep_config["supported_extensions"]
            ),
            max_file_bytes=int(limits["max_file_mb"] * MB),
            max_course_bytes=int(limits["max_course_mb"] * MB),
        )

    def extension_of(self, file) -> str:
        # Moodle "page" content has no file name extension (or a dotted title
        # such as "Lecture 4.1. England"); moodle-dl saves it as .html.
        if getattr(file, "content_type", None) == "html":
            return ".html"

        name = (file.content_filename or "").partition("?")[0]
        _, dot, extension = name.rpartition(".")

        return f".{extension.lower()}" if dot else ""

    def has_allowed_extension(self, file) -> bool:
        return self.extension_of(file) in self.allowed_extensions


def select_files(policy: DownloadPolicy, files: list, used_bytes: int = 0) -> list:
    """Files to download for one course, in their original order.

    Deleted/moved entries cost nothing and are always kept so moodle-dl can
    keep its state in sync. Other files must have a supported extension and be
    within the per-file cap. The rest are taken smallest first while they fit
    into what is left of the course budget (`used_bytes` is already spent).
    """
    kept_as_is = {id(f) for f in files if f.deleted or f.moved}

    candidates = [
        f
        for f in files
        if id(f) not in kept_as_is
        and policy.has_allowed_extension(f)
        and f.content_filesize <= policy.max_file_bytes
    ]

    chosen = set(kept_as_is)
    spent = used_bytes

    for file in sorted(candidates, key=lambda f: f.content_filesize):
        if spent + file.content_filesize > policy.max_course_bytes:
            break

        chosen.add(id(file))
        spent += file.content_filesize

    return [f for f in files if id(f) in chosen]


def downloaded_bytes_per_course(policy: DownloadPolicy, stored_courses: list) -> dict:
    """Bytes of already downloaded, supported files per course id. Files that
    are not indexable (old videos etc.) do not count against the budget."""
    return {
        course.id: sum(
            f.content_filesize
            for f in course.files
            if policy.has_allowed_extension(f)
        )
        for course in stored_courses
    }


def apply_policy(policy: DownloadPolicy, changes: list, stored_courses: list) -> list:
    """Filter moodle-dl's changed courses down to what should be downloaded."""
    used = downloaded_bytes_per_course(policy, stored_courses)
    result = []

    for course in changes:
        selected = select_files(policy, course.files, used.get(course.id, 0))
        skipped = len(course.files) - len(selected)

        if skipped:
            log.info(
                "Course %s: skipping %s of %s files (unsupported type or over the size budget)",
                course.fullname,
                skipped,
                len(course.files),
            )

        course.files = selected

        if selected:
            result.append(course)

    return result
