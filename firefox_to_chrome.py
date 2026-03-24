#!/usr/bin/env python3
"""
Export bookmarks from Firefox and write them into Chrome's Bookmarks JSON file.

Supported Firefox inputs:
1. places.sqlite
2. Exported bookmarks HTML

Default behavior is safe:
- create a backup of Chrome's Bookmarks file
- import Firefox bookmarks into a folder under Chrome's bookmark bar

If you want Chrome's bookmark bar contents to match Firefox's toolbar more closely,
use --mode replace-bar.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import html.parser
import json
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any


WINDOWS_EPOCH = dt.datetime(1601, 1, 1, tzinfo=dt.timezone.utc)
FIREFOX_ROOTS = {
    2: "menu",
    3: "toolbar",
    4: "tags",
    5: "unfiled",
    6: "mobile",
}
TREE_KEYS = ("toolbar", "menu", "unfiled", "mobile")


def chrome_timestamp(now: dt.datetime | None = None) -> str:
    if now is None:
        now = dt.datetime.now(dt.timezone.utc)
    micros = int((now - WINDOWS_EPOCH).total_seconds() * 1_000_000)
    return str(micros)


def firefox_prtime_to_chrome(value: int | None) -> str:
    if not value:
        return chrome_timestamp()
    try:
        when = dt.datetime.fromtimestamp(value / 1_000_000, tz=dt.timezone.utc)
    except (OverflowError, OSError, ValueError):
        return chrome_timestamp()
    return chrome_timestamp(when)


def sanitize_name(name: str | None, fallback: str) -> str:
    text = (name or "").strip()
    return text or fallback


def make_url_node(name: str, url: str, added: str | None = None) -> dict[str, Any]:
    return {
        "type": "url",
        "name": sanitize_name(name, url),
        "url": url,
        "date_added": added or chrome_timestamp(),
    }


def make_folder_node(name: str, children: list[dict[str, Any]] | None = None, added: str | None = None) -> dict[str, Any]:
    return {
        "type": "folder",
        "name": sanitize_name(name, "Unnamed Folder"),
        "children": children or [],
        "date_added": added or chrome_timestamp(),
        "date_modified": added or chrome_timestamp(),
    }


def assign_ids(node: dict[str, Any], next_id: list[int]) -> None:
    node["id"] = str(next_id[0])
    next_id[0] += 1
    if node.get("type") == "folder":
        for child in node.get("children", []):
            assign_ids(child, next_id)
        node["date_modified"] = chrome_timestamp()


def find_next_chrome_id(data: dict[str, Any]) -> int:
    highest = 0

    def walk(node: Any) -> None:
        nonlocal highest
        if isinstance(node, dict):
            node_id = node.get("id")
            if isinstance(node_id, str) and node_id.isdigit():
                highest = max(highest, int(node_id))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return highest + 1


def backup_file(path: Path) -> Path:
    timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = path.with_name(f"{path.name}.bak_{timestamp}")
    shutil.copy2(path, backup)
    return backup


def empty_tree() -> dict[str, list[dict[str, Any]]]:
    return {key: [] for key in TREE_KEYS}


def load_firefox_from_sqlite(sqlite_path: Path) -> dict[str, Any]:
    temp_copy = sqlite_path.with_name(f"{sqlite_path.stem}_codex_copy{sqlite_path.suffix}")
    shutil.copy2(sqlite_path, temp_copy)
    try:
        conn = sqlite3.connect(str(temp_copy))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT
                b.id,
                b.parent,
                b.position,
                b.type,
                b.title,
                b.dateAdded,
                b.guid,
                p.url
            FROM moz_bookmarks b
            LEFT JOIN moz_places p ON p.id = b.fk
            ORDER BY b.parent, b.position
            """
        ).fetchall()
    finally:
        try:
            conn.close()
        except Exception:
            pass
        temp_copy.unlink(missing_ok=True)

    by_parent: dict[int, list[sqlite3.Row]] = {}
    root_ids: dict[str, int] = {}
    for row in rows:
        by_parent.setdefault(row["parent"], []).append(row)
        root_name = FIREFOX_ROOTS.get(row["id"])
        if root_name:
            root_ids[root_name] = row["id"]

    def build_children(parent_id: int) -> list[dict[str, Any]]:
        children: list[dict[str, Any]] = []
        for row in by_parent.get(parent_id, []):
            node_type = row["type"]
            title = row["title"] or ""
            added = firefox_prtime_to_chrome(row["dateAdded"])
            if node_type == 1 and row["url"]:
                children.append(make_url_node(title, row["url"], added))
            elif node_type == 2:
                folder = make_folder_node(title or "Folder", build_children(row["id"]), added)
                children.append(folder)
        return children

    return {
        key: build_children(root_ids[key]) if key in root_ids else []
        for key in TREE_KEYS
    }


class FirefoxBookmarkHTMLParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = {"type": "root", "children": []}
        self.stack: list[dict[str, Any]] = [self.root]
        self.pending_folder: dict[str, Any] | None = None
        self.capture_h3 = False
        self.capture_a = False
        self.folder_attrs: dict[str, str] = {}
        self.link_attrs: dict[str, str] = {}
        self.text_parts: list[str] = []
        self.pending_folder_attrs: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {k.upper(): (v or "") for k, v in attrs}
        tag = tag.lower()
        if tag == "h3":
            self.capture_h3 = True
            self.folder_attrs = attrs_dict
            self.text_parts = []
        elif tag == "dl":
            if self.pending_folder is not None:
                self.stack[-1]["children"].append(self.pending_folder)
                self.stack.append(self.pending_folder)
                self.pending_folder = None
        elif tag == "a":
            self.capture_a = True
            self.link_attrs = attrs_dict
            self.text_parts = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "h3" and self.capture_h3:
            title = "".join(self.text_parts).strip() or "Folder"
            added = self.folder_attrs.get("ADD_DATE")
            self.pending_folder = make_folder_node(title, [], self._html_timestamp(added))
            self.pending_folder["_source_attrs"] = dict(self.folder_attrs)
            self.capture_h3 = False
            self.text_parts = []
        elif tag == "a" and self.capture_a:
            title = "".join(self.text_parts).strip() or self.link_attrs.get("HREF", "Link")
            url = self.link_attrs.get("HREF", "")
            if url:
                added = self._html_timestamp(self.link_attrs.get("ADD_DATE"))
                self.stack[-1]["children"].append(make_url_node(title, url, added))
            self.capture_a = False
            self.text_parts = []
        elif tag == "dl":
            if len(self.stack) > 1:
                self.stack.pop()

    def handle_data(self, data: str) -> None:
        if self.capture_h3 or self.capture_a:
            self.text_parts.append(data)

    @staticmethod
    def _html_timestamp(raw: str | None) -> str:
        if raw and raw.isdigit():
            when = dt.datetime.fromtimestamp(int(raw), tz=dt.timezone.utc)
            return chrome_timestamp(when)
        return chrome_timestamp()


def load_firefox_from_html(html_path: Path) -> dict[str, Any]:
    parser = FirefoxBookmarkHTMLParser()
    parser.feed(html_path.read_text(encoding="utf-8", errors="replace"))
    children = parser.root["children"]
    result = empty_tree()
    for child in children:
        source_attrs = child.get("_source_attrs", {})
        name = child.get("name", "").strip().lower()
        target = classify_html_root(source_attrs, name)
        if target:
            result[target].extend(child.get("children", []))
        else:
            result["toolbar"].append(child)
    if not any(result[key] for key in TREE_KEYS):
        result["toolbar"] = children
    strip_private_fields(result)
    return result


def classify_html_root(source_attrs: dict[str, str], name: str) -> str | None:
    if source_attrs.get("PERSONAL_TOOLBAR_FOLDER") == "true":
        return "toolbar"
    if source_attrs.get("UNFILED_BOOKMARKS_FOLDER") == "true":
        return "unfiled"
    if source_attrs.get("BOOKMARKS_MENU") == "true":
        return "menu"
    if source_attrs.get("MOBILE_BOOKMARKS_FOLDER") == "true":
        return "mobile"

    normalized = " ".join(name.split())
    if normalized in {
        "bookmarks toolbar",
        "toolbar bookmarks",
        "bookmarks bar",
        "书签工具栏",
        "工具栏书签",
    }:
        return "toolbar"
    if normalized in {
        "bookmarks menu",
        "menu",
        "书签菜单",
    }:
        return "menu"
    if normalized in {
        "other bookmarks",
        "unfiled bookmarks",
        "其他书签",
        "未分类书签",
    }:
        return "unfiled"
    if normalized in {
        "mobile bookmarks",
        "移动设备书签",
        "手机书签",
    }:
        return "mobile"
    return None


def strip_private_fields(tree: dict[str, list[dict[str, Any]]]) -> None:
    def walk(nodes: list[dict[str, Any]]) -> None:
        for node in nodes:
            node.pop("_source_attrs", None)
            if node.get("type") == "folder":
                walk(node.get("children", []))

    for key in TREE_KEYS:
        walk(tree.get(key, []))


def load_firefox_tree(sqlite_path: Path | None, html_path: Path | None) -> dict[str, Any]:
    if sqlite_path:
        return load_firefox_from_sqlite(sqlite_path)
    if html_path:
        return load_firefox_from_html(html_path)
    raise ValueError("One Firefox input source is required.")


def read_chrome_bookmarks(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_chrome_bookmarks(
    chrome_path: Path,
    firefox_tree: dict[str, Any],
    mode: str,
    folder_name: str,
) -> Path:
    data = read_chrome_bookmarks(chrome_path)
    backup = backup_file(chrome_path)
    next_id = [find_next_chrome_id(data)]
    bar = data["roots"]["bookmark_bar"]
    other = data["roots"]["other"]

    toolbar_nodes = copy.deepcopy(firefox_tree["toolbar"])
    menu_nodes = copy.deepcopy(firefox_tree["menu"])
    unfiled_nodes = copy.deepcopy(firefox_tree["unfiled"])

    if mode == "replace-bar":
        bar["children"] = toolbar_nodes
    else:
        imported = make_folder_node(folder_name, toolbar_nodes)
        bar.setdefault("children", []).append(imported)

    if menu_nodes:
        menu_folder = make_folder_node("Firefox Menu", menu_nodes)
        other.setdefault("children", []).append(menu_folder)

    if unfiled_nodes:
        unfiled_folder = make_folder_node("Firefox Other Bookmarks", unfiled_nodes)
        other.setdefault("children", []).append(unfiled_folder)

    assign_ids(bar, next_id)
    assign_ids(other, next_id)
    data["checksum"] = ""
    chrome_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return backup


def summarize_tree(tree: dict[str, Any]) -> str:
    counts = {}

    def walk(nodes: list[dict[str, Any]]) -> tuple[int, int]:
        folders = 0
        urls = 0
        for node in nodes:
            if node.get("type") == "folder":
                folders += 1
                sub_folders, sub_urls = walk(node.get("children", []))
                folders += sub_folders
                urls += sub_urls
            elif node.get("type") == "url":
                urls += 1
        return folders, urls

    for key in TREE_KEYS:
        counts[key] = walk(tree.get(key, []))
    return json.dumps(
        {
            key: {"folders": value[0], "bookmarks": value[1]}
            for key, value in counts.items()
        },
        ensure_ascii=False,
        indent=2,
    )


def default_firefox_db() -> Path:
    profiles_root = Path.home() / "AppData/Roaming/Mozilla/Firefox/Profiles"
    candidates = sorted(profiles_root.glob("*.default-release/places.sqlite"))
    if not candidates:
        candidates = sorted(profiles_root.glob("*.default*/places.sqlite"))
    if not candidates:
        raise FileNotFoundError("Could not find Firefox places.sqlite automatically.")
    return candidates[-1]


def default_chrome_bookmarks() -> Path:
    path = Path.home() / "AppData/Local/Google/Chrome/User Data/Default/Bookmarks"
    if not path.exists():
        raise FileNotFoundError("Could not find Chrome Bookmarks file automatically.")
    return path


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export Firefox bookmarks and write them into Chrome's Bookmarks file."
    )
    source = parser.add_mutually_exclusive_group(required=False)
    source.add_argument("--firefox-db", type=Path, help="Path to Firefox places.sqlite")
    source.add_argument("--firefox-html", type=Path, help="Path to Firefox exported bookmarks HTML")
    parser.add_argument(
        "--chrome-bookmarks",
        type=Path,
        help="Path to Chrome Bookmarks JSON file",
    )
    parser.add_argument(
        "--mode",
        choices=["folder", "replace-bar"],
        default="folder",
        help="folder: import under one folder in bookmark bar; replace-bar: replace bookmark bar with Firefox toolbar",
    )
    parser.add_argument(
        "--folder-name",
        default="Imported from Firefox",
        help="Folder name used in folder mode",
    )
    parser.add_argument(
        "--print-summary",
        action="store_true",
        help="Print a summary of the parsed Firefox bookmark tree",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse Firefox bookmarks and stop before writing Chrome file",
    )
    return parser


def main() -> int:
    parser = build_arg_parser()
    args = parser.parse_args()

    firefox_db = args.firefox_db
    firefox_html = args.firefox_html
    chrome_bookmarks = args.chrome_bookmarks

    try:
        if firefox_db is None and firefox_html is None:
            firefox_db = default_firefox_db()
        firefox_tree = load_firefox_tree(firefox_db, firefox_html)

        if args.print_summary or args.dry_run:
            print(summarize_tree(firefox_tree))

        if args.dry_run:
            return 0

        if chrome_bookmarks is None:
            chrome_bookmarks = default_chrome_bookmarks()

        backup = write_chrome_bookmarks(chrome_bookmarks, firefox_tree, args.mode, args.folder_name)
        print(f"Chrome bookmarks updated: {chrome_bookmarks}")
        print(f"Backup created: {backup}")
        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
