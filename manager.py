"""
Command Vault Manager  —  GUI editor for vault.db
Launch: python manager.py  |  Flow Launcher: cv :manage
"""

import argparse
import json
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import template_dialog
import theme as t
from theme import GREEN
from vault_paths import DB_PATH

# ── DB helpers ────────────────────────────────────────────────────────────────
def _db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con

def fetch_categories():
    with _db() as con:
        rows = con.execute("SELECT category, COUNT(*) as cnt FROM commands GROUP BY category ORDER BY category").fetchall()
        total = con.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
    return total, rows

def fetch_commands(search="", category=None, favorites_only=False):
    with _db() as con:
        conditions, params = [], []
        for word in search.split():
            conditions.append("(title LIKE ? OR command LIKE ? OR description LIKE ? OR tags LIKE ? "
                              "OR category LIKE ? OR subcategory LIKE ?)")
            params += [f"%{word}%"] * 6
        if category:
            conditions.append("category = ?")
            params.append(category)
        if favorites_only:
            conditions.append("is_favorite = 1")
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        return con.execute(
            # While searching, title and command matches come before the rest
            f"SELECT * FROM commands {where} ORDER BY (title LIKE ? OR command LIKE ?) DESC, "
            "is_favorite DESC, category, subcategory, title",
            params + [f"%{search.strip()}%"] * 2
        ).fetchall()

def insert_cmd(d):
    with _db() as con:
        cur = con.execute(
            "INSERT INTO commands(category,subcategory,title,command,description,tags,is_favorite) VALUES(?,?,?,?,?,?,?)",
            (d["category"], d["subcategory"], d["title"], d["command"], d["description"], d["tags"], 1 if d["is_favorite"] else 0)
        )
        con.commit()
        return cur.lastrowid

def update_cmd(cmd_id, d):
    with _db() as con:
        con.execute(
            "UPDATE commands SET category=?,subcategory=?,title=?,command=?,description=?,tags=?,is_favorite=?,updated_at=datetime('now') WHERE id=?",
            (d["category"], d["subcategory"], d["title"], d["command"], d["description"], d["tags"], 1 if d["is_favorite"] else 0, cmd_id)
        )
        con.commit()

def delete_cmd(cmd_id):
    with _db() as con:
        con.execute("DELETE FROM commands WHERE id=?", (cmd_id,))
        con.commit()

def toggle_fav(cmd_id):
    with _db() as con:
        con.execute("UPDATE commands SET is_favorite=CASE WHEN is_favorite=1 THEN 0 ELSE 1 END WHERE id=?", (cmd_id,))
        con.commit()

# ── Toast notification ────────────────────────────────────────────────────────
class Toast(tk.Toplevel):
    def __init__(self, parent, message, color=GREEN):
        super().__init__(parent)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=t.HOVER)
        t.label(self, message if len(message) <= 60 else message[:59] + "…", 10, color,
                padx=18, pady=10).pack()

        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + parent.winfo_height() - self.winfo_reqheight() - 24
        self.geometry(f"+{x}+{y}")
        self.after(1800, self.destroy)

# ── Command dialog ────────────────────────────────────────────────────────────
class CommandDialog(tk.Toplevel):
    def __init__(self, parent, title="New command", data=None, prefill_category=None):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.result = None
        self.configure(bg=t.BG, highlightthickness=1, highlightbackground=t.BORDER, highlightcolor=t.BORDER)
        self.resizable(False, False)
        self.transient(parent)

        d = dict(data or {})
        if prefill_category and not d.get("category"):
            d["category"] = prefill_category
        first = self._build(d)

        self.bind("<Escape>", lambda _: self.destroy())
        self.bind("<Control-Return>", lambda _: self._save())
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_reqheight()) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        self.wait_visibility()
        self.grab_set()
        first.focus_set()
        self.wait_window()

    def _field(self, parent, name, value, hint=""):
        row = tk.Frame(parent, bg=t.BG)
        row.pack(fill="x", pady=(12, 3))
        t.label(row, name).pack(side="left")
        t.label(row, hint).pack(side="right")
        var = tk.StringVar(self, value=value or "")
        frame, entry = t.entry(parent, var)
        frame.pack(fill="x")
        return var, entry

    def _build(self, d):
        body = tk.Frame(self, bg=t.BG, padx=24, pady=20)
        body.pack(fill="both", expand=True)
        t.label(body, self.title(), 14, t.FG, bold=True).pack(fill="x")

        self.v_title, first = self._field(body, "Title", d.get("title"))

        row = tk.Frame(body, bg=t.BG)
        row.pack(fill="x")
        left, right = tk.Frame(row, bg=t.BG), tk.Frame(row, bg=t.BG)
        left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        right.pack(side="left", fill="x", expand=True)
        self.v_cat, _ = self._field(left, "Category", d.get("category"))
        self.v_sub, _ = self._field(right, "Subcategory", d.get("subcategory"), "optional")

        row = tk.Frame(body, bg=t.BG)
        row.pack(fill="x", pady=(12, 3))
        t.label(row, "Command").pack(side="left")
        t.label(row, "{name} asks for a value when copying").pack(side="right")
        self.t_cmd = t.text(body, height=6, width=68, wrap="none")
        self.t_cmd.pack(fill="x")
        self.t_cmd.insert("1.0", d.get("command", ""))

        self.v_desc, _ = self._field(body, "Description", d.get("description"), "optional")
        self.v_tags, _ = self._field(body, "Tags", d.get("tags"), "comma-separated, optional")

        row = tk.Frame(body, bg=t.BG)
        row.pack(fill="x", pady=(20, 0))
        self.v_fav = tk.BooleanVar(self, value=bool(d.get("is_favorite", 0)))
        tk.Checkbutton(row, text=" Favorite", variable=self.v_fav, bg=t.BG, fg=t.FG,
                       activebackground=t.BG, activeforeground=t.FG, selectcolor=t.SURFACE,
                       font=(t.UI, 10), relief="flat", bd=0, highlightthickness=0,
                       cursor="hand2").pack(side="left")
        t.button(row, "Save", self._save, "primary", padx=26).pack(side="right")
        t.button(row, "Cancel", self.destroy).pack(side="right", padx=8)
        t.label(row, "Ctrl+Enter  save").pack(side="right", padx=8)
        return first

    def _save(self):
        cat   = self.v_cat.get().strip()
        title = self.v_title.get().strip()
        cmd   = self.t_cmd.get("1.0", "end").strip()
        if not cat or not title or not cmd:
            messagebox.showwarning("Missing fields",
                "Title, Category and Command are required.", parent=self)
            return
        self.result = {
            "category":    cat,
            "subcategory": self.v_sub.get().strip(),
            "title":       title,
            "command":     cmd,
            "description": self.v_desc.get().strip(),
            "tags":        self.v_tags.get().strip(),
            "is_favorite": self.v_fav.get(),
        }
        self.destroy()

# ── Main window ───────────────────────────────────────────────────────────────
class VaultManager(tk.Tk):
    """Sidebar (categories)  |  list (search results)  |  details of the selected command."""

    def __init__(self):
        super().__init__()
        self.title("Command Vault")
        self.geometry("1160x700")
        self.minsize(980, 560)
        self.configure(bg=t.BG)
        t.set_window_icon(self)
        t.style_tree(self)

        self.images = t.load_images()
        self._active_category = None  # None = All
        self._favs_only = False
        self._sort_col = None
        self._sort_rev = False

        self._build()
        self.full_refresh()

        self.bind("<Control-n>", lambda _: self.cmd_add())
        self.bind("<Control-e>", lambda _: self.cmd_edit())
        self.bind("<Control-d>", lambda _: self.cmd_duplicate())
        self.bind("<Control-f>", lambda _: self._focus_search())
        self.bind("<Control-c>", self._on_ctrl_c)
        self.bind("<Return>",    lambda _: self.cmd_copy())
        self.bind("<Delete>",    self._on_delete)
        self.bind("<Escape>",    lambda _: self._focus_search(clear=True))
        self.bind("<F5>",        lambda _: self.full_refresh())
        self.search.bind("<Down>", lambda _: self._move(1))
        self.search.bind("<Up>",   lambda _: self._move(-1))
        self.search.focus_set()

    # ── Layout ───────────────────────────────────────────────────────────────
    def _build(self):
        # Sidebar
        side = tk.Frame(self, bg=t.SIDEBAR, width=210)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        logo = tk.Frame(side, bg=t.SIDEBAR, padx=16, pady=18)
        logo.pack(fill="x")
        tk.Label(logo, image=self.images["icon"], bg=t.SIDEBAR).pack(side="left")
        t.label(logo, "Command Vault", 12, t.FG, bold=True).pack(side="left", padx=8)
        self.sidebar_frame = tk.Frame(side, bg=t.SIDEBAR)
        self.sidebar_frame.pack(fill="both", expand=True)
        tools = tk.Frame(side, bg=t.SIDEBAR, padx=8, pady=10)
        tools.pack(fill="x")
        t.button(tools, "Import", self.cmd_import, "quiet").pack(side="left")
        t.button(tools, "Export", self.cmd_export, "quiet").pack(side="left")

        # Details
        self.detail = tk.Frame(self, bg=t.BG, width=350, padx=22, pady=20)
        self.detail.pack(side="right", fill="y")
        self.detail.pack_propagate(False)
        tk.Frame(self, bg=t.BORDER, width=1).pack(side="right", fill="y")

        # Search + list
        main = tk.Frame(self, bg=t.BG)
        main.pack(side="left", fill="both", expand=True)
        top = tk.Frame(main, bg=t.BG, padx=14, pady=14)
        top.pack(fill="x")
        t.button(top, "+  New", self.cmd_add, "primary").pack(side="right", fill="y", padx=(10, 0))
        self.v_search = tk.StringVar(self)
        self.v_search.trace_add("write", lambda *_: self.refresh_table(keep_selection=False))
        frame, self.search = t.entry(top, self.v_search)
        t.label(frame, "Ctrl+F", bg=t.SURFACE).pack(side="right", padx=10)
        t.label(frame, "Search", bg=t.SURFACE).pack(side="left", padx=(10, 0), before=self.search)
        frame.pack(side="left", fill="x", expand=True)

        self.lbl_status = t.label(main, "", padx=16, pady=8)
        self.lbl_status.pack(side="bottom", fill="x")

        table = tk.Frame(main, bg=t.BG)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=("command", "group", "fav"), show="tree headings",
                                 selectmode="browse", style="Vault.Treeview")
        for col, text, width, stretch in (("#0", "Title", 235, True), ("command", "Command", 220, True),
                                          ("group", "Group", 95, False), ("fav", "", 34, False)):
            self.tree.heading(col, text=text, anchor="w", command=lambda c=col: self._sort(c))
            self.tree.column(col, width=width, minwidth=30, stretch=stretch, anchor="w")
        vsb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview,
                            style="Vault.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.refresh_detail())
        self.tree.bind("<Double-1>", lambda e: self.tree.identify_row(e.y) and self.cmd_copy())

    # ── Sidebar ───────────────────────────────────────────────────────────────
    def _sidebar_btn(self, text, count, image, active, on_click):
        bg = t.SELECTED if active else t.SIDEBAR
        row = tk.Frame(self.sidebar_frame, bg=bg, cursor="hand2", padx=10, pady=7)
        row.pack(fill="x", padx=8, pady=1)
        parts = [
            tk.Label(row, image=self.images[image], bg=bg),
            t.label(row, text, 10, t.FG, bg=bg),
            t.label(row, str(count), 9, bg=bg),
        ]
        parts[0].pack(side="left")
        parts[1].pack(side="left", padx=8)
        parts[2].pack(side="right")

        def paint(color):
            for w in (row, *parts):
                w.config(bg=color)

        for w in (row, *parts):
            w.bind("<Button-1>", lambda _: on_click())
            if not active:
                w.bind("<Enter>", lambda _: paint(t.SURFACE))
                w.bind("<Leave>", lambda _: paint(t.SIDEBAR))

    def _filter(self, category=None, favorites=False):
        self._active_category = category
        self._favs_only = favorites
        self.full_refresh()

    def refresh_sidebar(self):
        for w in self.sidebar_frame.winfo_children():
            w.destroy()
        total, cats = fetch_categories()
        favs = len(fetch_commands(favorites_only=True))
        cat = self._active_category
        self._sidebar_btn("All commands", total, "icon", cat is None and not self._favs_only, self._filter)
        self._sidebar_btn("Favorites", favs, "icon_star", self._favs_only,
                          lambda: self._filter(favorites=True))
        t.label(self.sidebar_frame, "Categories", padx=18).pack(fill="x", pady=(18, 6))
        for row in cats:
            name = row["category"]
            self._sidebar_btn(name, row["cnt"], t.icon_name(name), cat == name,
                              lambda n=name: self._filter(n))

    # ── List ──────────────────────────────────────────────────────────────────
    def refresh_table(self, keep_selection=True):
        rows = fetch_commands(search=self.v_search.get(), category=self._active_category,
                              favorites_only=self._favs_only)
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            self.tree.insert("", "end", iid=str(r["id"]), text="  " + r["title"],
                             image=self.images[t.icon_name(r["category"])],
                             values=(r["command"].replace("\n", " ↵ "), r["subcategory"] or "",
                                     "★" if r["is_favorite"] else ""))
        if self._sort_col:
            self._apply_sort()

        # While typing, always select the top hit so Enter copies it
        children = self.tree.get_children()
        if keep_selection and selected and self.tree.exists(selected[0]):
            self._select(selected[0])
        elif children:
            self._select(children[0])
        self.refresh_detail()
        self.lbl_status.config(text=f"{len(rows)} command{'' if len(rows) == 1 else 's'}")

    def full_refresh(self):
        self.refresh_sidebar()
        self.refresh_table()

    def _selected_id(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _select(self, iid):
        iid = str(iid)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)

    def _move(self, step):
        """Arrow keys in the search box move through the list."""
        rows, sel = self.tree.get_children(), self.tree.selection()
        if rows:
            i = rows.index(sel[0]) + step if sel else 0
            self._select(rows[max(0, min(i, len(rows) - 1))])
        return "break"

    def _sort(self, col):
        self._sort_rev = self._sort_col == col and not self._sort_rev
        self._sort_col = col
        self._apply_sort()

    def _apply_sort(self):
        col = self._sort_col
        key = (lambda k: self.tree.item(k, "text").lower()) if col == "#0" else (
            lambda k: self.tree.set(k, col).lower())
        for i, k in enumerate(sorted(self.tree.get_children(), key=key, reverse=self._sort_rev)):
            self.tree.move(k, "", i)

    # ── Details ───────────────────────────────────────────────────────────────
    def _selected_row(self):
        cmd_id = self._selected_id()
        if not cmd_id:
            return None
        with _db() as con:
            row = con.execute("SELECT * FROM commands WHERE id=?", (cmd_id,)).fetchone()
        return dict(row) if row else None

    def refresh_detail(self):
        for w in self.detail.winfo_children():
            w.destroy()
        r = self._selected_row()
        if not r:
            t.label(self.detail, "No commands found", 12, t.FG, bold=True).pack(fill="x")
            t.label(self.detail, "Try fewer words, or press Ctrl+N\nto add a new command.", 10,
                    justify="left").pack(fill="x", pady=6)
            return

        tk.Label(self.detail, image=self.images[t.icon_name(r["category"]) + "_large"],
                 bg=t.BG).pack(anchor="w")
        t.label(self.detail, r["title"], 15, t.FG, bold=True, wraplength=300,
                justify="left").pack(fill="x", pady=(12, 0))
        path = r["category"] + (f"  ›  {r['subcategory']}" if r["subcategory"] else "")
        t.label(self.detail, path, 10).pack(fill="x", pady=(2, 14))

        lines = sum(1 + len(line) // 28 for line in r["command"].split("\n"))
        box = t.text(self.detail, height=min(lines, 9), width=10, wrap="char")
        box.pack(fill="x")
        template_dialog.show_command(box, r["command"])
        has_vars = template_dialog.VAR_PATTERN.search(r["command"])
        t.button(self.detail, "Fill in and copy" if has_vars else "Copy command", self.cmd_copy,
                 "primary", pady=9).pack(fill="x", pady=(10, 0))

        for name, value in (("Description", r["description"]), ("Tags", (r["tags"] or "").replace(",", ",  "))):
            if value:
                t.label(self.detail, name).pack(fill="x", pady=(16, 2))
                t.label(self.detail, value, 10, t.FG, wraplength=300, justify="left").pack(fill="x")

        t.label(self.detail, "Enter  copy      Ctrl+C  copy as is      Ctrl+E  edit").pack(
            side="bottom", fill="x", pady=(12, 0))
        bar = tk.Frame(self.detail, bg=t.BG)
        bar.pack(side="bottom", fill="x")
        for i, (text, command, kind) in enumerate((
            ("Edit", self.cmd_edit, "normal"),
            ("Duplicate", self.cmd_duplicate, "normal"),
            ("Remove favorite" if r["is_favorite"] else "Add favorite", self.cmd_fav, "normal"),
            ("Delete", self.cmd_delete, "danger"),
        )):
            t.button(bar, text, command, kind).grid(row=i // 2, column=i % 2, sticky="ew", padx=3, pady=3)
        bar.columnconfigure((0, 1), weight=1, uniform="b")

    # ── Shortcuts ─────────────────────────────────────────────────────────────
    def _focus_search(self, clear=False):
        if clear:
            self.v_search.set("")
        self.search.focus_set()
        self.search.select_range(0, "end")

    def _on_ctrl_c(self, event):
        """Copy the command, unless text is selected in a field."""
        w = event.widget
        if isinstance(w, tk.Entry) and w.selection_present():
            return
        if isinstance(w, tk.Text) and w.tag_ranges("sel"):
            return
        self.cmd_copy(ask=False)

    def _on_delete(self, event):
        if not isinstance(event.widget, (tk.Entry, tk.Text)):
            self.cmd_delete()

    # ── Actions ───────────────────────────────────────────────────────────────
    def cmd_copy(self, ask=True):
        r = self._selected_row()
        if not r:
            return
        command = template_dialog.run(r["command"], r["title"], self) if ask else r["command"]
        if command is None:
            return
        self.clipboard_clear()
        self.clipboard_append(command)
        Toast(self, f"Copied: {r['title']}")

    def cmd_add(self):
        dlg = CommandDialog(self, "New command", prefill_category=self._active_category)
        if dlg.result:
            new_id = insert_cmd(dlg.result)
            self.full_refresh()
            self._select(new_id)
            Toast(self, f"Added: {dlg.result['title']}")

    def cmd_edit(self):
        r = self._selected_row()
        if not r:
            return
        dlg = CommandDialog(self, "Edit command", r)
        if dlg.result:
            update_cmd(r["id"], dlg.result)
            self.full_refresh()
            Toast(self, f"Saved: {dlg.result['title']}")

    def edit_by_id(self, cmd_id):
        """Select a command and open its editor (used by `--edit ID`)."""
        if self.tree.exists(str(cmd_id)):
            self._select(cmd_id)
            self.cmd_edit()

    def cmd_duplicate(self):
        r = self._selected_row()
        if not r:
            return
        new_id = insert_cmd({**r, "title": r["title"] + " (copy)", "is_favorite": 0})
        self.full_refresh()
        self._select(new_id)
        Toast(self, "Duplicated")

    def cmd_delete(self):
        r = self._selected_row()
        if r and messagebox.askyesno("Delete command",
                f"Delete \"{r['title']}\"?\n\nThis cannot be undone.", parent=self, icon="warning"):
            delete_cmd(r["id"])
            self.full_refresh()
            Toast(self, "Deleted", t.RED)

    def cmd_fav(self):
        cmd_id = self._selected_id()
        if cmd_id:
            toggle_fav(cmd_id)
            self.full_refresh()

    # ── Import / Export ───────────────────────────────────────────────────────
    def cmd_export(self):
        path = filedialog.asksaveasfilename(
            title="Export commands",
            defaultextension=".json",
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
            initialfile="command_vault_export.json",
        )
        if not path:
            return
        rows = fetch_commands(
            search=self.v_search.get(),
            category=self._active_category,
            favorites_only=self._favs_only,
        )
        data = [
            {k: row[k] for k in ("category","subcategory","title","command","description","tags","is_favorite")}
            for row in rows
        ]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        Toast(self, f"Exported {len(data)} commands", GREEN)

    def cmd_import(self):
        path = filedialog.askopenfilename(
            title="Import commands",
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, list):
                raise ValueError("Expected a JSON array")
        except Exception as e:
            messagebox.showerror("Import failed", str(e), parent=self)
            return

        count = 0
        for entry in data:
            try:
                insert_cmd({
                    "category":    entry.get("category", "Imported"),
                    "subcategory": entry.get("subcategory", ""),
                    "title":       entry.get("title", "Untitled"),
                    "command":     entry.get("command", ""),
                    "description": entry.get("description", ""),
                    "tags":        entry.get("tags", ""),
                    "is_favorite": entry.get("is_favorite", 0),
                })
                count += 1
            except Exception:
                pass

        self.full_refresh()
        Toast(self, f"Imported {count} commands", GREEN)


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Command Vault Manager")
    parser.add_argument("--edit", type=int, metavar="ID", help="open the editor for this command")
    args = parser.parse_args()

    app = VaultManager()
    if args.edit:
        app.after(200, app.edit_by_id, args.edit)
    app.mainloop()
