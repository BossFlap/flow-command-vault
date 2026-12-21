"""
CommandVault - Flow Launcher Plugin
A 1Password-style command launcher with categories, fuzzy search,
favorites, and template variable support.

Author: Filip Ristevski
License: MIT
"""

import os
import re
import sqlite3
import subprocess
import sys
from typing import Any

# Bundle dependencies (lib/ folder) so the plugin works with Flow Launcher's
# embedded Python without requiring a separate pip install step.
_lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")
if _lib not in sys.path:
    sys.path.insert(0, _lib)

from flowlauncher import FlowLauncher, FlowLauncherAPI  # type: ignore

from vault_paths import DATA_DIR, DB_PATH, PLUGIN_DIR, migrate_legacy_db

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
ICON = "Images/icon.png"
ICON_STAR = "Images/icon_star.png"

# Not preceded by % or $, so curl's %{http_code} and shell ${VAR} stay literal.
VAR_PATTERN = re.compile(r"(?<![%$])\{([a-zA-Z0-9_]+)\}")

# Exit code template_dialog.py uses when the user cancels.
DIALOG_CANCELLED = 10

# Categories with their own icon; everything else uses Images/other.png
CATEGORY_ICONS = ("cisco", "linux", "proxmox", "ansible")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def _icon(row) -> str:
    name = row["category"].lower()
    return f"Images/{name if name in CATEGORY_ICONS else 'other'}.png"


def _db_ready() -> bool:
    """Return True if the vault database exists and the commands table is accessible."""
    if not os.path.exists(DB_PATH) and not migrate_legacy_db():
        return False
    try:
        with _db() as con:
            con.execute("SELECT 1 FROM commands LIMIT 1")
        return True
    except sqlite3.Error:
        return False


def _fts_ok(con: sqlite3.Connection) -> bool:
    try:
        con.execute("SELECT 1 FROM commands_fts LIMIT 1")
        return True
    except sqlite3.Error:
        return False


_OPERATORS = {
    # category
    "cat": "category", "c": "category", "category": "category",
    # subcategory
    "sub": "subcategory", "s": "subcategory", "subcategory": "subcategory",
    # tag
    "tag": "tag", "t": "tag",
    # favorites
    "fav": "favorites", "f": "favorites", "favorite": "favorites", "favorites": "favorites",
}

def _parse_query(raw: str) -> tuple[str, dict]:
    """
    Split a raw query into plain text + operator filters.

    Examples:
        "cat:cisco vlan"      → ("vlan", {"category": "cisco"})
        "fav: show mac"       → ("show mac", {"favorites": True})
        "tag:ccna sub:vlan"   → ("", {"tag": "ccna", "subcategory": "vlan"})
    """
    filters: dict = {}
    plain_tokens: list[str] = []

    for token in raw.split():
        if ":" in token:
            key, _, val = token.partition(":")
            key = key.lower().strip()
            val = val.strip()
            op = _OPERATORS.get(key)
            if op == "favorites":
                filters["favorites"] = True
            elif op and val:
                filters[op] = val
            else:
                plain_tokens.append(token)
        else:
            plain_tokens.append(token)

    return " ".join(plain_tokens), filters


def _search(query: str) -> list:
    """Every word must match (as a word prefix via FTS, else as a substring)."""
    raw = (query or "").strip()
    plain, filters = _parse_query(raw)
    words = plain.split()

    with _db() as con:
        conditions: list[str] = []
        params: list = []

        # ── Operator filters ──────────────────────────────────────────────
        if filters.get("favorites"):
            conditions.append("is_favorite = 1")
        if cat := filters.get("category"):
            conditions.append("category LIKE ?")
            params.append(f"%{cat}%")
        if sub := filters.get("subcategory"):
            conditions.append("subcategory LIKE ?")
            params.append(f"%{sub}%")
        if tag := filters.get("tag"):
            conditions.append("tags LIKE ?")
            params.append(f"%{tag}%")

        # ── Plain text search ─────────────────────────────────────────────
        if words:
            if _fts_ok(con) and not filters:
                # FTS5 only when no operator filters (avoids JOIN complexity)
                fts_q = " AND ".join('"' + w.replace('"', '""') + '"*' for w in words)
                try:
                    rows = con.execute(
                        "SELECT c.* FROM commands_fts f "
                        "JOIN commands c ON c.id = f.rowid "
                        "WHERE commands_fts MATCH ? "
                        "ORDER BY c.is_favorite DESC, rank LIMIT 50",
                        [fts_q],
                    ).fetchall()
                    if rows:
                        return rows
                except sqlite3.Error:
                    pass

            # LIKE fallback
            text_cond = (
                "(title LIKE ? OR command LIKE ? OR description LIKE ? "
                " OR tags LIKE ? OR category LIKE ? OR subcategory LIKE ?)"
            )
            for w in words:
                conditions.append(text_cond)
                params += [f"%{w}%"] * 6

        # ── Build final query ─────────────────────────────────────────────
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        return con.execute(
            f"SELECT * FROM commands {where} "
            "ORDER BY is_favorite DESC, category ASC, subcategory ASC, title ASC "
            "LIMIT 50",
            params,
        ).fetchall()


def _path(row) -> str:
    return " \u203a ".join(p for p in (row["category"], row["subcategory"]) if p)


def _format_title(row) -> str:
    return ("\u2605  " if row["is_favorite"] else "") + row["title"]


def _format_subtitle(row) -> str:
    command = row["command"].replace("\n", " \u21b5 ")
    return f"{command}   \u00b7   {_path(row)}"


def _format_preview(row) -> str:
    """Text for Flow Launcher's preview panel (F1)."""
    parts = [row["command"], row["description"], _path(row)]
    if row["tags"]:
        parts.append("Tags: " + row["tags"].replace(",", ", "))
    parts.append("Enter  copy\nCtrl+C  copy as is\n\u2192  more actions")
    return "\n\n".join(p for p in parts if p)


def _action(title: str, subtitle: str, icon: str, method: str, *params, keep_open: bool = False) -> dict:
    return {
        "Title": title,
        "SubTitle": subtitle,
        "IcoPath": icon,
        "JsonRPCAction": {"method": method, "parameters": list(params), "dontHideAfterAction": keep_open},
    }


def _set_clipboard(text: str) -> None:
    """Copy text to Windows clipboard using clip.exe."""
    p = subprocess.Popen(
        ["clip"],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    p.communicate(text.encode("utf-16-le"))


def _notify(title: str, subtitle: str) -> None:
    FlowLauncherAPI.show_msg(title, subtitle, os.path.join(PLUGIN_DIR, ICON))


def _tkinter_available() -> bool:
    """Flow Launcher's own embedded Python ships without tkinter."""
    try:
        import tkinter  # noqa: F401
        return True
    except ImportError:
        return False


def _expand_template(command: str, title: str) -> tuple[str | None, bool]:
    """
    Show a tkinter dialog to fill in {variable} placeholders.

    Returns (command, filled). command is None if the user cancelled; filled is
    False if the dialog could not be shown and the command is returned as is.
    """
    if not VAR_PATTERN.search(command):
        return command, True

    import json as _json

    dialog = os.path.join(PLUGIN_DIR, "template_dialog.py")
    payload = _json.dumps({"command": command, "title": title})

    try:
        result = subprocess.run(
            [sys.executable, dialog, payload],
            capture_output=True, encoding="utf-8", timeout=120,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
    except subprocess.TimeoutExpired:
        return None, False  # left open too long: treat as cancelled
    except OSError:
        return command, False

    if result.returncode == 0 and result.stdout:
        return result.stdout, True
    if result.returncode == DIALOG_CANCELLED:
        return None, False
    return command, False


def _toggle_favorite(cmd_id: int) -> None:
    with _db() as con:
        con.execute(
            "UPDATE commands "
            "SET is_favorite = CASE WHEN is_favorite=1 THEN 0 ELSE 1 END, "
            "    updated_at = datetime('now') "
            "WHERE id = ?",
            (cmd_id,),
        )
        con.commit()


# ---------------------------------------------------------------------------
# Plugin class
# ---------------------------------------------------------------------------
class CommandVault(FlowLauncher):

    def query(self, query: str) -> list[dict[str, Any]]:
        q = query.strip()

        # Special command: initialize the database
        if q in (":init", ":setup", ":initialize"):
            if _db_ready():
                return [
                    {
                        "Title": "\u2713  Command Vault is already initialized",
                        "SubTitle": f"Database ready at {DB_PATH}  \u00b7  Use :manage to add commands",
                        "IcoPath": ICON,
                        "JsonRPCAction": {
                            "method": "noop",
                            "parameters": [],
                            "dontHideAfterAction": True,
                        },
                    }
                ]
            return [
                {
                    "Title": "\u2699  Initialize Command Vault",
                    "SubTitle": "Press Enter to create the database and load 150+ built-in commands (Cisco, Linux, Proxmox, Ansible)",
                    "IcoPath": ICON,
                    "JsonRPCAction": {
                        "method": "run_init",
                        "parameters": [],
                        "dontHideAfterAction": False,
                    },
                }
            ]

        # Database not yet initialized — guide the user
        if not _db_ready():
            return [
                {
                    "Title": "\u2699  Command Vault — First-time setup required",
                    "SubTitle": "Type  cv :init  and press Enter to create the database and load built-in commands",
                    "IcoPath": ICON,
                    "JsonRPCAction": {
                        "method": "noop",
                        "parameters": [],
                        "dontHideAfterAction": True,
                    },
                }
            ]

        # Special command: open the GUI manager
        if q in (":manage", ":manager", ":edit", ":gui"):
            return [
                {
                    "Title": "Open Command Vault Manager",
                    "SubTitle": "Add, edit, delete and organize your commands in a GUI",
                    "IcoPath": ICON,
                    "JsonRPCAction": {
                        "method": "open_manager",
                        "parameters": [],
                        "dontHideAfterAction": True,
                    },
                }
            ]

        rows = _search(query)
        if not rows:
            return [
                {
                    "Title": "No commands found",
                    "SubTitle": (
                        "cv [text]  ·  cat:cisco  ·  sub:vlan  ·  tag:ccna  ·  fav:  ·  :manage"
                    ),
                    "IcoPath": ICON,
                    "JsonRPCAction": {
                        "method": "noop",
                        "parameters": [],
                        "dontHideAfterAction": True,
                    },
                }
            ]

        results = []
        for r in rows:
            results.append(
                {
                    "Title": _format_title(r),
                    "SubTitle": _format_subtitle(r),
                    "IcoPath": _icon(r),
                    # What Ctrl+C copies. Without it Flow Launcher copies the subtitle.
                    "CopyText": r["command"],
                    "Preview": {
                        "PreviewImagePath": os.path.join(PLUGIN_DIR, _icon(r)),
                        "Description": _format_preview(r),
                    },
                    "JsonRPCAction": {
                        "method": "copy_command",
                        "parameters": [r["id"], r["title"]],
                        "dontHideAfterAction": False,
                    },
                    "ContextData": r["id"],
                }
            )
        return results

    def context_menu(self, data: Any) -> list[dict[str, Any]]:
        cmd_id = int(data) if data else None
        if not cmd_id:
            return []

        with _db() as con:
            row = con.execute(
                "SELECT * FROM commands WHERE id = ?", (cmd_id,)
            ).fetchone()

        if not row:
            return []

        command, title, icon = row["command"], row["title"], _icon(row)
        one_line = command.replace("\n", " \u21b5 ")
        lines = [line.strip() for line in command.splitlines() if line.strip()]

        if VAR_PATTERN.search(command):
            menu = [
                _action("Fill in and copy", one_line, icon, "copy_command", cmd_id, title),
                _action("Copy without filling in", one_line, icon, "copy_text", command),
            ]
        else:
            menu = [_action("Copy command", one_line, icon, "copy_command", cmd_id, title)]
        if len(lines) > 1:
            menu += [_action(f"Copy line {i}", line, icon, "copy_line", cmd_id, i - 1)
                     for i, line in enumerate(lines, 1)]
        menu += [
            _action("Remove from favorites" if row["is_favorite"] else "Add to favorites",
                    "Favorites are listed first", ICON_STAR, "toggle_favorite", cmd_id, keep_open=True),
            _action("Edit in Manager", "Change this command", ICON, "open_manager", cmd_id),
            _action("Open vault folder", DATA_DIR, ICON, "open_vault_folder"),
        ]
        return menu

    # ---- Actions -----------------------------------------------------------

    def copy_command(self, cmd_id: int, title: str) -> None:
        with _db() as con:
            row = con.execute(
                "SELECT * FROM commands WHERE id = ?", (cmd_id,)
            ).fetchone()
        if not row:
            return
        self._copy(row["command"], title)

    def copy_line(self, cmd_id: int, index: int) -> None:
        """Copy one line of a multi-line command, asking only for its own variables."""
        with _db() as con:
            row = con.execute("SELECT title, command FROM commands WHERE id = ?", (cmd_id,)).fetchone()
        lines = [line.strip() for line in row["command"].splitlines() if line.strip()] if row else []
        if index < len(lines):
            self._copy(lines[index], row["title"])

    def copy_text(self, text: str) -> None:
        _set_clipboard(text)
        self._copied(text)

    def _copy(self, command: str, title: str) -> None:
        cmd, filled = _expand_template(command, title)
        if cmd is None:
            return
        _set_clipboard(cmd)
        self._copied(cmd, "\u2713  Copied!" if filled else "Copied with {variables} not filled in")

    @staticmethod
    def _copied(text: str, message: str = "\u2713  Copied!") -> None:
        _notify(message, text if len(text) <= 60 else text[:57] + "\u2026")

    def toggle_favorite(self, cmd_id: int) -> None:
        _toggle_favorite(cmd_id)

    def open_vault_folder(self) -> None:
        subprocess.Popen(["explorer", DATA_DIR])

    def open_manager(self, cmd_id: int | None = None) -> None:
        if not _tkinter_available():
            _notify(
                "Manager needs a full Python install",
                "Install Python from python.org or winget, then select it in Flow Launcher's settings.",
            )
            return
        manager = os.path.join(PLUGIN_DIR, "manager.py")
        args = ["--edit", str(cmd_id)] if cmd_id else []
        subprocess.Popen(
            [sys.executable, manager, *args],
            creationflags=subprocess.DETACHED_PROCESS,
        )

    def run_init(self) -> None:
        import db_init as _db_init
        try:
            count = _db_init.init_db(drop_existing=False)
        except Exception as e:
            _notify("\u2717  Init failed", str(e))
            return
        _notify("\u2713  Vault ready!", f"{count} commands loaded. Start typing to search.")

    def noop(self) -> None:
        pass


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    CommandVault()
