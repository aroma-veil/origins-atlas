#!/usr/bin/env python3
"""Validate data/origins.json and the generated site. Exit 1 on errors."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESOURCE_ID = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+$")
SAFE_ID = re.compile(r"^[a-z0-9-]+$")
SYMBOLS = {"[i]", "[*]", "[a]"}


def check_data(document):
    """Errors block generation; warnings do not."""
    errors, warnings, ids = [], [], set()
    if not isinstance(document, dict) or not isinstance(document.get("origins"), list):
        return ["top level must be an object with an 'origins' array"], []
    for number, origin in enumerate(document["origins"]):
        label = origin.get("resource_id", f"origin #{number}")
        for field in ("id", "name", "description", "resource_id", "powers"):
            if field not in origin:
                errors.append(f"{label}: missing field '{field}'")
        oid = origin.get("id", "")
        if not SAFE_ID.match(oid):
            errors.append(f"{label}: unsafe website id '{oid}'")
        if oid in ids:
            errors.append(f"{label}: duplicate website id '{oid}'")
        ids.add(oid)
        if not RESOURCE_ID.match(origin.get("resource_id", "")):
            warnings.append(f"{label}: invalid resource identifier")
        for power in origin.get("powers", []):
            pid = power.get("resource_id", "?")
            for field in ("id", "resource_id", "name", "name_plain", "description", "description_plain"):
                if field not in power:
                    errors.append(f"{label} / {pid}: missing field '{field}'")
            if power.get("missing"):
                warnings.append(f"{label}: missing power {pid}")
            for badge in power.get("badges", []):
                if badge.get("symbol") not in SYMBOLS:
                    errors.append(f"{label} / {pid}: invalid badge symbol {badge.get('symbol')!r}")
    return errors, warnings


def check_site(document):
    errors = []
    for origin in document["origins"]:
        if not (ROOT / "origins" / f"{origin['id']}.html").is_file():
            errors.append(f"missing generated page: origins/{origin['id']}.html")
    pages = list(ROOT.glob("*.html")) + list((ROOT / "origins").glob("*.html"))
    for page in pages:
        html = re.sub(r"<script\b[^>]*>.*?</script>", "", page.read_text(encoding="utf-8"), flags=re.S)
        for link in re.findall(r'(?:href|src)="([^"]*)"', html):
            target = link.split("#")[0].split("?")[0]
            if target and not re.match(r"[a-z]+:", target) and not (page.parent / target).exists():
                errors.append(f"broken link in {page.relative_to(ROOT)}: {link}")
    return errors


def main():
    try:
        from generate import load, load_document, merge
        document = merge(load_document(), load("metadata.json", {}))
    except (OSError, json.JSONDecodeError, KeyError) as error:
        print(f"error: {error}")
        return 1
    errors, warnings = check_data(document)
    if not errors:
        errors = check_site(document)
    for message in warnings:
        print(f"warning: {message}")
    for message in errors:
        print(f"error: {message}")
    print(f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
