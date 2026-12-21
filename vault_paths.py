"""
vault_paths.py  --  where vault.db lives

Flow Launcher installs every plugin version into its own folder and deletes the
old one after an update, so the database must not be stored next to the code.
It goes into Flow Launcher's settings folder for this plugin instead:

    <FlowLauncher data>/Settings/Plugins/Command Vault/vault.db

When the plugin is not running from a Flow Launcher Plugins folder (e.g. a git
checkout), the database stays next to the code.
"""

import glob
import json
import os
import sqlite3

PLUGIN_ID = "19132E4B-9100-4E97-BDD2-92415B78D23D"
PLUGIN_NAME = "Command Vault"
PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))


def resolve_data_dir(plugin_dir: str) -> str:
    plugins_dir = os.path.dirname(plugin_dir)
    settings_dir = os.path.join(os.path.dirname(plugins_dir), "Settings")
    if os.path.basename(plugins_dir).lower() == "plugins" and os.path.isdir(settings_dir):
        return os.path.join(settings_dir, "Plugins", PLUGIN_NAME)
    return plugin_dir


DATA_DIR = resolve_data_dir(PLUGIN_DIR)
DB_PATH = os.path.join(DATA_DIR, "vault.db")


def _is_command_vault(folder: str) -> bool:
    try:
        with open(os.path.join(folder, "plugin.json"), encoding="utf-8-sig") as f:
            return json.load(f).get("ID", "").upper() == PLUGIN_ID
    except (OSError, ValueError, AttributeError):
        return False


def _copy_db(src: str, dst: str) -> None:
    """Copy via SQLite's backup API (includes WAL content), then swap into place."""
    tmp = f"{dst}.{os.getpid()}.tmp"
    try:
        source = sqlite3.connect(src)
        target = sqlite3.connect(tmp)
        try:
            source.execute("SELECT 1 FROM commands LIMIT 1")
            source.backup(target)
        finally:
            target.close()
            source.close()
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def migrate_legacy_db(plugin_dir: str = PLUGIN_DIR, db_path: str = DB_PATH) -> bool:
    """
    Adopt a vault.db left in a plugin folder by v1.1.2 or earlier.

    Looks in this plugin folder and in other Command Vault folders beside it, and
    takes the most recently changed one. The original file is left untouched.
    """
    if os.path.exists(db_path) or os.path.dirname(db_path) == plugin_dir:
        return False

    siblings = glob.glob(os.path.join(glob.escape(os.path.dirname(plugin_dir)), "*", "vault.db"))
    candidates = [p for p in siblings if _is_command_vault(os.path.dirname(p))]
    candidates.sort(key=os.path.getmtime, reverse=True)

    for src in candidates:
        try:
            os.makedirs(os.path.dirname(db_path), exist_ok=True)
            _copy_db(src, db_path)
            return True
        except (OSError, sqlite3.Error):
            continue
    return False
