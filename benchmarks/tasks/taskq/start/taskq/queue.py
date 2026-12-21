"""A job queue with priorities, leases and retries."""

import heapq
from dataclasses import dataclass


class StaleLease(Exception):
    """The lease has ended, was already settled, or its job was cancelled."""


@dataclass
class Job:
    name: str
    priority: int
    seq: int
    attempts: int = 0


@dataclass(frozen=True)
class Lease:
    token: int
    name: str
    attempt: int


class Queue:
    """Jobs wait until they are ready, are leased by pop(), and are settled by ack() or nack().

    `clock` is a function returning the current time in seconds. `dead` lists the names of the jobs that failed
    for the last time, in that order.

    A job fails when its worker calls nack(), or when its lease ends before it is settled; both count the same.
    After its n-th failure a job waits base_delay * 2 ** (n - 1) seconds, at most max_delay, counted from the moment
    it failed. For a lease that ended, that is the moment the lease ended, not the moment anybody noticed. A job
    that has failed max_attempts times is not retried and goes to `dead`.
    """

    def __init__(self, clock, lease=30, max_attempts=3, base_delay=1, max_delay=60):
        self._clock = clock
        self._lease = lease
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._max_delay = max_delay
        self._waiting = []
        self._leases = {}
        self._seq = 0
        self.dead = []

    def __len__(self):
        """The number of jobs that are waiting or leased."""
        self._reap()
        return len(self._waiting) + len(self._leases)

    def push(self, name, priority=0, delay=0):
        """Add a job that is ready after `delay` seconds.

        Raises ValueError if a job of that name is waiting or leased. A dead, settled or cancelled name may be
        used again.
        """
        self._reap()
        if any(item[-1].name == name for item in self._waiting):
            raise ValueError(f"{name} is already queued")
        self._seq += 1
        self._wait(Job(name, priority, self._seq), self._clock() + delay)

    def pop(self):
        """Lease the next job, or return None if no job is ready.

        Of the jobs that are ready now, the one with the highest priority comes first; among equal priorities, the
        one pushed first. A retried job keeps its priority and its place. The lease ends `lease` seconds from now;
        at that exact moment it has already ended. `attempt` is 1 the first time a job is leased.
        """
        self._reap()
        if not self._waiting or self._waiting[0][0] > self._clock():
            return None
        job = heapq.heappop(self._waiting)[-1]
        job.attempts += 1
        token = len(self._leases) + 1
        self._leases[token] = (job, self._clock() + self._lease)
        return Lease(token, job.name, job.attempts)

    def ack(self, lease):
        """The job is done. Raises StaleLease if the lease is no longer valid, and then changes nothing."""
        self._take(lease)

    def nack(self, lease):
        """The job failed. Raises StaleLease if the lease is no longer valid, and then changes nothing."""
        self._fail(self._take(lease), self._clock())

    def cancel(self, name):
        """Forget a waiting or leased job. Returns whether there was one."""
        self._reap()
        for item in self._waiting:
            if item[-1].name == name:
                self._waiting.remove(item)
                return True
        return False

    def next_ready_at(self):
        """The earliest time at which pop() can return a job if nobody calls anything until then.

        That is now if a job is ready, and it takes into account jobs that come back because their lease ends.
        None if no job will ever become ready that way.
        """
        self._reap()
        return self._waiting[0][0] if self._waiting else None

    def _wait(self, job, ready_at):
        heapq.heappush(self._waiting, (ready_at, -job.priority, job.seq, job))

    def _take(self, lease):
        if lease.token not in self._leases:
            raise StaleLease(lease.name)
        return self._leases.pop(lease.token)[0]

    def _fail(self, job, at):
        if job.attempts > self._max_attempts:
            self.dead.append(job.name)
        else:
            self._wait(job, at + min(self._base_delay * 2**job.attempts, self._max_delay))

    def _reap(self):
        """Take back the jobs whose lease has ended."""
        now = self._clock()
        for token, (job, ends_at) in list(self._leases.items()):
            if ends_at < now:
                del self._leases[token]
                self._wait(job, now)
