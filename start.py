"""Local launcher. Requires only the Python standard library on first run."""

import argparse
import hashlib
import os
import re
import subprocess
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def init_env(root):
    target = root / ".env"
    template = (root / ".env.example").read_bytes()
    if re.search(
        rb"(?m)^[ \t]*(?:export[ \t]+)?OPENAI_API_KEY[ \t]*=[ \t]*[^ \t\r\n#]", template
    ):
        raise SystemExit(
            "偵測到 .env.example 含金鑰設定。請把金鑰移入 .env 並將範本的 OPENAI_API_KEY= 留空，以免提交到 Git。"
        )
    if target.exists():
        return False
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "wb") as file:
        file.write(template)
    return True


def prepare(root):
    folder = root / ".venv"
    python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    marker = folder / ".agora-requirements"
    requirements = root / "requirements.txt"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if not python.exists():
        venv.create(folder, with_pip=True)
    elif marker.exists() and marker.read_text().strip() == digest:
        return python
    subprocess.run([python, "-m", "pip", "install", "-r", requirements], check=True)
    marker.write_text(digest)
    return python


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-openai", action="store_true")
    parser.add_argument("--allow-paid", action="store_true")
    args = parser.parse_args()
    if args.allow_paid and not args.check_openai:
        parser.error("--allow-paid requires --check-openai")
    os.chdir(ROOT)
    if init_env(ROOT):
        print("已建立 .env。填入 OPENAI_API_KEY 後儲存，留空可用本機引導模式。")
        if os.name == "nt" and not args.check_openai:
            subprocess.Popen(["notepad.exe", str(ROOT / ".env")])
            input("儲存後按 Enter 繼續，或直接按 Enter 略過。")
    python = prepare(ROOT)
    if args.check_openai:
        command = [str(python), "-m", "eval.check_openai"]
        if args.allow_paid:
            command.append("--allow-paid")
        raise SystemExit(subprocess.call(command))
    print("請在瀏覽器開啟 http://127.0.0.1:8000/ ，按 Ctrl+C 停止。", flush=True)
    os.execv(
        python,
        [
            str(python),
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
            "--no-access-log",
        ],
    )


if __name__ == "__main__":
    main()
