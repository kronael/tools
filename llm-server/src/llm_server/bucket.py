class LeakyBucket:
    def __init__(self, now: int, burst: float, interval: float) -> None:
        self.burst = burst
        self.rate = burst / interval
        self.bucket = burst
        self.last_refill = now

    def tick(self, now: int) -> None:
        self.bucket = min(self.burst, self.bucket + self.rate * (now - self.last_refill))
        self.last_refill = now

    def get_backoff(self, now: int, budget: float) -> float:
        self.tick(now)
        return max(0, (budget - self.bucket) / self.rate)

    def spend(self, now: int, budget: float) -> None:
        self.tick(now)
        self.bucket -= budget
