"""Runs moodle-dl with the RAG download policy applied.

Usage is identical to the `moodle-dl` command:
    python -m moodle_ai_agent.moodle.moodle_dl_runner --path <dir> [moodle-dl options]

moodle-dl can only blacklist extensions and cap single files, so the whitelist
and the per-course budget are applied to the state it fetched, right before it
starts downloading.
"""

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.moodle.download_policy import DownloadPolicy, apply_policy


def install_download_policy(service_class, policy: DownloadPolicy) -> None:
    original_fetch_state = service_class.fetch_state

    async def fetch_state(self, database):
        changes = await original_fetch_state(self, database)

        return apply_policy(policy, changes, database.get_stored_files())

    service_class.fetch_state = fetch_state


def main() -> None:
    from moodle_dl.main import main as moodle_dl_main
    from moodle_dl.moodle.moodle_service import MoodleService

    install_download_policy(
        MoodleService,
        DownloadPolicy.from_config(DATA_INGEST_CONFIG, DATA_PREP_CONFIG),
    )

    moodle_dl_main()


if __name__ == "__main__":
    main()
