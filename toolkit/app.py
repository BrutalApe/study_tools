"""
app.py - the main window (StudyApp) and the base class for tools (ToolPanel).

A tool is a ToolPanel subclass. It builds its widgets in build() and never
creates its own Tk() window or calls mainloop(); StudyApp does that once, and
decides whether the tool sits in a tab or in its own window.
"""

import os
import tkinter as tk
from tkinter import ttk

from toolkit import themes
from toolkit.blocks import menu_bar, show_error
from toolkit.files import read_json, write_json

SETTINGS_FILE = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "settings.json")


class ToolPanel(ttk.Frame):
    """Base class for every tool. Override title and build(); the rest is
    optional."""

    title = "Untitled tool"

    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app          # the StudyApp: settings, actions, other tools
        self.build()
        self.on_theme(themes.current())

    # ---- override these -------------------------------------------------

    @classmethod
    def register(cls, app):
        """Called once when the program starts, before any tool opens.
        Add right-click actions here with app.add_action(...)."""

    def build(self):
        """Create the tool's widgets inside self."""

    def on_show(self):
        """Called when the tool's tab is selected or its window opens."""

    def save_state(self):
        """Return a dict of anything worth keeping when the tool moves
        between a tab and a window (typed text, choices, results)."""
        return {}

    def load_state(self, state):
        """Restore what save_state() returned."""

    def on_close(self):
        """Called just before the tool is closed (not when it only moves
        between a tab and a window). Return False to keep it open, e.g. when
        the user cancels saving their work."""

    def on_theme(self, colors):
        """Called after build() and whenever the color theme changes.
        colors is the theme's palette (see toolkit/themes.py). Only needed if
        the tool colors something itself, e.g. table row tags."""

    # ---- helpers for tools ----------------------------------------------

    def bind_key(self, sequence, func):
        """Bind a keyboard shortcut (e.g. "<Control-f>") that only works while
        this tool is the one on screen. func gets no arguments."""
        def handler(_event):
            if self.winfo_exists() and self.winfo_ismapped():
                func()
                return "break"
        self.winfo_toplevel().bind(sequence, handler, add="+")


class StudyApp:
    """The main window: a tab per open tool, a Tools menu to open more, and
    shared services (settings, right-click actions, messages between tools)."""

    def __init__(self, title, tools, size="1200x800", menu_items=()):
        """tools: the ToolPanel classes for the Tools menu. menu_items: extra
        Tools menu items, in popup_menu() form, e.g. [("Setup...", open_setup)]."""
        self.tools = list(tools)
        self.menu_items = list(menu_items)
        self.root = tk.Tk()
        self.root.title(title)
        self.root.geometry(size)
        self.root.minsize(700, 450)

        self.settings = self._load_settings()
        themes.apply_theme(self.root, self.settings.get("theme", themes.DEFAULT_THEME))
        self._subscribers = {}
        self._actions = {}                      # kind -> [action dicts]
        self.panels = []                        # every open tool, tab or window

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True)
        self.notebook.bind("<<NotebookTabChanged>>", self._tab_changed)
        self._build_menu()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        for tool in self.tools:
            tool.register(self)

    # ---- opening and moving tools ----------------------------------------

    def open_tab(self, tool_class, state=None, select=True):
        panel = tool_class(self.notebook, self)
        if state:
            panel.load_state(state)
        self.notebook.add(panel, text=tool_class.title)
        if select:
            self.notebook.select(panel)
        self.panels.append(panel)
        return panel

    def set_panel_title(self, panel, text):
        """Change the text on a tool's tab, or its window title."""
        if panel.master is self.notebook:
            if str(panel) in self.notebook.tabs():   # not yet added while opening
                self.notebook.tab(panel, text=text)
        else:
            panel.winfo_toplevel().title(text)

    def open_window(self, tool_class, state=None):
        win = tk.Toplevel(self.root)
        win.title(tool_class.title)
        win.geometry("1000x700")
        themes.style_window(win)
        panel = tool_class(win, self)
        if state:
            panel.load_state(state)
        panel.pack(fill="both", expand=True)
        self.panels.append(panel)

        menu_bar(win, [("Window", [
            ("Move into main window", lambda: self._window_to_tab(win, panel)),
            ("Close", lambda: self._close_window(win, panel))])], before=panel)
        win.protocol("WM_DELETE_WINDOW", lambda: self._close_window(win, panel))
        panel.on_show()
        return panel

    def show_tool(self, tool_class, bring_forward=True):
        """Return the most recently opened copy of a tool, opening it as a tab
        if none is open. With bring_forward=False the user stays where they
        are (a new tab opens in the background)."""
        for panel in reversed(self.panels):
            if type(panel) is tool_class and panel.winfo_exists():
                if bring_forward:
                    self.bring_to_front(panel)
                return panel
        return self.open_tab(tool_class, select=bring_forward)

    def bring_to_front(self, panel):
        if panel.master is self.notebook:
            self.notebook.select(panel)
            self.root.lift()
        else:
            win = panel.winfo_toplevel()
            win.deiconify()
            win.lift()
            win.focus_force()

    def current_panel(self):
        tab = self.notebook.select()
        return self.notebook.nametowidget(tab) if tab else None

    def tab_to_window(self):
        """Move the selected tab into its own window."""
        panel = self.current_panel()
        if panel:
            state = panel.save_state()
            self.close_tab(panel, moving=True)
            self.open_window(type(panel), state)

    def close_tab(self, panel=None, moving=False):
        """Close a tab (the selected one if panel is None). Returns False if
        the tool asked to stay open. moving=True: it's only moving to a
        window, so the tool isn't asked (nothing is lost)."""
        panel = panel or self.current_panel()
        if not panel:
            return False
        if not moving and panel.on_close() is False:
            return False
        self.notebook.forget(panel)
        self._forget(panel)
        panel.destroy()
        return True

    def _window_to_tab(self, win, panel):
        state = panel.save_state()
        self._close_window(win, panel, moving=True)
        self.open_tab(type(panel), state)

    def _close_window(self, win, panel, moving=False):
        if not moving and panel.on_close() is False:
            return False
        self._forget(panel)
        win.destroy()
        return True

    def _forget(self, panel):
        if panel in self.panels:
            self.panels.remove(panel)

    # ---- color theme ----------------------------------------------------

    def set_theme(self, name):
        """Switch every window and tool to a theme, and remember it."""
        colors = themes.apply_theme(self.root, name)
        self.settings["theme"] = themes.current_name()
        self._theme_var.set(themes.current_name())
        for panel in list(self.panels):
            if panel.winfo_exists():
                panel.on_theme(colors)

    # ---- right-click actions shared between tools -------------------------

    def add_action(self, kind, label, func, when=None, owner=None, submenu=False):
        """Offer an action on every right-click menu for things of this kind.

        kind     a name for the kind of thing, e.g. "reference"
        func     func(item) does the action; item is whatever the menu was for
        when     optional when(item) -> True/False: only offer it when True
        owner    the tool class that added it; that tool's own menus skip it
        submenu  True if func(item) instead returns menu items, shown as a
                 sub-menu (e.g. "Highlight" with a list of colors)

            app.add_action("reference", "Open in Greek tool", open_greek,
                           when=is_new_testament, owner=GreekAnalysisPanel)
        """
        self._actions.setdefault(kind, []).append(
            {"label": label, "func": func, "when": when, "owner": owner,
             "submenu": submenu})

    def actions_for(self, kind, item, exclude=None):
        """Menu items [(label, function), ...] for one item, ready for
        toolkit.blocks.popup_menu(). exclude is the tool class asking, so it
        doesn't list its own actions."""
        items = []
        for action in self._actions.get(kind, []):
            if exclude is not None and action["owner"] is exclude:
                continue
            if action["when"] and not action["when"](item):
                continue
            if action["submenu"]:
                items.append((action["label"], action["func"](item)))
            else:
                items.append((action["label"], lambda a=action: a["func"](item)))
        return items

    # ---- messages between tools ----------------------------------------

    def subscribe(self, message, func):
        """Call func(**data) whenever any tool publishes this message."""
        self._subscribers.setdefault(message, []).append(func)

    def publish(self, message, **data):
        """Send a message to every tool that subscribed to it."""
        for func in list(self._subscribers.get(message, [])):
            try:
                func(**data)
            except tk.TclError:          # subscriber's widgets were closed
                self._subscribers[message].remove(func)

    # ---- settings (saved to settings.json) ------------------------------

    def _load_settings(self):
        settings = read_json(SETTINGS_FILE, default={})
        return settings if isinstance(settings, dict) else {}

    def save_settings(self):
        write_json(SETTINGS_FILE, self.settings, indent=2)

    # ---- menu and events -------------------------------------------------

    def _build_menu(self):
        tools = [(tool.title, [("Open as tab", lambda t=tool: self.open_tab(t)),
                               ("Open in window", lambda t=tool: self.open_window(t))])
                 for tool in self.tools]
        self._theme_var = tk.StringVar(value=themes.current_name())
        menu_bar(self.root, [
            ("Tools", tools + [None, *self.menu_items,
                               *([None] if self.menu_items else []), ("Exit", self.quit)]),
            ("Tab", [("Move tab to its own window", self.tab_to_window),
                     ("Close tab", self.close_tab, {"shortcut": "Ctrl+W"})]),
            ("Theme", [(name, lambda n=name: self.set_theme(n),
                        {"choice": (self._theme_var, name)})
                       for name in themes.THEME_NAMES]),
        ], before=self.notebook)
        self.root.bind("<Control-w>", lambda e: self.close_tab())

    def _tab_changed(self, _event):
        panel = self.current_panel()
        if panel:
            panel.on_show()

    def quit(self):
        for panel in list(self.panels):
            if panel.on_close() is False:
                return                    # e.g. the user cancelled saving notes
        try:
            self.save_settings()
        except OSError as e:              # still close: settings are only preferences
            show_error(f"Couldn't save your settings (theme, translation):\n{e}")
        self.root.destroy()

    def run(self):
        self.root.mainloop()
