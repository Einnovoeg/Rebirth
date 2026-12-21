"""Double-click entry point for the Rebirth desktop app.

pythonw.exe has no console, so a crash before the window opens would be silent.
Write it to the Rebirth data folder as gui-crash.log and say so in a message box.
"""

import os
import sys
import traceback


def _fallback(error_text: str) -> None:
    try:
        home = os.environ.get("REBIRTH_HOME")
        if home:
            directory = os.path.abspath(os.path.expanduser(home))
        elif os.name == "nt":
            base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
            directory = os.path.join(base, "Rebirth")
        elif sys.platform == "darwin":
            directory = os.path.join(
                os.path.expanduser("~"), "Library", "Application Support", "Rebirth"
            )
        else:
            base = os.environ.get("XDG_DATA_HOME") or os.path.join(
                os.path.expanduser("~"), ".local", "share"
            )
            directory = os.path.join(base, "rebirth")
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, "gui-crash.log")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(error_text.rstrip() + "\n\n")
    except OSError:
        path = "(could not write the crash log)"
    try:
        import tkinter.messagebox as messagebox

        messagebox.showerror(
            "Rebirth could not start",
            "The desktop app stopped before it opened.\n\nDetails: %s\n\n%s"
            % (path, error_text.strip().splitlines()[-1]),
        )
    except BaseException:
        pass


if __name__ == "__main__":
    try:
        from rebirth.gui import main
    except SystemExit:
        raise
    except BaseException:
        _fallback(traceback.format_exc())
        raise SystemExit(1)
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException:
        _fallback(traceback.format_exc())
        raise SystemExit(1)
