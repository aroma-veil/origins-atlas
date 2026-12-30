"""Commit the project and push it to GitHub, for the admin panel.

Settings, including the token, live in ~/.origins-atlas/github.json. That is
outside the project, so Git cannot commit it and the preview cannot serve it.
"""
import base64
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path.home() / ".origins-atlas" / "github.json"
DEFAULTS = {"repository": "", "branch": "main",
            "name": "", "email": "", "token": ""}
REPOSITORY = re.compile(r"https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+")
BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]*")
IGNORED = (".admin/", "datapacks/", "__pycache__/", "*.pyc", ".env")


def load_config():
    try:
        saved = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {**DEFAULTS, **saved}


def public_config():
    """What the browser may see: never the token itself."""
    config = load_config()
    token = config.pop("token")
    return {**config, "has_token": bool(token)}


def save_config(body):
    config = load_config()
    for key in ("repository", "branch", "name", "email"):
        config[key] = str(body.get(key, config[key])).strip()
    config["repository"] = config["repository"].rstrip("/").removesuffix(".git")
    if not REPOSITORY.fullmatch(config["repository"]):
        raise ValueError("The repository must look like https://github.com/owner/name")
    if not BRANCH.fullmatch(config["branch"]):
        raise ValueError("That branch name is not valid.")
    token = str(body.get("token", "")).strip()
    if body.get("forget_token"):
        config["token"] = ""
    elif token:  # an empty box keeps the saved token
        if not re.fullmatch(r"[A-Za-z0-9_]+", token):
            raise ValueError("The token contains unexpected characters.")
        config["token"] = token
    CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        json.dump(config, file, indent=2)


def environment(config):
    """The token travels in environment variables, not in commands, URLs or .git/config."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    for key, value in (("NAME", config["name"]), ("EMAIL", config["email"])):
        if value:
            env[f"GIT_AUTHOR_{key}"] = env[f"GIT_COMMITTER_{key}"] = value
    if config["token"]:
        basic = base64.b64encode(f"x-access-token:{config['token']}".encode()).decode()
        settings = [("credential.helper", ""),  # ignore other saved logins
                    ("http.https://github.com/.extraheader", f"Authorization: Basic {basic}")]
        env["GIT_CONFIG_COUNT"] = str(len(settings))
        for number, (key, value) in enumerate(settings):
            env[f"GIT_CONFIG_KEY_{number}"] = key
            env[f"GIT_CONFIG_VALUE_{number}"] = value
    return env


def protect_ignored():
    path = ROOT / ".gitignore"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    missing = [entry for entry in IGNORED if entry not in lines]
    if missing:
        path.write_text("\n".join(lines + missing) + "\n", encoding="utf-8")


def publish(message):
    config = load_config()
    if not shutil.which("git"):
        raise ValueError("Git is not installed. Get it from https://git-scm.com and restart the panel.")
    if not REPOSITORY.fullmatch(config["repository"]):
        raise ValueError("Save the GitHub settings first.")
    env, url, branch = environment(config), config["repository"] + ".git", config["branch"]
    log = []

    def git(*args, check=True):
        result = subprocess.run(["git", *args], cwd=ROOT, env=env, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=300)
        output = (result.stdout + result.stderr).strip()
        if config["token"]:
            output = output.replace(config["token"], "***")
        if check and result.returncode:
            raise ValueError(f"git {args[0]} failed:\n{output}")
        return result.returncode, output

    if not (ROOT / ".git").exists():
        git("init")
        git("symbolic-ref", "HEAD", f"refs/heads/{branch}")
        log.append("Created a Git repository in the project folder.")
    if git("remote", "get-url", "origin", check=False)[0]:
        git("remote", "add", "origin", url)

    protect_ignored()
    git("add", "-A")
    # Untrack anything private that was committed before it was ignored.
    git("rm", "-r", "-q", "--cached", "--ignore-unmatch", ".admin", "datapacks", ".env")
    if config["token"] and git("grep", "--cached", "-q", "-F", "-e", config["token"], check=False)[0] == 0:
        git("reset", "-q", check=False)
        raise ValueError("Stopped: your token is written inside a project file. Remove it, then publish again.")

    if git("diff", "--cached", "--quiet", check=False)[0]:
        git("commit", "-q", "-m", message.strip() or "Update origins")
        log.append("Committed your changes.")
    else:
        log.append("No new changes to commit.")

    if git("ls-remote", "--heads", url, f"refs/heads/{branch}")[1]:
        git("fetch", "-q", url, branch)
        if git("merge-base", "--is-ancestor", "FETCH_HEAD", "HEAD", check=False)[0]:
            related = git("merge-base", "HEAD", "FETCH_HEAD", check=False)[0] == 0
            # First publish into a repository that already has files: keep
            # them all, and prefer the local copy where both have the file.
            options = [] if related else ["--allow-unrelated-histories", "-X", "ours"]
            code, output = git("merge", "--no-edit", *options, "FETCH_HEAD", check=False)
            if code:
                git("merge", "--abort", check=False)
                raise ValueError("GitHub has changes that conflict with yours. Nothing was pushed.\n"
                                 "Merge them with Git by hand, then publish again.\n" + output)
            log.append("Merged the changes that were already on GitHub.")

    git("push", url, f"HEAD:refs/heads/{branch}")
    log.append(f"Pushed to {config['repository']} ({branch}).")
    return "\n".join(log)
