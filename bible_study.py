"""
bible_study.py - the Bible study window that holds all the tools.

Run:  py bible_study.py   (or double-click Start Bible Study.bat)

The first time, a Setup window helps install the Greek word database and,
optionally, an API.Bible key (see first_run/). Tools > Setup... reopens it.

To add a tool: write a ToolPanel subclass (copy template_tool.py from the
sample_gui folder's toolkit), import it below and add it to TOOLS. The guide
(TKINTER_GUIDE.md) is in the sample_gui folder too.
"""

import os
import sys
import time
import traceback

from first_run import checks
from first_run.window import open_setup
from greek_analysis_tool.panel import GreekAnalysisPanel
from highlights.panel import HighlightsPanel
from notes.panel import NotesPanel
from toolkit.app import ToolApp
from toolkit.blocks import show_error
from verse_referencer.panel import VerseReferencerPanel

# Every tool in the Tools menu, in menu order. The order also sets the order
# of actions on right-click menus.
TOOLS = [
    NotesPanel,
    VerseReferencerPanel,
    GreekAnalysisPanel,
    HighlightsPanel,
]

# Tools opened as tabs when the program starts.
START_TABS = [
    NotesPanel,
    VerseReferencerPanel,
    GreekAnalysisPanel,
]


ERROR_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "error_log.txt")


def log_errors_without_console():
    """Started with pyw (e.g. from Start Bible Study.bat) there's no console,
    so error messages would vanish. Send them to error_log.txt instead.
    Returns True if there's no console."""
    if sys.stderr is not None:
        return False
    try:
        sys.stderr = sys.stdout = open(ERROR_LOG, "a", encoding="utf-8", buffering=1)
        print(f"\n--- started {time.strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    except OSError:
        pass                        # a read-only folder: setup explains that
    return True


def main():
    no_console = log_errors_without_console()
    app = ToolApp("Bible Study", TOOLS,
                   menu_items=[("Setup...", lambda: open_setup(app))])
    if no_console:
        def report(exc_type, exc, tb):       # an error inside a button, menu...
            traceback.print_exception(exc_type, exc, tb)
            show_error(f"Something went wrong: {exc}\n\nThe details were saved in "
                       f"{ERROR_LOG}.")
        app.root.report_callback_exception = report
    for tool in START_TABS:
        app.open_tab(tool)
    app.notebook.select(0)      # start on the first tab
    if checks.needs_setup(app.settings):
        app.root.after(300, lambda: open_setup(app, first_time=True))
    app.run()


if __name__ == "__main__":
    main()
