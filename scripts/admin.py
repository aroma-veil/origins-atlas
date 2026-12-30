#!/usr/bin/env python3
"""Local admin panel: python scripts/admin.py, then open the printed address.

Runs only on this computer (127.0.0.1). The published site has no admin access.
"""
import argparse
import datetime
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath

import publish
from generate import MC_COLORS, ROOT, load, load_document, merge, slug, tag_color
from tips_markdown import render as render_markdown

SCRIPTS = ROOT / "scripts"
UI = SCRIPTS / "admin_ui"
WORK = ROOT / ".admin"          # uploaded datapacks, not committed
TOKEN = secrets.token_urlsafe(24)
LOCK = threading.Lock()
MAX_TIPS = 20_000
MAX_BODY = 200 * 1024 * 1024
SYMBOLS = {"[i]", "[*]", "[a]"}


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def metadata():
    data = load("metadata.json", {})
    data.setdefault("origins", {})
    data.setdefault("powers", {})
    data.setdefault("removed", [])
    data.setdefault("custom", [])
    return data


def run(*args):
    result = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True,
                            text=True, encoding="utf-8", errors="replace",
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    return result.returncode, (result.stdout + result.stderr).strip()


def generate():
    code, log = run(SCRIPTS / "generate.py", "--all", "--clean")
    if code:
        raise ValueError("The generator failed:\n" + log)
    return log


def state():
    data = metadata()
    removed = set(data["removed"])
    custom = {o["resource_id"] for o in data["custom"]}
    everything = merge(load_document(), {**data, "removed": []})["origins"]
    return {
        "token": TOKEN,
        "github": publish.public_config(),
        "colors": MC_COLORS,
        "has_source": (WORK / "source").is_dir(),
        "origins": [{
            "resource_id": o["resource_id"], "name": o["name"], "id": o["id"],
            "powers": len(o["powers"]), "tips": o.get("tips", ""), "custom": o["resource_id"] in custom,
            "removed": o["resource_id"] in removed,
            "tags": [{"name": t, "color": tag_color(t)} for t in o["tags"]],
        } for o in sorted(everything, key=lambda o: o["name"].lower())],
    }


def clean_tags(tags):
    unique = {}
    for tag in tags:
        tag = " ".join(str(tag).split())[:40]
        if tag:
            unique.setdefault(tag.lower(), tag)
    return list(unique.values())


def known(resource_id):
    if not any(o["resource_id"] == resource_id for o in state()["origins"]):
        raise ValueError(f"Unknown origin: {resource_id}")


def set_tags(body):
    known(body["resource_id"])
    data = metadata()
    data["origins"].setdefault(body["resource_id"], {})["tags"] = clean_tags(body["tags"])
    save_json(ROOT / "data" / "metadata.json", data)


def set_tips(body):
    known(body["resource_id"])
    text = str(body.get("tips", "")).replace("\r\n", "\n").strip("\n").rstrip()
    if len(text) > MAX_TIPS:
        raise ValueError(f"Tips are limited to {MAX_TIPS} characters.")
    data = metadata()
    entry = data["origins"].setdefault(body["resource_id"], {})
    if text:
        entry["tips"] = text
    else:
        entry.pop("tips", None)
    save_json(ROOT / "data" / "metadata.json", data)


def add_origin(body):
    name = " ".join(str(body.get("name", "")).split())
    if not name:
        raise ValueError("The origin needs a name.")
    key = slug(name) or "origin-" + secrets.token_hex(3)
    resource_id = f"custom:{key}"
    if any(o["resource_id"] == resource_id for o in state()["origins"]):
        raise ValueError(f"An origin called '{name}' was already added.")
    data, powers, used = metadata(), [], set()
    for entry in body.get("powers", []):
        title = str(entry.get("name", "")).strip()
        if not title:
            continue
        description = str(entry.get("description", "")).strip()
        base = slug(title) or "power"
        power_key, number = base, 2
        while power_key in used:
            power_key, number = f"{base}-{number}", number + 1
        used.add(power_key)
        symbol = entry.get("badge")
        power_id = f"custom:{key}/{power_key}"
        powers.append({
            "id": power_key, "resource_id": power_id, "name": title, "name_plain": title,
            "description": description, "description_plain": description, "color": None,
            "badges": [{"symbol": symbol, "sprite": None, "text": "", "text_plain": ""}]
            if symbol in SYMBOLS else [],
            "source_file": None,
        })
        if entry.get("drawback"):
            data["powers"][power_id] = {"drawback": True}
    description = str(body.get("description", "")).strip()
    data["custom"].append({
        "id": f"custom-{key}", "resource_id": resource_id, "name": name,
        "description": description, "description_plain": description, "color": "#ffffff",
        "icon": None, "categories": [], "added": datetime.date.today().isoformat(),
        "updated": None, "author": None, "source": "Added manually", "datapack": None,
        "source_file": None, "powers": powers, "notes": [],
    })
    data["origins"][resource_id] = {"tags": clean_tags(body.get("tags", []))}
    save_json(ROOT / "data" / "metadata.json", data)


def remove_origin(body):
    """Manual origins are deleted; crawled ones are hidden and can be restored."""
    resource_id = body["resource_id"]
    known(resource_id)
    data = metadata()
    if any(o["resource_id"] == resource_id for o in data["custom"]):
        data["custom"] = [o for o in data["custom"] if o["resource_id"] != resource_id]
        data["origins"].pop(resource_id, None)
        data["removed"] = [r for r in data["removed"] if r != resource_id]
        prefix = resource_id + "/"
        data["powers"] = {k: v for k, v in data["powers"].items() if not k.startswith(prefix)}
    elif resource_id not in data["removed"]:
        data["removed"].append(resource_id)
    save_json(ROOT / "data" / "metadata.json", data)


def restore_origin(body):
    data = metadata()
    data["removed"] = [r for r in data["removed"] if r != body["resource_id"]]
    save_json(ROOT / "data" / "metadata.json", data)


def safe_path(base, name):
    parts = PurePosixPath(str(name)).parts
    if not parts or any(p in ("..", "/") or "\\" in p or ":" in p for p in parts):
        raise ValueError(f"Unsafe file path: {name}")
    return base.joinpath(*parts)


def upload(body):
    """Replace the stored datapack source with the folder picked in the browser."""
    staging = WORK / "incoming"
    shutil.rmtree(staging, ignore_errors=True)
    for entry in body["files"]:
        target = safe_path(staging, entry["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(entry["content"], encoding="utf-8")
    if not staging.is_dir():
        raise ValueError("The folder has no .json or .mcmeta files.")
    shutil.rmtree(WORK / "source", ignore_errors=True)
    staging.rename(WORK / "source")


def build():
    source = WORK / "source"
    if not source.is_dir():
        raise ValueError("Choose a datapacks folder first.")
    fresh = WORK / "origins.json"
    code, log = run(SCRIPTS / "origins_datapack_crawler.py", source, "-o", fresh, "--pretty")
    if code:
        raise ValueError("The crawler failed:\n" + log)
    if not json.loads(fresh.read_text(encoding="utf-8"))["origins"]:
        raise ValueError("No origins found, so the current data was kept.\n" + log)
    target = ROOT / "data" / "origins.json"
    previous = target.read_bytes() if target.is_file() else None
    os.replace(fresh, target)
    try:
        return log + "\n" + generate()
    except ValueError:
        if previous is not None:
            target.write_bytes(previous)
        raise


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def local(self):
        """Reject other Host names (protects against DNS rebinding)."""
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def send_head(self):
        """Never serve .git, .admin or other hidden files."""
        path = Path(self.translate_path(self.path)).resolve()
        if not path.is_relative_to(ROOT) or any(
                part.startswith(".") for part in path.relative_to(ROOT).parts):
            self.send_error(404)
            return None
        return super().send_head()

    def reply(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        if self.path == "/api/state":
            with LOCK:
                try:
                    return self.reply(200, state())
                except Exception as error:
                    return self.reply(500, {"error": str(error)})
        if self.path in ("/admin", "/admin/"):
            self.path = "/scripts/admin_ui/admin.html"
        return super().do_GET()

    def do_POST(self):
        if not self.local() or self.headers.get("X-Atlas-Token") != TOKEN:
            return self.reply(403, {"error": "Reload the admin page and try again."})
        actions = {"/api/tags": set_tags, "/api/tips": set_tips, "/api/preview": None,
                   "/api/add": add_origin, "/api/remove": remove_origin,
                   "/api/restore": restore_origin, "/api/upload": upload, "/api/run": None,
                   "/api/github": publish.save_config, "/api/publish": None}
        if self.path not in actions:
            return self.reply(404, {"error": "Unknown action"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= MAX_BODY:
                raise ValueError("The selected folder is too large.")
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/preview":  # changes nothing, so no rebuild
                return self.reply(200, {"html": render_markdown(str(body.get("tips", ""))[:MAX_TIPS], MC_COLORS)})
            with LOCK:
                if self.path == "/api/run":
                    log = build()
                elif self.path == "/api/publish":
                    log = generate() + "\n" + publish.publish(str(body.get("message", "")))
                else:
                    actions[self.path](body)
                    no_rebuild = ("/api/upload", "/api/github")
                    log = "" if self.path in no_rebuild else generate()
                return self.reply(200, {"log": log, "state": state()})
        except Exception as error:
            return self.reply(400, {"error": str(error)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/admin"
    print(f"Admin panel: {url}\nSite preview: http://127.0.0.1:{args.port}/\nCtrl+C to stop.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
