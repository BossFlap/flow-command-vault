"""Run from the repo root:  python -m unittest discover -s tests"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = ("main.py", "manager.py", "template_dialog.py", "db_init.py", "vault_paths.py", "theme.py", "plugin.json")


class PluginTest(unittest.TestCase):
    """Runs the plugin as Flow Launcher does: one process per JSON-RPC request."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(os.path.join(self.root, "Settings"))
        self.plugin = self.install("1.2.0")
        self.db = os.path.join(self.root, "Settings", "Plugins", "Command Vault", "vault.db")

    def install(self, version):
        folder = os.path.join(self.root, "Plugins", f"Command Vault-{version}")
        os.makedirs(folder)
        for name in SOURCES:
            shutil.copy(os.path.join(REPO, name), folder)
        return folder

    def rpc(self, method, *params, plugin=None, prelude=""):
        plugin = plugin or self.plugin
        main = os.path.join(plugin, "main.py")
        code = (f"import sys, runpy; sys.path.append({plugin!r})\n{prelude}\n"
                f"runpy.run_path({main!r}, None, '__main__')")
        p = subprocess.run(
            [sys.executable, "-B", "-c", code, json.dumps({"method": method, "parameters": params})],
            capture_output=True, encoding="utf-8", cwd=plugin,
        )
        self.assertEqual(p.stderr, "")  # Flow Launcher treats any stderr output as failure
        return json.loads(p.stdout) if p.stdout else None  # must be exactly one JSON value

    def titles(self, query):
        return [r["Title"] for r in self.rpc("query", query)["result"]]

    def add(self, db, title, command="x"):
        con = sqlite3.connect(db)
        cur = con.execute("INSERT INTO commands(category, title, command) VALUES ('Mine', ?, ?)", (title, command))
        con.commit()
        con.close()
        return cur.lastrowid

    def test_init_reports_success_and_stores_db_outside_plugin_folder(self):
        self.assertIn("First-time setup", self.titles("vlan")[0])
        msg = self.rpc("run_init")
        self.assertEqual(msg["method"], "Flow.Launcher.ShowMsg")
        self.assertIn("156", msg["parameters"][1])
        self.assertTrue(os.path.exists(self.db))
        self.assertFalse(os.path.exists(os.path.join(self.plugin, "vault.db")))

    def test_init_twice_does_not_duplicate(self):
        self.rpc("run_init")
        self.assertIn("156", self.rpc("run_init")["parameters"][1])

    def test_commands_survive_update(self):
        self.rpc("run_init")
        self.add(self.db, "keepme")
        new = self.install("1.2.1")
        shutil.rmtree(self.plugin)
        self.assertIn("keepme", self.rpc("query", "keepme", plugin=new)["result"][0]["Title"])

    def test_adopts_db_from_older_plugin_folder(self):
        self.rpc("run_init")
        old = self.install("1.1.2")
        legacy = os.path.join(old, "vault.db")
        os.replace(self.db, legacy)
        self.add(legacy, "legacycmd")
        self.assertIn("legacycmd", self.titles("legacycmd")[0])
        self.assertTrue(os.path.exists(legacy))
        self.assertEqual(os.listdir(os.path.dirname(self.db)).count("vault.db"), 1)

    def test_ignores_vault_db_of_other_plugins(self):
        other = os.path.join(self.root, "Plugins", "Other")
        os.makedirs(other)
        open(os.path.join(other, "vault.db"), "w").close()
        self.assertIn("First-time setup", self.titles("")[0])

    def test_all_words_must_match(self):
        self.rpc("run_init")
        for query in ("cisco trunk", "trunk cisco", "cis tru", "cat:cisco trunk"):
            results = self.rpc("query", query)["result"]
            self.assertTrue(0 < len(results) < 10, query)
            self.assertEqual({r["IcoPath"] for r in results}, {"Images/cisco.png"}, query)
        self.assertEqual(self.titles("cisco proxmox"), ["No commands found"])

    def test_odd_queries_do_not_crash(self):
        self.rpc("run_init")
        for query in ('"', 'a"b', "-", "*", "ssh -", "/var/log", "a:b", "%"):
            self.rpc("query", query)

    def copy(self, command, prelude, method="copy_command", arg="t"):
        self.rpc("run_init")
        cmd_id = self.add(self.db, "t", command)
        clip = os.path.join(self.root, "clip.txt")
        fake = (
            "import subprocess as sp\n"
            "class Clip:\n"
            "    def __init__(self, *a, **k): pass\n"
            f"    def communicate(self, data): open({clip!r}, 'wb').write(data)\n"
            f"{prelude}\n"
            "sp.Popen = Clip"
        )
        msg = self.rpc(method, cmd_id, arg, prelude=fake)
        if not os.path.exists(clip):
            return msg, None
        with open(clip, "rb") as f:
            return msg, f.read().decode("utf-16-le")

    @staticmethod
    def dialog(code, out=""):
        return f"sp.run = lambda *a, **k: sp.CompletedProcess(a, {code}, {out!r}, '')"

    def test_copy_plain_command_notifies(self):
        msg, clip = self.copy("uptime", "")
        self.assertEqual(clip, "uptime")
        self.assertIn("Copied!", msg["parameters"][0])

    def test_filled_template_is_copied(self):
        self.assertEqual(self.copy("show {iface}", self.dialog(0, "show Gi1"))[1], "show Gi1")

    def test_cancelled_template_copies_nothing(self):
        self.assertEqual(self.copy("show {iface}", self.dialog(10)), (None, None))

    def test_broken_dialog_copies_raw_command_and_says_so(self):
        msg, clip = self.copy("show {iface}", self.dialog(1))
        self.assertEqual(clip, "show {iface}")
        self.assertIn("not filled in", msg["parameters"][0])

    def test_percent_and_dollar_braces_are_literal(self):
        for command in ("curl -w '%{http_code}'", "echo ${HOME}"):
            self.assertEqual(self.copy(command, "sp.run = None")[1], command)

    def test_ctrl_c_copies_only_the_command(self):
        self.rpc("run_init")
        result = self.rpc("query", "vlan brief")["result"][0]
        self.assertEqual(result["CopyText"], "show vlan brief")
        self.assertIn("List all VLANs", result["Preview"]["Description"])

    def test_every_icon_exists(self):
        self.rpc("run_init")
        custom = self.add(self.db, "zzcustom")
        used = {"Images/icon.png"}
        for query in ("cat:cisco", "cat:linux", "cat:proxmox", "cat:ansible", "zzcustom"):
            used |= {r["IcoPath"] for r in self.rpc("query", query)["result"]}
        used |= {r["IcoPath"] for r in self.rpc("context_menu", custom)["result"]}
        self.assertEqual(len(used), 7)
        for icon in used:
            self.assertTrue(os.path.exists(os.path.join(REPO, icon)), icon)

    def menu(self, command):
        self.rpc("run_init")
        cmd_id = self.add(self.db, "t", command)
        return {m["Title"]: m["JsonRPCAction"] for m in self.rpc("context_menu", cmd_id)["result"]}

    def test_menu_offers_single_lines_and_unfilled_copy(self):
        menu = self.menu("interface {iface}\n no shutdown")
        self.assertEqual(menu["Copy line 2"]["parameters"][1], 1)
        self.assertEqual(menu["Copy without filling in"]["parameters"], ["interface {iface}\n no shutdown"])
        self.assertNotIn("Copy command", menu)
        self.assertEqual([t for t in self.menu("uptime") if t.startswith("Copy")], ["Copy command"])

    def test_copy_line(self):
        command = "interface {iface}\n no shutdown"
        self.assertEqual(self.copy(command, "sp.run = None", "copy_line", 1)[1], "no shutdown")

    def test_context_menu_passes_command_to_manager(self):
        self.rpc("run_init")
        menu = self.rpc("context_menu", 5)["result"]
        action = next(m["JsonRPCAction"] for m in menu if "Edit in Manager" in m["Title"])
        self.assertEqual(action, {"method": "open_manager", "parameters": [5], "dontHideAfterAction": False})


if __name__ == "__main__":
    unittest.main()
