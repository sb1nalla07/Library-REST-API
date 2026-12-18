"""Публикация распакованного релиза в НОВЫЙ публичный репозиторий GitHub."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root)


def run(*args):
    subprocess.run(args, check=True)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "library-api"
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,80}", name):
        sys.exit("Укажите простое имя репозитория без URL.")
    if not all(shutil.which(x) for x in ("git", "gh")):
        sys.exit("Нужны Git и GitHub CLI (gh). После установки откройте новый терминал.")
    if (root / ".git").exists():
        sys.exit("В этой папке уже есть Git. Для нового релиза распакуйте чистый архив.")
    if subprocess.run(["gh", "auth", "status", "--hostname", "github.com"]).returncode:
        run("gh", "auth", "login", "--hostname", "github.com", "--web", "--git-protocol", "https")
    login = output("gh", "api", "user", "--jq", ".login")
    repo = f"{login}/{name}"
    if (
        input(f"Создать публичный https://github.com/{repo} и релиз v1.0.0? [y/N] ").strip().lower()
        != "y"
    ):
        return
    run("git", "init", "-b", "main")
    paths = [
        ".gitignore",
        ".dockerignore",
        ".env.example",
        ".github/workflows/ci.yml",
        "Dockerfile",
        "Dockerfile.minio",
        "compose.yaml",
        "pyproject.toml",
        "README.md",
        "requirements.txt",
        "requirements-dev.txt",
        "docs/DEMO.md",
        "docs/RELEASE.md",
    ]
    for folder in ("app", "scripts", "tests"):
        paths.extend(str(p) for p in Path(folder).rglob("*.py"))
    run("git", "add", "--", *paths)
    run(
        "git",
        "-c",
        "user.name=" + login,
        "-c",
        f"user.email={login}@users.noreply.github.com",
        "commit",
        "-m",
        "Release Library API v1.0.0",
    )
    run(
        "gh",
        "repo",
        "create",
        repo,
        "--public",
        "--source=.",
        "--remote=origin",
        "--description",
        "Library REST API · FastAPI, PostgreSQL, MinIO",
    )
    run(
        "git",
        "-c",
        "credential.helper=",
        "-c",
        "credential.helper=!gh auth git-credential",
        "push",
        "-u",
        "origin",
        "main",
    )
    run(
        "gh",
        "release",
        "create",
        "v1.0.0",
        "--repo",
        repo,
        "--target",
        "main",
        "--title",
        "Library API v1.0.0",
        "--notes-file",
        "docs/RELEASE.md",
    )
    print(f"Ссылка для сдачи https://github.com/{repo}")


if __name__ == "__main__":
    main()
