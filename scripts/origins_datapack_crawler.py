#!/usr/bin/env python3
"""Extract Origins and powers from Minecraft datapacks into one JSON file."""
import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path

NAMED_COLORS = {
    "black": "#000000", "dark_blue": "#0000aa", "dark_green": "#00aa00",
    "dark_aqua": "#00aaaa", "dark_red": "#aa0000", "dark_purple": "#aa00aa",
    "gold": "#ffaa00", "gray": "#aaaaaa", "dark_gray": "#555555",
    "blue": "#5555ff", "green": "#55ff55", "aqua": "#55ffff", "red": "#ff5555",
    "light_purple": "#ff55ff", "yellow": "#ffff55", "white": "#ffffff",
}
KEYBINDS = {
    "key.jump": "Space", "key.sneak": "Shift", "key.sprint": "Ctrl",
    "key.attack": "Left Click", "key.use": "Right Click", "key.inventory": "E",
    "key.drop": "Q", "key.swapOffhand": "F",
    "key.origins.primary_active": "G", "key.origins.secondary_active": "V",
}
RESOURCE_ID = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+$")
LEGACY = re.compile("\u00a7.", re.S)

warnings = []


def warn(message):
    warnings.append(message)
    print(f"warning: {message}", file=sys.stderr)


def flatten(component):
    """Plain text of a text component, in display order."""
    def walk(c):
        if c is None:
            return ""
        if isinstance(c, bool):
            return str(c).lower()
        if isinstance(c, (str, int, float)):
            return str(c)
        if isinstance(c, list):
            return "".join(walk(x) for x in c)
        if not isinstance(c, dict):
            return ""
        out = ""
        if "text" in c:
            out = str(c["text"])
        elif "translate" in c:
            out = str(c.get("fallback") or c["translate"])
            args = c.get("with")
            if isinstance(args, list) and args:
                out += " " + " ".join(walk(a) for a in args)
        elif "keybind" in c:
            key = str(c["keybind"])
            out = KEYBINDS.get(key, key)
        elif "selector" in c:
            out = str(c["selector"])
        elif isinstance(c.get("score"), dict):
            s = c["score"]
            out = str(s.get("value") or f"{s.get('name', '?')}:{s.get('objective', '?')}")
        return out + walk(c.get("extra"))
    return LEGACY.sub("", walk(component))


def normalize_color(value):
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", value):
        return value
    if re.fullmatch(r"#[0-9a-f]{3}", value):
        return "#" + "".join(ch * 2 for ch in value[1:])
    return NAMED_COLORS.get(value)


def first_color(component):
    if isinstance(component, list):
        for item in component:
            found = first_color(item)
            if found:
                return found
    elif isinstance(component, dict):
        return normalize_color(component.get("color")) or first_color(component.get("extra"))
    return None


def badge_symbol(sprite):
    name = str(sprite or "").lower()
    if name.endswith("star.png"):
        return "[*]"
    if name.endswith("active.png"):
        return "[a]"
    return "[i]"


def extract_badges(raw):
    if raw is None:
        return []
    badges = []
    for badge in raw if isinstance(raw, list) else [raw]:
        if isinstance(badge, dict):
            sprite, text = badge.get("sprite"), badge.get("text")
        else:  # scalar legacy entry
            sprite, text = None, str(badge)
        badges.append({"symbol": badge_symbol(sprite), "sprite": sprite,
                       "text": text, "text_plain": flatten(text)})
    return badges


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        warn(f"malformed JSON {path}: {error}")
        return None
    if not isinstance(data, dict):
        warn(f"invalid JSON root (expected an object) in {path}")
        return None
    return data


def discover_roots(base):
    roots = []
    for current, dirs, _ in os.walk(base):
        dirs.sort()
        data = Path(current) / "data"
        if data.is_dir() and any(p.is_dir() for p in data.iterdir()):
            roots.append(Path(current))
            dirs.remove("data")  # resources inside are not nested packs
    return roots


def resources(root, kind):
    """Yield (resource_id, namespace, path) for 'origins' or 'powers'."""
    seen = set()
    for namespace in sorted(p for p in (root / "data").iterdir() if p.is_dir()):
        folder = namespace / kind
        for path in sorted(folder.rglob("*.json")):
            seen.add(path)
            yield f"{namespace.name}:{path.relative_to(folder).with_suffix('').as_posix()}", namespace.name, path
    # Legacy fallback: other directories named origins/powers inside this root.
    for folder in sorted(p for p in root.rglob(kind) if p.is_dir()):
        parts = folder.relative_to(root).parts
        if parts[0] == "data":
            continue
        namespace = parts[-2] if len(parts) > 1 else root.name.lower()
        for path in sorted(folder.rglob("*.json")):
            if path not in seen:
                yield f"{namespace}:{path.relative_to(folder).with_suffix('').as_posix()}", namespace, path


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def fallback_name(resource_id):
    return resource_id.split(":")[-1].split("/")[-1].replace("_", " ").title()


def extract_power(
    power_id: str,
    path: Path,
    pack_root: Path,
    warnings: list[str],) -> dict | None:
    data = read_json(path)
    if data is None:
        return None

    # Skip powers explicitly marked as hidden.
    if data.get("hidden") is True:
        return None

    # Preserve the original Minecraft text component payloads.
    # These may be strings, arrays, or nested objects with formatting.
    name_component = data.get("name", "")
    description_component = data.get("description", "")

    name_plain = flatten(name_component)
    description_plain = flatten(description_component)

    # Skip powers without a usable name.
    if not name_plain.strip():
        warnings.append(f"{path}: power has no name; skipped")
        return None

    # Skip powers without a usable description.
    if not description_plain.strip():
        warnings.append(f"{path}: power has no description; skipped")
        return None

    return {
    "id": slug(power_id.replace(":", "-").replace("/", "-")),
    "resource_id": power_id,
    "name": name_component,
    "name_plain": name_plain,
    "description": description_component,
    "description_plain": description_plain,
    "color": first_color(data),
    "badges": extract_badges(data.get("badges")),
    "source_file": path.relative_to(pack_root).as_posix(),
    }

def crawl_pack(root):
    index = {}

    for resource_id, _, path in resources(root, "powers"):
        index.setdefault(resource_id, path)

    origins = []

    for resource_id, namespace, path in resources(root, "origins"):
        if not RESOURCE_ID.match(resource_id):
            warn(f"invalid resource identifier: {resource_id} ({path})")
            continue

        data = read_json(path)
        if data is None:
            continue

        name = flatten(data.get("name")).strip()
        if not name:
            warn(f"origin without a display name: {resource_id}")
            name = fallback_name(resource_id)

        references = data.get("powers", [])
        if not isinstance(references, list):
            warn(f"invalid powers field in {resource_id}")
            references = []

        powers, used = [], set()

        for reference in references:
            if not isinstance(reference, str):
                warn(f"invalid power reference in {resource_id}: {reference!r}")
                continue

            full = reference if ":" in reference else f"{namespace}:{reference}"

            if not RESOURCE_ID.match(full):
                warn(f"invalid resource identifier in {resource_id}: {reference}")
                continue

            if full in used:
                warn(f"duplicate power reference in {resource_id}: {full}")
                continue

            used.add(full)

            if full not in index:
                continue

            extracted = extract_power(full, index[full], root, warnings)
            if extracted is not None:
                powers.append(extracted)

        description = data.get("description")
        description_plain = flatten(description)

        origins.append({
            "id": slug(resource_id),
            "name": name,
            "description": description,
            "description_plain": description_plain,
            "color": (
                normalize_color(data.get("color"))
                or first_color(data.get("name"))
                or "#ffffff"
            ),
            "icon": None,
            "categories": [],
            "added": None,
            "updated": None,
            "author": None,
            "source": root.name,
            "resource_id": resource_id,
            "datapack": root.name,
            "source_file": path.relative_to(root).as_posix(),
            "powers": powers,
            "notes": [],
        })

    return origins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", default=".")
    parser.add_argument("-o", "--output", default="origins.json")
    parser.add_argument("--pretty", action="store_true")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    base = Path(args.input).resolve()
    if not base.is_dir():
        print(f"error: not a directory: {args.input}", file=sys.stderr)
        return 2

    roots = discover_roots(base)
    origins, ids = [], set()
    for root in roots:
        for origin in crawl_pack(root):
            if origin["id"] in ids:
                origin["id"] = f"{origin['id']}-{slug(origin['datapack'])}"
            candidate, n = origin["id"], 2
            while candidate in ids:
                candidate, n = f"{origin['id']}-{n}", n + 1
            origin["id"] = candidate
            ids.add(candidate)
            origins.append(origin)

    document = {"schema_version": 1, "generated": datetime.date.today().isoformat(),
                "datapacks_scanned": len(roots), "origin_count": len(origins), "origins": origins}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2 if args.pretty else None) + "\n",
                      encoding="utf-8")
    print(f"{len(origins)} origins from {len(roots)} datapacks -> {output} ({len(warnings)} warnings)")
    return 1 if args.strict and warnings else 0


if __name__ == "__main__":
    sys.exit(main())
