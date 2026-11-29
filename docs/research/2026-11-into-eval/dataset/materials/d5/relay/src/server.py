from .ratelimit import TokenBucket
from .queue import JobQueue

bucket = TokenBucket(rate=5, capacity=10)


def handle_request(queue: JobQueue, job):
    if not bucket.allow():
        return 429
    queue.submit(job)
    return 202
