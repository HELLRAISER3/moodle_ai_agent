import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from moodle_ai_agent.data_ingestion.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.logger import logger

config = DATA_INGEST_CONFIG["moodle_scrapper"]


def run_moodle_dl(download_dir: Path, arguments: list[str]) -> int:
    executable = shutil.which("moodle-dl")

    if executable is None:
        executable_path = Path(sys.executable).parent / "moodle-dl.exe"

        if not executable_path.exists():
            raise RuntimeError(
                "Moodle-DL executable not found in the active Python environment."
            )

        executable = str(executable_path)

    command = [
        executable,
        "--path",
        str(download_dir),
        "--ignore-ytdl-errors",
        *arguments,
    ]

    print(f"Running: {' '.join(command)}")

    try: 
        result = subprocess.run(command, 
                                timeout= 10 * 60, 
                                check=False)
    except subprocess.TimeoutExpired:
        logger.error("Moodle-DL synchronization timed out.")

    return result.returncode

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download Moodle course content."
    )

    parser.add_argument("--config", action="store_true")
    parser.add_argument("--new-token", action="store_true")
    parser.add_argument("--sso", action="store_true")

    parser.add_argument(
        "extra",
        nargs="*",
        help="Additional Moodle-DL arguments.",
    )

    args = parser.parse_args()

    download_dir = Path(config["download_dir"]).resolve()
    download_dir.mkdir(parents=True, exist_ok=True)

    moodle_config = download_dir / "config.json"

    if args.config:
        sys.exit(run_moodle_dl(download_dir, ["--config"]))

    if args.new_token or not moodle_config.exists():
        setup_args = [
            "--new-token" if moodle_config.exists() else "--init"
        ]

        if args.sso:
            setup_args.append("--sso")
        elif config.get("moodle_username") and config.get("moodle_password"):
            setup_args.extend([
                "--username",
                config["moodle_username"],
                "--password",
                config["moodle_password"],
            ])

        print("Initializing Moodle-DL...")

        exit_code = run_moodle_dl(download_dir, setup_args)

        if exit_code != 0:
            sys.exit(exit_code)

    print("Synchronizing Moodle courses...")

    exit_code = run_moodle_dl(download_dir, args.extra)

    print(f"Moodle data directory: {download_dir}")

    sys.exit(exit_code)


if __name__ == "__main__":
    main()