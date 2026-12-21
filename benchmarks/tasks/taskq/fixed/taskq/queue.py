from dataclasses import dataclass


class StaleLease(Exception):
    pass


@dataclass
class Job:
    name: str
    priority: int
    seq: int
    ready_at: float
    attempts: int = 0


@dataclass(frozen=True)
class Lease:
    token: int
    name: str
    attempt: int


class Queue:
    def __init__(self, clock, lease=30, max_attempts=3, base_delay=1, max_delay=60):
        self._clock = clock
        self._lease = lease
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._max_delay = max_delay
        self._waiting = []
        self._leases = {}
        self._seq = 0
        self._token = 0
        self.dead = []

    def __len__(self):
        self._reap()
        return len(self._waiting) + len(self._leases)

    def push(self, name, priority=0, delay=0):
        self._reap()
        if any(job.name == name for job in [*self._waiting, *(job for job, _ in self._leases.values())]):
            raise ValueError(f"{name} is already queued")
        self._seq += 1
        self._waiting.append(Job(name, priority, self._seq, self._clock() + delay))

    def pop(self):
        self._reap()
        now = self._clock()
        ready = [job for job in self._waiting if job.ready_at <= now]
        if not ready:
            return None
        job = min(ready, key=lambda j: (-j.priority, j.seq))
        self._waiting.remove(job)
        job.attempts += 1
        self._token += 1
        self._leases[self._token] = (job, now + self._lease)
        return Lease(self._token, job.name, job.attempts)

    def ack(self, lease):
        self._take(lease)

    def nack(self, lease):
        self._fail(self._take(lease), self._clock())

    def cancel(self, name):
        self._reap()
        for job in self._waiting:
            if job.name == name:
                self._waiting.remove(job)
                return True
        for token, (job, _) in self._leases.items():
            if job.name == name:
                del self._leases[token]
                return True
        return False

    def next_ready_at(self):
        self._reap()
        times = [max(job.ready_at, self._clock()) for job in self._waiting]
        times += [ends + self._delay(job) for job, ends in self._leases.values() if job.attempts < self._max_attempts]
        return min(times, default=None)

    def _delay(self, job):
        return min(self._base_delay * 2 ** (job.attempts - 1), self._max_delay)

    def _take(self, lease):
        self._reap()
        if lease.token not in self._leases:
            raise StaleLease(lease.name)
        return self._leases.pop(lease.token)[0]

    def _fail(self, job, at):
        if job.attempts >= self._max_attempts:
            self.dead.append(job.name)
        else:
            job.ready_at = at + self._delay(job)
            self._waiting.append(job)

    def _reap(self):
        now = self._clock()
        for token, (job, ends_at) in list(self._leases.items()):
            if ends_at <= now:
                del self._leases[token]
                self._fail(job, ends_at)
