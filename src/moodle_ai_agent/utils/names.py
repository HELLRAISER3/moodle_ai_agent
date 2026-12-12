import re

# moodle-dl keeps HTML from Moodle titles in folder names, with the angle
# brackets replaced by full-width ones, e.g. "＜span class=＂x＂＞Title＜⧸span＞".
_MARKUP = re.compile(r"＜[^＞]*＞")


def clean_moodle_name(name: str) -> str:
    return _MARKUP.sub("", name).strip()
