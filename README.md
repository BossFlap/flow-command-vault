# Command Vault

A [Flow Launcher](https://www.flowlauncher.com/) plugin that works like a 1Password-style command launcher.

Press your hotkey, type a keyword, and instantly find and copy commands for Cisco IOS, Linux, Proxmox, and Ansible — with full-text search, favorites, template variable support, and a built-in GUI manager.

## Features

- **Structured library** — commands organized by category and subcategory (Cisco › VLAN, Linux › SSH, Proxmox › Cluster, Ansible › Playbook, …)
- **Full-text search** — FTS5 searches title, command, description, and tags simultaneously
- **Favorites** — star frequently used commands, they appear first when the query is empty
- **Template variables** — commands like `show interfaces {iface}` prompt for values before copying
- **Quick copy** — Enter, Ctrl+C or a single line, all from the keyboard
- **GUI Manager** — built-in editor to add, edit, duplicate and delete commands (`cv :manage`)
- **Context menu** — toggle favorite, copy, open vault folder
- **SQLite backend** — fully editable database, version-controllable, no cloud dependency
- **156 built-in commands** across Cisco, Linux, Proxmox and Ansible

## Requirements

- [Flow Launcher](https://www.flowlauncher.com/) 1.17+
- Python 3.10+ with tkinter — Flow Launcher's built-in Python does not include it, so the GUI manager and template prompts need a full install, selected in Flow Launcher's settings:
  ```
  winget install Python.Python.3.12 --source winget
  ```

## Installation

### From GitHub Release (recommended)

1. Download `CommandVault-1.2.0.zip` from [Releases](https://github.com/BossFlap/flow-command-vault/releases)
2. Extract the folder to `%APPDATA%\FlowLauncher\Plugins\`
3. Restart Flow Launcher
4. Type `cv :init` in Flow Launcher and press **Enter** to create the database and load all built-in commands

### From Source

```bash
git clone https://github.com/BossFlap/flow-command-vault
cd flow-command-vault

xcopy /E /I . "%APPDATA%\FlowLauncher\Plugins\CommandVault-1.2.0"
cd "%APPDATA%\FlowLauncher\Plugins\CommandVault-1.2.0"

pip install -r requirements.txt
```

Then restart Flow Launcher and type `cv :init` to initialize the database.

### Updating from 1.1.2 or earlier

Older versions stored your commands inside the plugin folder, which Flow Launcher deletes when it updates a plugin. **Before updating, open `cv :manage` and use Export**, then run `cv :init` and Import afterwards (the import adds to the built-in commands, so delete duplicates or export only your own).

From 1.2.0 on, `vault.db` lives in `%APPDATA%\FlowLauncher\Settings\Plugins\Command Vault\` and survives updates.

## Usage

| Query | Result |
|-------|--------|
| `cv :init` | Initialize the database and load all built-in commands |
| `cv` | Shows all favorites first |
| `cv vlan` | All VLAN-related commands |
| `cv cisco trunk` | Cisco trunk commands |
| `cv show mac` | Any command matching "show mac" |
| `cv proxmox ceph` | Ceph-related Proxmox commands |
| `cv ansible check` | Ansible dry-run commands |
| `cv :manage` | Open the GUI manager |

Every word must match, so more words narrow the search.

| Key | Action |
|-----|--------|
| `Enter` | Copy the command, asking for template values first |
| `Ctrl+C` | Copy the command as is, without asking |
| `→` or `Shift+Enter` | More actions: copy a single line, copy without filling in, favorite, edit |
| `F1` | Preview the full command, description and tags |

### Open it with one hotkey

To jump straight into your vault from anywhere, like 1Password's Quick Access:

1. Open Flow Launcher **Settings → Hotkey → Custom Query Hotkeys** and add one
2. Pick a hotkey, for example `Ctrl+Alt+V`
3. Enter `cv ` as the query (with the space at the end)

Then: hotkey, type a few letters, `Enter`.

### Template variables

Commands containing `{variable}` will prompt for input before copying:

```
show interfaces {iface}
→ prompts: "Value for iface"
→ copies:  show interfaces Gi1/0/1
```

Press **Esc** to cancel without copying. `%{name}` and `${name}` are left alone, so curl formats and shell variables work.

### GUI Manager

Type `cv :manage` in Flow Launcher to open the built-in editor:

- Search as you type, move with the arrow keys, press `Enter` to copy
- Add, edit, duplicate, delete and favorite commands
- Import and export as JSON

| Key | Action |
|-----|--------|
| `Enter` or double-click | Copy, asking for template values first |
| `Ctrl+C` | Copy as is |
| `Ctrl+N` / `Ctrl+E` / `Ctrl+D` | New / edit / duplicate |
| `Del` | Delete (when the list has focus) |
| `Ctrl+F` / `Esc` | Jump to search / clear it |

## Built-in categories

| Category | Subcategories | Commands |
|----------|---------------|----------|
| Cisco | VLAN, MAC, ARP, Interfaces, Routing, STP, Port-Channel, ACL, NAT, System | 58 |
| Linux | Disk, Network, System, Files, SSH | 43 |
| Proxmox | VM, Container, Storage, Cluster, Backup | 33 |
| Ansible | Playbook, Ad-hoc, Inventory, Galaxy, Vault | 22 |

## Adding your own commands

Use the built-in GUI (`cv :manage`) or edit `vault.db` directly (context menu → Open vault folder) with [DB Browser for SQLite](https://sqlitebrowser.org/).

| Column | Type | Description |
|--------|------|-------------|
| `category` | TEXT | Top-level group (e.g. "Cisco") |
| `subcategory` | TEXT | Sub-group (e.g. "VLAN") |
| `title` | TEXT | Display name |
| `command` | TEXT | The command (use `{var}` for templates) |
| `description` | TEXT | Short explanation (shown as subtitle) |
| `tags` | TEXT | Comma-separated keywords |
| `is_favorite` | INTEGER | 1 = appears first on empty query |

To reset the database to built-in defaults (deletes your own commands):

```bash
python db_init.py --reset
```

## License

MIT — see [LICENSE](LICENSE)
