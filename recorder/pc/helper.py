import argparse
import ctypes
import hashlib
import json
import logging
import shlex
import shutil
import subprocess
import sys
import time

from logging.handlers import RotatingFileHandler
from pathlib import Path

SPARE_GB = 20 
RETRY_SECONDS = 30
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
       "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3"]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

log = logging.getLogger("transfer")


class Offline(Exception):
    pass
class FileProblem(Exception):
    pass

def remote(host: str, script: str, stdout=subprocess.PIPE) -> bytes:
    ran = subprocess.run([*SSH, host, "sh", "-s"], input=script.encode(), stdout=stdout,
                         stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    if ran.returncode == 0:
        return ran.stdout or b""
    error = ran.stderr.decode(errors="replace").strip() or f"exit code {ran.returncode}"
    if ran.returncode == 255:
        raise Offline(error)
    raise RuntimeError(error)


def sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def free_name(dest: Path, item: dict) -> Path:
    name = Path(item["file"]).name
    target, copy = dest / name, 1
    while target.exists() and sha256(target) != item["sha256"]:
        copy += 1
        target = dest / f"{Path(name).stem} ({copy}){Path(name).suffix}"
    return target


class Helper:
    def __init__(self, host: str, repo: str, dest: Path):
        self.host, self.repo, self.dest = host, repo, dest
        self.report: dict | None = None 

    def ask(self, command: str, data: dict | None = None) -> str:
        script = f"cd {shlex.quote(self.repo)} && "
        if data is not None:
            script += f"printf %s {shlex.quote(json.dumps(data))} | "
        return remote(self.host, f"{script}python3 -m recorder.transfer {command}\n").decode()

    def copy(self, item: dict) -> int:
        target = free_name(self.dest, item)
        if target.exists():  
            return 0
        part = self.dest / "_partial" / f"{item['sha256']}.part"
        part.parent.mkdir(exist_ok=True)
        copied = 0
        for _ in range(2):
            have = part.stat().st_size if part.exists() else 0
            if shutil.disk_usage(self.dest).free < item["bytes"] - have + SPARE_GB * 1e9:
                raise FileProblem("not enough free space on this PC")
            if have < item["bytes"]:
                with open(part, "ab") as f:
                    remote(self.host, f"exec tail -c +{have + 1} -- {shlex.quote(item['path'])}\n", f)
                copied += part.stat().st_size - have
            if sha256(part) == item["sha256"]:
                part.rename(target)
                return copied
            log.warning("Checksum didn't match, copying again: %s", item["file"])
            part.unlink()
        raise FileProblem("the copy didn't match the original twice")

    def transfer(self, items: list[dict]) -> None:
        log.info("Transferring %d file(s)", len(items))
        copied, failed, started = 0, [], time.monotonic()
        for item in items:
            try:
                copied += self.copy(item)
                self.ask(f"delete {shlex.quote(item['name'])} {shlex.quote(item['sha256'])}")
                log.info("MOVED %s", item["file"])
            except (FileProblem, OSError, RuntimeError) as e:
                log.error("FAILED %s: %s", item["file"], e)
                failed.append(f"{item['file']}: {e if isinstance(e, FileProblem) else 'see _transfer.log on the PC'}")
        self.report = {"bytes": copied, "seconds": time.monotonic() - started, "failed": failed}
        self.send_report()

    def send_report(self) -> None:
        if self.report:
            self.ask("done", self.report)
            self.report = None

    def run_once(self) -> None:
        self.send_report()
        items = json.loads(self.ask("wait"))
        if items is None:
            return
        keep_awake(True)
        try:
            self.transfer(items)
        finally:
            keep_awake(False)

    def run_forever(self) -> None:
        trouble = ""
        while True:
            try:
                self.run_once()
                if trouble:
                    log.info("Connected again")
                trouble = ""
            except Exception as e:
                if str(e) != trouble: 
                    log.warning("%s: %s", type(e).__name__, e)
                trouble = str(e)
                time.sleep(RETRY_SECONDS)

def keep_awake(on: bool) -> None:
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))

def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("--host", default="hakos")
    args.add_argument("--repo", default="hololive-tracker", help="this project on hakos, from the home folder")
    args.add_argument("--dest", type=Path, default=Path.home() / "Downloads" / "holoarchive")
    opts = args.parse_args()
    dest = opts.dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)

    handlers = [RotatingFileHandler(dest / "_transfer.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")]
    if sys.stderr:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)
    log.info("Waiting for transfers from %s into %s", opts.host, dest)
    Helper(opts.host, opts.repo, dest).run_forever()


if __name__ == "__main__":
    main()