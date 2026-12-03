"""Rate limiter unit tests."""

from app.core.rate_limit import RateLimiter


def test_rate_limiter_allows_under_limit():
    limiter = RateLimiter(max_requests=3, window_seconds=60)
    for i in range(3):
        limiter.check(f"key-{i}")  # should not raise


def test_rate_limiter_blocks_over_limit():
    limiter = RateLimiter(max_requests=2, window_seconds=60)
    limiter.check("key")
    limiter.check("key")
    try:
        limiter.check("key")
        raise AssertionError("Expected rate limit to be exceeded")
    except Exception as exc:
        assert exc.status_code == 429


def test_rate_limiter_different_keys_independent():
    limiter = RateLimiter(max_requests=1, window_seconds=60)
    limiter.check("a")
    limiter.check("b")  # different key, allowed


def test_rate_limiter_window_expiry():
    limiter = RateLimiter(max_requests=1, window_seconds=0)  # window of 0 -> always expired
    limiter.check("key")
    limiter.check("key")  # window expired immediately
