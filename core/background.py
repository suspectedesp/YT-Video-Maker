"""Run slow work in threads and hand the results to the main thread.

Tkinter may only be used in the main thread, so results wait in a queue
until the main thread collects them.
"""

import queue
import threading
import tkinter as tk
import traceback
from typing import Any, Callable, Dict

POLL_MILLISECONDS = 50


class BackgroundRunner:
    """root only needs the method after(milliseconds, callback)."""

    def __init__(self, root: Any):
        self.root = root
        self.waiting = queue.Queue()

        # Number of the newest job per group, only used in the main thread
        self.newest: Dict[str, int] = {}

        self.root.after(POLL_MILLISECONDS, self.poll)

    def post(self, callback: Callable[..., None], *args: Any) -> None:
        """Run the callback in the main thread. Allowed from every thread."""
        self.waiting.put((callback, args))

    def run(self, group: str, work: Callable[[], Any],
            on_done: Callable[[Any], None],
            on_error: Callable[[Exception], None]) -> None:
        """Run work in a thread, then on_done(result) or on_error(exception).

        Only call this from the main thread. A new job replaces the older
        ones of its group: they run to the end, but their result is dropped.
        """
        number = self.newest.get(group, 0) + 1
        self.newest[group] = number

        def deliver(callback, value):
            if self.newest[group] == number:
                callback(value)

        def job():
            try:
                result = work()
            except Exception as error:
                self.post(deliver, on_error, error)
            else:
                self.post(deliver, on_done, result)

        threading.Thread(target=job, daemon=True).start()

    def drain(self) -> None:
        """Run the waiting callbacks. Only call this from the main thread."""
        # Callbacks that are added meanwhile wait for the next round, so
        # that the window stays responsive.
        for _ in range(self.waiting.qsize()):
            callback, args = self.waiting.get()

            try:
                callback(*args)
            except Exception:
                traceback.print_exc()

    def poll(self) -> None:
        self.drain()

        try:
            self.root.after(POLL_MILLISECONDS, self.poll)
        except tk.TclError:
            pass  # a callback has closed the window
