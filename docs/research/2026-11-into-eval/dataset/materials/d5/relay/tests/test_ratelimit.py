import unittest
from src.ratelimit import TokenBucket


class T(unittest.TestCase):
    def test_burst_then_block(self):
        t = [0.0]
        b = TokenBucket(1, 2, clock=lambda: t[0])
        self.assertTrue(b.allow()); self.assertTrue(b.allow()); self.assertFalse(b.allow())
        t[0] = 1.0
        self.assertTrue(b.allow())
