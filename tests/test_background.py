import contextlib
import io
import threading
import unittest

from core.background import BackgroundRunner

TIMEOUT = 5


class FakeRoot:
    """Only remembers what was scheduled, nothing runs by itself."""

    def __init__(self):
        self.scheduled = []

    def after(self, milliseconds, callback):
        self.scheduled.append(callback)


class BackgroundTest(unittest.TestCase):

    def setUp(self):
        self.root = FakeRoot()
        self.runner = BackgroundRunner(self.root)
        self.results = []
        self.errors = []

    def run_job(self, group, work):
        """Start a job. Returns its thread."""
        before = set(threading.enumerate())
        self.runner.run(group, work, self.results.append, self.errors.append)
        started = set(threading.enumerate()) - before

        return started.pop() if started else None

    def finish(self, thread):
        if thread is not None:
            thread.join(TIMEOUT)
            self.assertFalse(thread.is_alive())

    def test_callbacks_run_in_the_main_thread(self):
        threads = []
        done = threading.Event()

        def work():
            threads.append(threading.current_thread())
            done.set()

        self.runner.run(
            "beat", work,
            lambda result: threads.append(threading.current_thread()),
            self.errors.append,
        )

        self.assertTrue(done.wait(TIMEOUT))
        threads[0].join(TIMEOUT)
        self.assertEqual(len(threads), 1)

        self.runner.drain()
        self.assertIsNot(threads[0], threading.current_thread())
        self.assertIs(threads[1], threading.current_thread())

    def test_error_is_passed_on(self):
        error = RuntimeError("boom")

        def work():
            raise error

        self.finish(self.run_job("beat", work))
        self.runner.drain()

        self.assertEqual((self.results, self.errors), ([], [error]))

    def test_old_result_is_dropped(self):
        def fail():
            raise RuntimeError("old")

        for finish_first_job in (lambda: "old", fail):
            with self.subTest(finish_first_job):
                self.results.clear()
                release = threading.Event()

                def slow():
                    release.wait(TIMEOUT)
                    return finish_first_job()

                first = self.run_job("beat", slow)
                self.finish(self.run_job("beat", lambda: "new"))
                self.runner.drain()

                release.set()
                self.finish(first)
                self.runner.drain()

                self.assertEqual((self.results, self.errors), (["new"], []))

    def test_result_that_is_already_waiting_is_dropped(self):
        self.finish(self.run_job("beat", lambda: "old"))
        self.finish(self.run_job("beat", lambda: "new"))
        self.runner.drain()

        self.assertEqual(self.results, ["new"])

    def test_groups_are_independent(self):
        self.finish(self.run_job("beat", lambda: 1))
        self.finish(self.run_job("artwork", lambda: 2))
        self.runner.drain()

        self.assertEqual(self.results, [1, 2])

    def test_broken_callback_does_not_stop_the_polling(self):
        def broken():
            raise RuntimeError("broken callback")

        self.runner.post(broken)
        self.runner.post(self.results.append, "next")

        errors = io.StringIO()

        with contextlib.redirect_stderr(errors):
            self.root.scheduled.pop()()

        self.assertIn("broken callback", errors.getvalue())
        self.assertEqual(self.results, ["next"])
        self.assertEqual(len(self.root.scheduled), 1)


if __name__ == "__main__":
    unittest.main()
