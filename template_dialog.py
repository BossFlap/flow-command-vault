"""
template_dialog.py — asks for the values of a command's {variables}
Called by main.py as a subprocess, and by manager.py as a function.

Usage:
    python template_dialog.py <command_json>

Reads JSON from argv[1]: {"command": "...", "title": "..."}
Prints filled command to stdout, or exits with code 10 on cancel.
"""

import json
import re
import sys
import tkinter as tk

import theme as t

# Keep in sync with main.py
VAR_PATTERN = re.compile(r"(?<![%$])\{([a-zA-Z0-9_]+)\}")
EXIT_CANCELLED = 10


def fill(command: str, values: dict) -> str:
    return VAR_PATTERN.sub(lambda m: values.get(m.group(1), m.group(0)), command)


def show_command(widget: tk.Text, command: str, values: dict | None = None):
    """Show a command with open {variables} in yellow and filled ones in green."""
    values = values or {}
    widget.config(state="normal")
    widget.delete("1.0", "end")
    widget.tag_configure("open", foreground=t.YELLOW)
    widget.tag_configure("filled", foreground=t.GREEN)
    last = 0
    for m in VAR_PATTERN.finditer(command):
        widget.insert("end", command[last:m.start()])
        value = values.get(m.group(1))
        widget.insert("end", value or m.group(0), "filled" if value else "open")
        last = m.end()
    widget.insert("end", command[last:])
    widget.config(state="disabled")


def run(command: str, title: str, parent: tk.Misc | None = None) -> str | None:
    """Show dialog, return filled command or None on cancel."""
    names = list(dict.fromkeys(VAR_PATTERN.findall(command)))
    if not names:
        return command

    win = tk.Toplevel(parent) if parent else tk.Tk()
    win.withdraw()
    win.title("Command Vault")
    win.configure(bg=t.BG, highlightthickness=1, highlightbackground=t.BORDER, highlightcolor=t.BORDER)
    win.resizable(False, False)
    if not parent:
        t.set_window_icon(win)

    body = tk.Frame(win, bg=t.BG, padx=24, pady=20)
    body.pack(fill="both", expand=True)
    t.label(body, title, 14, t.FG, bold=True).pack(fill="x")
    t.label(body, "Fill in the values, then press Enter to copy.", 10).pack(fill="x", pady=(2, 14))

    preview = t.text(body, height=min(command.count("\n") + 1 + len(command) // 60, 10), width=60, wrap="word")
    preview.pack(fill="x", pady=(0, 6))
    show_command(preview, command)

    fields: dict[str, tk.StringVar] = {}
    entries = []

    def values():
        return {name: var.get() for name, var in fields.items()}

    for name in names:
        t.label(body, name.replace("_", " "), 9).pack(fill="x", pady=(10, 3))
        fields[name] = tk.StringVar(win)
        frame, e = t.entry(body, fields[name], (t.MONO, 11))
        frame.pack(fill="x")
        entries.append(e)
        fields[name].trace_add("write", lambda *_: show_command(preview, command, values()))

    result: dict[str, str | None] = {"value": None}

    def ok(*_):
        result["value"] = fill(command, values())
        win.destroy()

    def cancel(*_):
        win.destroy()

    buttons = tk.Frame(body, bg=t.BG)
    buttons.pack(fill="x", pady=(20, 0))
    t.button(buttons, "Copy", ok, "primary", padx=26).pack(side="right")
    t.button(buttons, "Cancel", cancel).pack(side="right", padx=8)
    t.label(buttons, "Tab  next field     Esc  cancel").pack(side="left")

    win.bind("<Return>", ok)
    win.bind("<Escape>", cancel)
    win.protocol("WM_DELETE_WINDOW", cancel)

    # Size to content, then centre on the parent window or the screen
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    if parent:
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        win.transient(parent)
    else:
        x, y = (win.winfo_screenwidth() - w) // 2, (win.winfo_screenheight() - h) // 3
        win.attributes("-topmost", True)
    win.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    win.deiconify()
    win.lift()
    entries[0].focus_force()

    if parent:
        win.wait_visibility()
        win.grab_set()
        parent.wait_window(win)
    else:
        win.mainloop()
    return result["value"]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(1)

    try:
        payload = json.loads(sys.argv[1])
        command = payload["command"]
        title   = payload.get("title", "")
    except (json.JSONDecodeError, KeyError):
        sys.exit(1)

    filled = run(command, title)
    if filled is None:
        sys.exit(EXIT_CANCELLED)

    print(filled, end="")
    sys.exit(0)
