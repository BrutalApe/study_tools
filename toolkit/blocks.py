"""
blocks.py - small building blocks for tkinter screens (any program).

Every function that makes widgets follows the same rules, so they are easy to
combine:

  * The first argument is the parent (usually `self` inside a ToolPanel).
  * The block packs itself into the parent, top to bottom, unless you pass
    pack=False (then you place it yourself with .pack() or .grid()).
  * It returns the thing you will actually use: a variable to read, or the
    main widget.

To see every block working, with the code for each, run the demo from
the sample_gui folder:
    py -m toolkit.demo
"""

import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

PAD = 4  # standard gap between blocks, in pixels


def _keep(widget, var):
    """Attach a variable to its widget. tkinter forgets a variable's value as
    soon as Python no longer holds it, so without this a block whose return
    value you ignored would show up empty."""
    widget._block_var = var
    return var


def _place(widget, pack, **pack_options):
    """Pack a block's outer frame unless the caller wants to place it."""
    if pack:
        options = {"side": "top", "fill": "x", "pady": PAD}
        options.update(pack_options)
        widget.pack(**options)
    return widget


# --------------------------------------------------------------------------
# Text and labels
# --------------------------------------------------------------------------

def heading(parent, text, pack=True):
    """A bold label used as a section title. Returns the Label."""
    label = ttk.Label(parent, text=text, font=("Segoe UI", 11, "bold"))
    return _place(label, pack)


def label(parent, text="", pack=True, wrap=0):
    """A plain label. Returns a StringVar: set it to change the text.

        msg = label(self, "Ready")
        msg.set("Done")
    """
    var = tk.StringVar(value=text)
    widget = ttk.Label(parent, textvariable=var, wraplength=wrap)
    _place(widget, pack)
    return _keep(widget, var)


def status_bar(parent, text="Ready"):
    """A one-line message area along the bottom. Returns a StringVar.

    Create it before the main content, because it packs to the bottom.
    """
    var = tk.StringVar(value=text)
    bar = ttk.Label(parent, textvariable=var, relief="sunken", anchor="w",
                    padding=(6, 2))
    bar.pack(side="bottom", fill="x")
    return _keep(bar, var)


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------

def labeled_entry(parent, text, value="", width=30, show=None, pack=True):
    """A label with a one-line text box beside it. Returns a StringVar.

        name = labeled_entry(self, "Name:")
        print(name.get())
    """
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=text).pack(side="left", padx=(0, PAD))
    var = tk.StringVar(value=value)
    entry = ttk.Entry(frame, textvariable=var, width=width, show=show)
    entry.pack(side="left", fill="x", expand=True)
    _place(frame, pack)
    return _keep(frame, var)


def dropdown(parent, text, choices, value=None, width=20, on_change=None,
             pack=True):
    """A label with a pick-one list. Returns a StringVar.

    on_change(new_value) is called when the user picks something.
    """
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=text).pack(side="left", padx=(0, PAD))
    if value is None or (choices and value not in choices):
        value = choices[0] if choices else ""     # e.g. a remembered choice that's gone
    var = tk.StringVar(value=value)
    box = ttk.Combobox(frame, textvariable=var, values=list(choices),
                       width=width, state="readonly")
    box.pack(side="left")
    if on_change:
        box.bind("<<ComboboxSelected>>", lambda e: on_change(var.get()))
    _place(frame, pack)
    return _keep(frame, var)


def checkbox(parent, text, value=False, on_change=None, pack=True):
    """A tick box. Returns a BooleanVar (var.get() is True or False)."""
    var = tk.BooleanVar(value=value)
    box = ttk.Checkbutton(parent, text=text, variable=var,
                          command=(lambda: on_change(var.get())) if on_change else None)
    _place(box, pack, fill="none", anchor="w")
    return _keep(box, var)


def radio_buttons(parent, text, choices, value=None, on_change=None, pack=True):
    """A row of pick-one buttons. Returns a StringVar holding the choice."""
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=text).pack(side="left", padx=(0, PAD))
    var = tk.StringVar(value=value if value is not None else choices[0])
    for choice in choices:
        ttk.Radiobutton(frame, text=choice, value=choice, variable=var,
                        command=(lambda: on_change(var.get())) if on_change else None
                        ).pack(side="left", padx=(0, PAD))
    _place(frame, pack)
    return _keep(frame, var)


def file_picker(parent, text, mode="open", filetypes=(("Text files", "*.txt"),
                                                     ("All files", "*.*")),
                on_pick=None, pack=True):
    """A label, a path box and a "Browse..." button. Returns a StringVar
    holding the chosen path. mode is "open", "save" or "folder".

    on_pick(path) is called after the user chooses a file.
    """
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=text).pack(side="left", padx=(0, PAD))
    var = tk.StringVar()
    ttk.Entry(frame, textvariable=var).pack(side="left", fill="x", expand=True)

    def browse():
        if mode == "save":
            path = filedialog.asksaveasfilename(filetypes=filetypes,
                                                defaultextension=".txt")
        elif mode == "folder":
            path = filedialog.askdirectory()
        else:
            path = filedialog.askopenfilename(filetypes=filetypes)
        if path:
            var.set(path)
            if on_pick:
                on_pick(path)

    ttk.Button(frame, text="Browse...", command=browse).pack(side="left",
                                                             padx=(PAD, 0))
    _place(frame, pack)
    return _keep(frame, var)


# --------------------------------------------------------------------------
# Buttons
# --------------------------------------------------------------------------

def button_row(parent, buttons, pack=True):
    """A row of buttons from a list of (text, function) pairs.

    Returns a dict {text: Button}, so you can disable one later:
        btns = button_row(self, [("Run", self.run), ("Clear", self.clear)])
        btns["Run"].state(["disabled"])     # and ["!disabled"] to enable
    """
    frame = ttk.Frame(parent)
    made = {}
    for text, command in buttons:
        made[text] = ttk.Button(frame, text=text, command=command)
        made[text].pack(side="left", padx=(0, PAD))
    _place(frame, pack)
    return made


# --------------------------------------------------------------------------
# Big areas: text and tables
# --------------------------------------------------------------------------

def text_area(parent, height=10, readonly=False, wrap="word", pack=True):
    """A multi-line text box with a scroll bar. Returns the Text widget.

    Use get_text(widget) and set_text(widget, "...") to read and replace it.
    By default it takes up all the remaining space in the parent.
    """
    frame = ttk.Frame(parent)
    text = tk.Text(frame, height=height, wrap=wrap, undo=True,
                   font=("Consolas", 10))
    scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    text.pack(side="left", fill="both", expand=True)
    if readonly:
        text.configure(state="disabled")
    _place(frame, pack, fill="both", expand=True)
    return text


def get_text(text_widget):
    """Everything in a Text widget, without the extra newline Tk adds."""
    return text_widget.get("1.0", "end-1c")


def set_text(text_widget, value):
    """Replace everything in a Text widget (works on read-only ones too)."""
    old_state = text_widget.cget("state")
    text_widget.configure(state="normal")
    text_widget.delete("1.0", "end")
    text_widget.insert("1.0", value)
    text_widget.configure(state=old_state)


def table(parent, columns, height=10, on_select=None, on_double_click=None,
          pack=True):
    """A table with headings and a scroll bar. Returns the Treeview.

    columns is a list of (heading, width) pairs:
        tbl = table(self, [("Item", 150), ("Qty", 60)])
        set_rows(tbl, [("Apples", 3), ("Bread", 1)])

    on_select(row_values) / on_double_click(row_values) get the clicked row
    as a tuple of strings.
    """
    frame = ttk.Frame(parent)
    ids = [f"c{i}" for i in range(len(columns))]
    tree = ttk.Treeview(frame, columns=ids, show="headings", height=height)
    for cid, (title, width) in zip(ids, columns):
        tree.heading(cid, text=title)
        tree.column(cid, width=width, anchor="w")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)

    def current_row():
        sel = tree.selection()
        return tree.item(sel[0], "values") if sel else None

    if on_select:
        tree.bind("<<TreeviewSelect>>",
                  lambda e: current_row() and on_select(current_row()))
    if on_double_click:
        tree.bind("<Double-1>",
                  lambda e: current_row() and on_double_click(current_row()))
    _place(frame, pack, fill="both", expand=True)
    return tree


def set_rows(tree, rows):
    """Replace all rows in a table made with table()."""
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=list(row))


def _split(parent, orient, weights, pack):
    paned = ttk.PanedWindow(parent, orient=orient)
    frames = []
    for weight in weights:
        f = ttk.Frame(paned)
        paned.add(f, weight=weight)
        frames.append(f)
    _place(paned, pack, fill="both", expand=True)
    return frames


def side_by_side(parent, weights=(1, 1), pack=True):
    """Split an area into columns you can drag to resize. Returns a list of
    Frames, one per column, to put other blocks into:

        left, right = side_by_side(self)
        text_area(left); text_area(right)
    """
    return _split(parent, "horizontal", weights, pack)


def stacked(parent, weights=(1, 1), pack=True):
    """Split an area into rows you can drag to resize. Returns a list of
    Frames, one per row.

    Use this when you have more than one big area (text areas, tables) above
    each other: every row then shrinks in proportion when the window gets
    small. Packed one after another instead, the last one gets squeezed out
    first and can disappear completely.

        top, bottom = stacked(self, weights=(2, 1))
    """
    return _split(parent, "vertical", weights, pack)


def group(parent, title="", pack=True, **pack_options):
    """A box (with an optional title) to group related blocks. Returns the
    Frame to put blocks into."""
    frame = (ttk.LabelFrame(parent, text=title, padding=6) if title
             else ttk.Frame(parent))
    _place(frame, pack, **pack_options)
    return frame


# --------------------------------------------------------------------------
# Right-click menus
# --------------------------------------------------------------------------

def popup_menu(event, items):
    """Show a menu where the mouse is. Call it from a right-click handler.

    On Windows this waits until the menu closes, so update labels or the
    status bar *before* calling it.

    items is a list of:
        ("Label", function)          a normal item
        ("Label", None)              a greyed-out item (e.g. a title)
        ("Label", [more items])      a sub-menu
        None                         a separator line
    plus the optional third value described in menu_bar() ("shortcut",
    "choice", "swatch").
    """
    menu = _build_menu(event.widget, items)
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()


def _build_menu(widget, items):
    menu = tk.Menu(widget, tearoff=False)
    for item in items:
        if item is None:
            menu.add_separator()
            continue
        text, action, *extra = item
        options = extra[0] if extra else {}
        color = {}
        if "swatch" in options:            # the item drawn on a background color
            color = {"background": options["swatch"]}
            if "swatch_fg" in options:
                color["foreground"] = options["swatch_fg"]
        if isinstance(action, list):
            menu.add_cascade(label=text, menu=_build_menu(menu, action), **color)
        elif action is None:
            _add_title(menu, text, color)
        elif "choice" in options:          # one of a pick-one group
            var, value = options["choice"]
            menu.add_radiobutton(label=text, command=action, variable=var, value=value,
                                 **color)
        else:
            menu.add_command(label=text, command=action,
                             accelerator=options.get("shortcut", ""), **color)
    return menu


def _add_title(menu, text, color):
    """A greyed-out line that does nothing, such as a title.

    On Windows it isn't made state="disabled": Tk draws disabled menu text
    with a white copy one pixel down and to the right (the old Windows 95
    look), which looks blurry on a dark menu. So it's a normal line in the
    muted color that doesn't light up under the mouse. Its index goes in
    menu.title_lines so themes.py can recolor it when the theme changes."""
    if menu.tk.call("tk", "windowingsystem") != "win32":
        menu.add_command(label=text, state="disabled", **color)
        return
    background = color.get("background", menu.cget("background"))
    foreground = color.get("foreground", menu.cget("disabledforeground"))
    menu.add_command(label=text, background=background, activebackground=background,
                     foreground=foreground, activeforeground=foreground)
    if not color:   # a swatch keeps its own colors
        menu.title_lines = getattr(menu, "title_lines", []) + [menu.index("end")]


# --------------------------------------------------------------------------
# Menu bar
# --------------------------------------------------------------------------

def menu_bar(window, menus, before=None):
    """A menu bar along the top of a window, drawn with the color theme
    (Windows' own menu bar, window.configure(menu=...), stays light).

    menus is a list of (title, items); items are the same as popup_menu()'s,
    plus two extras given as a third value:
        ("Close", close, {"shortcut": "Ctrl+W"})    shows the shortcut text
        ("Dark", pick, {"choice": (var, "Dark")})   one of a pick-one group:
                                                    a check marks var's value
        ("Red", pick, {"swatch": "#ffcdd2"})        drawn on that background
                                                    ("swatch_fg" sets its text color)

        menu_bar(root, [("File", [("Open...", open_file), None, ("Exit", root.destroy)]),
                        ("Help", [("About", show_about)])])

    It packs itself at the top of the window (before= another widget that is
    already packed, if it must go above it). Returns the bar's Frame.
    """
    bar = ttk.Frame(window, style="MenuBar.TFrame")
    for title, items in menus:
        button = ttk.Menubutton(bar, text=title, style="MenuBar.TMenubutton", width=0)
        button["menu"] = _build_menu(button, items)
        button.pack(side="left")
    line = ttk.Separator(window, orient="horizontal")   # a thin line under the bar
    options = {"side": "top", "fill": "x"}
    if before is not None:
        options["before"] = before
    bar.pack(**options)
    line.pack(after=bar, side="top", fill="x")
    return bar


def on_right_click(widget, func):
    """Call func(event) when the widget is right-clicked."""
    widget.bind("<Button-3>", func, add="+")


def table_row_at(tree, event):
    """For a right-click on a table: select the row under the mouse and
    return its values (or None if the click wasn't on a row)."""
    row = tree.identify_row(event.y)
    if not row:
        return None
    tree.selection_set(row)
    tree.focus(row)
    return tree.item(row, "values")


def edit_menu_items(text_widget):
    """Cut / Copy / Paste / Select all items for a text area's menu."""
    def send(event_name):
        return lambda: text_widget.event_generate(event_name)
    return [("Cut", send("<<Cut>>")), ("Copy", send("<<Copy>>")),
            ("Paste", send("<<Paste>>")), None,
            ("Select all", lambda: text_widget.tag_add("sel", "1.0", "end"))]


# --------------------------------------------------------------------------
# Messages
# --------------------------------------------------------------------------

def show_info(message, title="Information"):
    messagebox.showinfo(title, message)


def show_error(message, title="Error"):
    messagebox.showerror(title, message)


def ask_yes_no(message, title="Please confirm"):
    """Returns True for Yes, False for No."""
    return messagebox.askyesno(title, message)


def ask_yes_no_cancel(message, title="Please confirm"):
    """Returns True for Yes, False for No, None for Cancel (or the X)."""
    return messagebox.askyesnocancel(title, message)


# --------------------------------------------------------------------------
# Timing and slow work
# --------------------------------------------------------------------------

def debounce(widget, delay_ms, func):
    """Return a function that runs func only after calls stop for delay_ms.

    Useful for "search as you type" without running on every key press:
        refresh_soon = debounce(self, 300, self.refresh)
        my_var.trace_add("write", lambda *a: refresh_soon())

    If the widget is destroyed (its tool closed) before func has run, func
    is dropped, so it never runs on widgets that are gone.
    """
    pending = [None]

    def run():
        pending[0] = None
        func()

    def call_later(*_args):
        if pending[0] is not None:
            widget.after_cancel(pending[0])
        pending[0] = widget.after(delay_ms, run)

    def cancel(event):
        if event.widget is widget and pending[0] is not None:
            widget.after_cancel(pending[0])
            pending[0] = None

    widget.bind("<Destroy>", cancel, add="+")
    return call_later


def run_in_background(widget, work, on_done, on_error=None):
    """Run work() in a background thread so the window doesn't freeze, then
    call on_done(result) back on the window's thread.

    work must NOT touch any widgets; on_done and on_error can.
    If work raises, on_error(exception) is called (default: an error box).
    """
    results = queue.Queue()

    def worker():
        try:
            results.put((True, work()))
        except Exception as exc:  # report any failure back to the window
            results.put((False, exc))

    def check():
        try:
            ok, value = results.get_nowait()
        except queue.Empty:
            if widget.winfo_exists():
                widget.after(100, check)
            return
        if not widget.winfo_exists():
            return
        if ok:
            on_done(value)
        elif on_error:
            on_error(value)
        else:
            show_error(str(value))

    threading.Thread(target=worker, daemon=True).start()
    widget.after(100, check)


if __name__ == "__main__":
    try:
        from toolkit.demo import main   # the demo lives in sample_gui/toolkit/demo.py
    except ImportError:
        print("The demo is in the sample_gui folder: run  py -m toolkit.demo  there.")
    else:
        main()
