"""theme.py  --  colours and widgets shared by manager.py and template_dialog.py"""

import os
import tkinter as tk
from tkinter import ttk

from vault_paths import PLUGIN_DIR

BG       = "#17191F"
SIDEBAR  = "#111318"
SURFACE  = "#21242C"
HOVER    = "#2C303A"
SELECTED = "#26385C"
BORDER   = "#2F333D"
FG       = "#ECEEF2"
FG_DIM   = "#9CA3B0"
ACCENT   = "#4C8DFF"
ACCENT_H = "#6BA1FF"
ON_ACCENT = "#0B1220"
GREEN    = "#4ADE95"
RED      = "#FF7D8E"
YELLOW   = "#FFC94D"

UI = "Segoe UI"
MONO = "Consolas"


def button(parent, text, command, kind="normal", **kw):
    bg, hover, fg = {
        "primary": (ACCENT, ACCENT_H, ON_ACCENT),
        "normal":  (SURFACE, HOVER, FG),
        "danger":  (SURFACE, HOVER, RED),
        "quiet":   (SIDEBAR, SURFACE, FG_DIM),
    }[kind]
    opts = dict(font=(UI, 10, "bold" if kind == "primary" else "normal"), padx=14, pady=7)
    opts.update(kw)
    b = tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                  activebackground=hover, activeforeground=fg,
                  relief="flat", bd=0, highlightthickness=0, cursor="hand2", **opts)
    b.bind("<Enter>", lambda _: b.config(bg=hover))
    b.bind("<Leave>", lambda _: b.config(bg=bg))
    return b


def entry(parent, var, font=(UI, 11)):
    """A text field with inner padding. Returns (frame to pack, entry widget)."""
    frame = tk.Frame(parent, bg=SURFACE, highlightthickness=1,
                     highlightbackground=BORDER, highlightcolor=ACCENT)
    e = tk.Entry(frame, textvariable=var, bg=SURFACE, fg=FG, insertbackground=FG,
                 selectbackground=ACCENT, selectforeground=ON_ACCENT,
                 relief="flat", bd=0, highlightthickness=0, font=font)
    e.pack(side="left", fill="x", expand=True, padx=10, ipady=7)
    e.bind("<FocusIn>", lambda _: frame.config(highlightbackground=ACCENT))
    e.bind("<FocusOut>", lambda _: frame.config(highlightbackground=BORDER))
    return frame, e


def text(parent, **kw):
    opts = dict(bg=SURFACE, fg=FG, insertbackground=FG, selectbackground=ACCENT,
                selectforeground=ON_ACCENT, relief="flat", bd=0, font=(MONO, 11),
                highlightthickness=1, highlightbackground=BORDER,
                highlightcolor=ACCENT, padx=10, pady=8)
    opts.update(kw)
    return tk.Text(parent, **opts)


def label(parent, content, size=9, fg=FG_DIM, bold=False, **kw):
    kw.setdefault("bg", parent["bg"])
    kw.setdefault("anchor", "w")
    return tk.Label(parent, text=content, fg=fg, font=(UI, size, "bold" if bold else "normal"), **kw)


def icon_name(category):
    name = (category or "").lower()
    return name if name in ("cisco", "linux", "proxmox", "ansible") else "other"


def load_images():
    folder = os.path.join(PLUGIN_DIR, "Images", "ui")
    return {f[:-4]: tk.PhotoImage(file=os.path.join(folder, f))
            for f in os.listdir(folder) if f.endswith(".png")}


def set_window_icon(root):
    try:
        root._icon = tk.PhotoImage(file=os.path.join(PLUGIN_DIR, "Images", "icon.png"))
        root.iconphoto(True, root._icon)
    except tk.TclError:
        pass


def style_tree(root):
    s = ttk.Style(root)
    s.theme_use("clam")
    s.layout("Vault.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    s.configure("Vault.Treeview", background=BG, fieldbackground=BG, foreground=FG,
                rowheight=38, borderwidth=0, font=(UI, 10))
    s.map("Vault.Treeview", background=[("selected", SELECTED)], foreground=[("selected", FG)])
    # Hide the expand arrow: rows have no children
    s.layout("Vault.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
        ("Treeitem.image", {"side": "left", "sticky": ""}),
        ("Treeitem.text", {"side": "left", "sticky": ""})]})])
    s.configure("Vault.Treeview.Item", padding=(14, 0, 0, 0))
    s.configure("Vault.Treeview.Heading", background=BG, foreground=FG_DIM, relief="flat",
                borderwidth=0, font=(UI, 9), padding=(8, 8))
    s.map("Vault.Treeview.Heading", background=[("active", SURFACE)])
    s.layout("Vault.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    s.configure("Vault.Vertical.TScrollbar", background=HOVER, troughcolor=BG, borderwidth=0,
                bordercolor=BG, lightcolor=HOVER, darkcolor=HOVER, width=10, gripcount=0)
    s.map("Vault.Vertical.TScrollbar", background=[("active", FG_DIM), ("disabled", BG)],
          lightcolor=[("disabled", BG)], darkcolor=[("disabled", BG)])
