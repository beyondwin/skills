import collections


class JobQueue:
    """FIFO jobs; a failed job is retried up to `max_retries` times, then parked."""

    def __init__(self, handler, max_retries=3):
        self.handler, self.max_retries = handler, max_retries
        self.pending, self.parked = collections.deque(), []

    def submit(self, job):
        self.pending.append((job, 0))

    def run_once(self):
        if not self.pending:
            return False
        job, tries = self.pending.popleft()
        try:
            self.handler(job)
        except Exception:
            if tries + 1 < self.max_retries:
                self.pending.append((job, tries + 1))
            else:
                self.parked.append(job)
        return True
