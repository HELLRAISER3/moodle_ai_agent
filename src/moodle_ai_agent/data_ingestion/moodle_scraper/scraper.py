import argparse
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from moodle_ai_agent.data_ingestion.config.config import DATA_INGEST_CONFIG as config
except ImportError: 
    config = None


def cfg(name, default=None):
    return getattr(config["moodle_scrapper"], name, default)


def find_moodle_dl():
    """Locate the moodle-dl executable (PATH first, then this Python's Scripts/bin)."""
    exe = shutil.which("moodle-dl")
    if exe:
        return [exe]
    for name in ("moodle-dl.exe", "moodle-dl"):
        candidate = Path(sys.executable).parent / name
        if candidate.exists():
            return [str(candidate)]
    return None


def ensure_installed():
    cmd = find_moodle_dl()
    if cmd:
        return cmd
    answer = input("moodle-dl is not installed. Install it with pip now? [y/N] ")
    if answer.strip().lower() != "y":
        sys.exit("Install it with:  pip install moodle-dl")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "moodle-dl"])
    cmd = find_moodle_dl()
    if not cmd:
        sys.exit(
            "moodle-dl was installed but its executable was not found. "
            "Restart your terminal (or activate your venv) and try again."
        )
    return cmd


def run(cmd):
    shown = ["****" if i > 0 and cmd[i - 1] == "--password" else a
             for i, a in enumerate(cmd)]
    print("▶", " ".join(shown))
    try:
        return subprocess.call(cmd)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


def main():
    parser = argparse.ArgumentParser(description="Run moodle-dl using config.py")
    parser.add_argument("--config", action="store_true",
                        help="open moodle-dl's configuration wizard")
    parser.add_argument("--new-token", action="store_true",
                        help="log in again and replace the saved token")
    parser.add_argument("--sso", action="store_true",
                        help="use Single Sign On for the login step")
    parser.add_argument("extra", nargs="*",
                        help="extra arguments for moodle-dl (put them after --)")
    args = parser.parse_args()

    if not shutil.which("ffmpeg"):
        print("ffmpeg not found - videos and some external links won't download "
              "correctly. Install it from https://ffmpeg.org/\n")

    moodle_dl = ensure_installed()

    # --path must be an existing directory; it holds config.json, the database,
    # logs and all downloaded files.
    download_dir = Path(cfg("DOWNLOAD_DIR", "moodle_downloads")).resolve()
    download_dir.mkdir(parents=True, exist_ok=True)
    base = moodle_dl + ["--path", str(download_dir)]

    if args.config:
        sys.exit(run(base + ["--config"]))

    config_file = download_dir / "config.json"
    needs_login = args.new_token or not config_file.exists()

    if needs_login:
        step = "--new-token" if config_file.exists() else "--init"
        cmd = base + [step]
        if args.sso:
            cmd.append("--sso")
        else:
            username, password = cfg("MOODLE_USERNAME"), cfg("MOODLE_PASSWORD")
            if username and password:
                cmd += ["--username", username, "--password", password]
        print("Login/setup - answer the prompts (Moodle URL, notifications, ...)\n")
        code = run(cmd)
        if code != 0:
            sys.exit(code)
        print()

    print("Downloading new Moodle content...\n")
    code = run(base + args.extra)
    print(f"\nFiles and config are in: {download_dir}")
    sys.exit(code)


if __name__ == "__main__":
    main()