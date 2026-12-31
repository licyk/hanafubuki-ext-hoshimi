"""Run Hoshimi with a parent-owned lifetime pipe (also on abrupt backend exit)."""

import _thread
import os
import runpy
import sys
import threading


def watch_parent() -> None:
    try:
        if os.read(sys.stdin.fileno(), 1) == b"S":
            _thread.interrupt_main()
            # A normal stop keeps the pipe open until main exits.
            os.read(sys.stdin.fileno(), 1)
    finally:
        os._exit(1)


if __name__ == "__main__":
    threading.Thread(target=watch_parent, daemon=True).start()
    try:
        runpy.run_module("hoshimi", run_name="__main__", alter_sys=True)
    except SystemExit as exc:
        # Do not finalize the interpreter while a daemon is blocked on the pipe.
        os._exit(exc.code if isinstance(exc.code, int) else 1 if exc.code else 0)
    except KeyboardInterrupt:
        os._exit(0)
    os._exit(0)
