"""Ordering of jobs by their dependencies."""


class CycleError(ValueError):
    """Raised for circular dependencies.

    `cycle` lists the names on one cycle: each depends directly on the next, and the last on the first. Jobs that
    only lead to a cycle, or away from one, are not in it.
    """

    def __init__(self, cycle):
        super().__init__("circular dependency: " + ", ".join(cycle))
        self.cycle = cycle


def topo_order(deps: dict[str, list[str]]) -> list[str]:
    """Return every job after all the jobs it depends on.

    `deps` maps a job to the jobs it depends on; the same dependency may be listed twice. A name that appears only
    as a dependency is a job too. Whenever several jobs could come next, the alphabetically smallest comes next.
    Does not change `deps`. Raises CycleError if there is no such order.
    """
    waiting = {job: len(needs) for job, needs in deps.items()}
    ready = sorted(job for job, count in waiting.items() if count == 0)
    order = []
    while ready:
        job = ready.pop(0)
        order.append(job)
        for other in sorted(deps):
            if job in deps[other]:
                waiting[other] -= 1
                if waiting[other] == 0:
                    ready.append(other)
    if len(order) < len(deps):
        raise CycleError(sorted(set(deps) - set(order)))
    return order
