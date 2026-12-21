import heapq


class CycleError(ValueError):
    def __init__(self, cycle):
        super().__init__("circular dependency: " + ", ".join(cycle))
        self.cycle = cycle


def topo_order(deps):
    needs = {job: set(names) for job, names in deps.items()}
    for names in deps.values():
        for name in names:
            needs.setdefault(name, set())
    users = {job: [] for job in needs}
    for job, names in needs.items():
        for name in names:
            users[name].append(job)
    left = {job: len(names) for job, names in needs.items()}
    ready = [job for job, count in left.items() if count == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        job = heapq.heappop(ready)
        order.append(job)
        for user in users[job]:
            left[user] -= 1
            if left[user] == 0:
                heapq.heappush(ready, user)
    if len(order) < len(needs):
        rest = set(needs) - set(order)
        path, job = [], min(rest)
        while job not in path:
            path.append(job)
            job = min(needs[job] & rest)
        raise CycleError(path[path.index(job):])
    return order
