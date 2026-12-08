"""Integer-ms preemptive uniprocessor model; no OS scheduling claims."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Task:
    name: str
    c: int
    period: int
    deadline: int

    def __post_init__(self):
        if not (0 < self.c and 0 < self.deadline <= self.period):
            raise ValueError('Require C>0 and 0<D<=T')


BASE = [Task('Safety', 2, 20, 20), Task('Flow', 4, 50, 15), Task('AI', 8, 100, 80)]


def simulate(tasks, policy='EDF', horizon=200, soft=None, intelligent=False):
    if policy not in ('RM', 'DM', 'EDF'):
        raise ValueError(policy)
    jobs, timeline = [], []
    soft_jobs = [dict(j, order=i, remaining=j['cost'], finish=None) for i, j in enumerate(soft or [])]
    for t in range(horizon):
        for index, task in enumerate(tasks):
            if t % task.period == 0:
                jobs.append(dict(task=task.name, index=index, release=t,
                                 deadline=t+task.deadline, remaining=task.c, finish=None))
        ready = [j for j in jobs if j['remaining'] > 0]
        if ready:
            def priority(j):
                task = tasks[j['index']]
                return ({'RM':task.period, 'DM':task.deadline, 'EDF':j['deadline']}[policy],
                        j['release'], j['index'])
            job = min(ready, key=priority)
            label = job['task']
        else:
            available = [j for j in soft_jobs if j['release'] <= t and j['remaining'] > 0]
            job = min(available, key=lambda j: (-j['risk'] if intelligent else j['release'], j['order'])) if available else None
            label = job['id'] if job else 'idle'
        if job:
            job['remaining'] -= 1
            if job['remaining'] == 0:
                job['finish'] = t+1
        if timeline and timeline[-1]['task'] == label:
            timeline[-1]['end'] = t+1
        else:
            timeline.append(dict(start=t, end=t+1, task=label))
    # Include unfinished jobs whose deadlines fall inside the observation window.
    assessed = [j for j in jobs if j['deadline'] <= horizon]
    misses = [j for j in assessed if j['finish'] is None or j['finish'] > j['deadline']]
    return dict(policy=policy, horizon=horizon, utilization=sum(t.c/t.period for t in tasks),
                deadline_misses=len(misses), assessed_jobs=len(assessed), jobs=jobs,
                misses=misses, timeline=timeline, soft_jobs=soft_jobs)


def response_time(tasks, policy):
    ordered = sorted(tasks, key=lambda t: (t.period if policy == 'RM' else t.deadline, tasks.index(t)))
    result = {}
    for i, task in enumerate(ordered):
        r = task.c
        while r <= task.deadline:
            nxt = task.c + sum(math.ceil(r/h.period)*h.c for h in ordered[:i])
            if nxt == r:
                break
            r = nxt
        result[task.name] = dict(response_bound_ms=r, deadline_ms=task.deadline, schedulable=r <= task.deadline)
    return result


def edf_demand(tasks):
    """Exact synchronous constrained-deadline check over one hyperperiod.

    For U<=1, dbf(t+H)=dbf(t)+UH <= t+H, so the check repeats.
    """
    hyperperiod = math.lcm(*(t.period for t in tasks))
    points = sorted({d for t in tasks for d in range(t.deadline, hyperperiod+1, t.period)})
    violations = []
    for point in points:
        demand = sum(max(0, (point-t.deadline)//t.period+1)*t.c for t in tasks)
        if demand > point:
            violations.append(dict(t=point, demand=demand))
    return dict(hyperperiod=hyperperiod, schedulable=sum(t.c/t.period for t in tasks) <= 1 and not violations,
                violations=violations)
