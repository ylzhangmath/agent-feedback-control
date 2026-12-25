"""Prefix observer. No task, tool, language model or outcome access."""

from dataclasses import dataclass, field
from typing import Literal
from math import isfinite

SHARE = 0.06
UNKNOWN = "?"


@dataclass(frozen=True)
class Receipt:
    goal: str
    basis: str
    obligation: str
    kind: Literal["check", "resolve", "prepare", "choices"]
    slot: str
    value: bool | str | int | float | tuple[str, ...]
    source: str


@dataclass(frozen=True)
class Frame:
    seq: int
    goal: str
    required: tuple[str, ...]
    objects: tuple[tuple[str, str], ...]
    basis: str  # dependency fingerprint, not a request id
    receipts: tuple[Receipt, ...]
    remaining: dict
    capacity: dict
    reserve: dict
    present: bool | None = None
    complete: bool = True
    pending: bool = False
    waiting: bool = False
    block: str = ""  # local or global
    slots: tuple[tuple[str, str, str], ...] = ()  # declared objective, kind, gap
    all_requirements: bool = False
    all_preparation: bool = False
    minimum: dict | None = None  # necessary for every recovery, including close
    feasible: dict | None = (
        None  # upper cost of an available legal path, including close
    )


def period(history):
    """Shortest equal adjacent suffix blocks, without a preset period."""
    for p in range(1, len(history) // 2 + 1):
        if history[-p:] == history[-2 * p : -p]:
            return p
    return 0


def joint_tick(old, gain, prep, unknown):
    if gain or prep:
        return 0
    return UNKNOWN if unknown or old == UNKNOWN else old + 1


def peak_update(peak, current):
    return current if len(current) >= len(peak) else peak


def fits(remaining, costs):
    if not costs or any(v < 0 for v in costs.values()):
        return None
    if any(k in remaining and remaining[k] < v for k, v in costs.items()):
        return False
    return True if costs.keys() <= remaining.keys() else None


def opportunity(e):
    # No inference of feasibility from a heuristic closing reserve.
    if e.block == "global":
        return "blocked"
    if e.pending or e.waiting or not e.complete:
        return UNKNOWN
    minimum, path = fits(e.remaining, e.minimum), fits(e.remaining, e.feasible)
    if minimum is False:
        return "conflict" if path else "insufficient"
    if path:
        return "feasible"
    return "lower_only" if minimum else UNKNOWN


@dataclass
class Clock:
    ticks: int = 0
    spent: dict = field(default_factory=dict)
    status: str = "lower"

    def tick(self, reset, uncertain, active, usage):
        if reset:
            self.ticks, self.spent, self.status = 0, {}, "known"
        else:
            if uncertain:
                self.status = UNKNOWN
            if active:
                self.ticks += 1
                for k, v in usage.items():
                    self.spent[k] = self.spent.get(k, 0) + v

    def read(self, capacity):
        return dict(
            steps=self.ticks,
            status=self.status,
            spent=self.spent.copy(),
            share=max(
                (self.spent.get(k, 0) / v for k, v in capacity.items() if v > 0),
                default=None,
            ),
        )


def evidence(e):
    """Only adapters may attest the relationship of a slot to a specific gap."""
    values = {}
    ignored = 0
    for r in e.receipts:
        if (r.goal, r.basis) != (e.goal, e.basis) or r.obligation not in e.required:
            ignored += 1
            continue
        if r.kind != "check" and (r.obligation, r.kind, r.slot) not in e.slots:
            ignored += 1
            continue
        if not r.source or (r.kind != "check" and not r.slot):
            return {}, ignored, "unbound"
        v = r.value
        if r.kind == "check" and type(v) is bool:
            key = (r.obligation, "check", "")
        elif r.kind == "prepare" and v is True:
            key = (r.obligation, r.kind, r.slot)
        elif r.kind == "resolve" and (
            type(v) in (int, str) or (type(v) is float and isfinite(v))
        ):
            key = (r.obligation, r.kind, r.slot)
        elif r.kind == "choices" and isinstance(v, tuple):
            v = tuple(sorted(set(v)))
            key = (r.obligation, r.kind, r.slot)
        else:
            return {}, ignored, "invalid"
        if key in values and values[key] != v:
            return {}, ignored, "conflict"
        values[key] = v
    return values, ignored, ""


class Observer:
    def __init__(self):
        self.previous = None
        self.segment = None
        self.disputed = set()
        self.clear()

    def clear(self):
        self.cache = {}
        self.prior = {}
        self.peak = set()
        self.tail = []
        self.effects = []
        self.delivery = Clock()
        self.information = Clock()
        self.joint = 0
        self.anchored = False
        self.informed = False

    def step(self, e: Frame):
        prev = self.previous
        self.previous = e
        segment = (e.goal, tuple(sorted(e.required)))
        revised = self.segment is not None and self.segment != segment
        self.segment = segment
        gap = e.seq != (prev.seq + 1 if prev else 1)
        values, ignored, problem = evidence(e)
        if revised:
            self.clear()
            self.disputed.clear()
        if (
            not e.complete
            or gap
            or e.pending
            or not e.goal
            or not e.basis
            or not e.required
        ):
            problem = "gap" if gap else "pending" if e.pending else "incomplete"
        current = self.cache.get(e.basis, {})
        if any(k in current and current[k] != v for k, v in values.items()):
            problem = "conflict"
        if problem == "conflict":
            self.disputed.add(e.basis)
        if e.basis in self.disputed:
            problem = "conflict"
        if problem:
            self.clear()
            current, values = {}, {}
            self.joint = UNKNOWN
            self.delivery.status = self.information.status = UNKNOWN

        fresh = sorted(k for k in values if k not in current)
        current.update(values)
        if not problem:
            self.cache[e.basis] = current
        proofs = {k[0]: v for k, v in current.items() if k[1] == "check"}
        passed = {i for i, v in proofs.items() if v}
        failed = set(proofs) - passed
        unknown = set(e.required) - set(proofs)
        gain = {i for i in passed if self.prior.get(i) is False}
        loss = {i for i in failed if self.prior.get(i) is True}
        first = passed - self.prior.keys()
        expired = self.prior.keys() - proofs.keys()
        self.prior = proofs
        full = bool(proofs) and not unknown
        drop, lost = None, None
        if full:
            self.peak = peak_update(self.peak, passed)
            drop = len(self.peak) - len(passed)
            lost = sorted(self.peak - passed)

        # A first certificate is information, not an observed transition from fail.
        active = not (problem or e.waiting or e.block)
        inc = bool(gain)
        prep = bool(fresh)
        opaque = not e.all_preparation
        if (self.anchored or self.informed) and prev:
            metered = e.capacity == prev.capacity and all(
                k in prev.remaining
                and k in e.remaining
                and e.remaining[k] <= prev.remaining[k]
                for k in e.capacity
            )
            if not metered:
                self.anchored = self.informed = False
                self.delivery = Clock(status=UNKNOWN)
                self.information = Clock(status=UNKNOWN)
                self.joint = UNKNOWN

        # Preparation can be observed before the first comparable acceptance.
        if not problem:
            usage = (
                {k: prev.remaining[k] - e.remaining[k] for k in e.capacity}
                if self.anchored or self.informed
                else {}
            )
            if self.anchored or full:
                self.delivery.tick(inc, not full, active and self.anchored, usage)
                self.anchored = True
            if self.informed or prep or full:
                tick = active and self.informed
                self.information.tick(prep, opaque and active, tick, usage)
                if tick or prep or inc:
                    self.joint = joint_tick(self.joint, inc, prep, opaque or not full)
                self.informed = True

        d = self.delivery.read(e.capacity) if self.anchored else None
        info = self.information.read(e.capacity) if self.informed else None

        # No operation name or action fingerprint in this structural projection.
        if not active or not full:
            self.tail.clear()
            self.effects.clear()
        else:
            self.tail.append(
                (
                    segment,
                    tuple(sorted(e.objects)),
                    e.basis,
                    e.present,
                    tuple(sorted(current.items())),
                    e.all_requirements,
                    e.all_preparation,
                )
            )
            self.effects.append((e.seq, inc, bool(loss), prep, opaque))
        p = period(self.tail)
        loop = "none"
        start = None
        if p:
            start = self.effects[-2 * p][0]
            _, adds, losses, news, missing = zip(*self.effects[-p:])
            if any(news):
                loop = "learning"
            elif any(adds) and any(losses):
                loop = "reversible"
            elif any(adds) or any(losses):
                loop = "changing"
            else:
                loop = "structural" if any(missing) else "no_gain"

        ready = UNKNOWN
        if not problem:
            if failed or e.present is False:
                ready = "no"
            elif full and e.all_requirements and e.present is True:
                ready = "yes"
        direction = (
            "failed" if failed else "materials" if full and e.present else UNKNOWN
        )
        reserve = fits(e.remaining, e.reserve)
        window = opportunity(e) if not problem else UNKNOWN
        screens = {k: UNKNOWN for k in ("S2", "S3", "S4", "S5")}
        if (
            full
            and d
            and d["share"] is not None
            and e.capacity.keys() <= e.remaining.keys()
            and active
            and not revised
        ):
            s2 = d["share"] >= SHARE
            s3 = s2 and info["share"] >= SHARE
            s4 = s3 and loop not in ("learning", "changing") and (p > 0 or drop > 0)
            for k, v in zip(screens, (s2, s3, s4)):
                screens[k] = "Y" if v else "N"
            if (
                reserve is True
                and direction != UNKNOWN
                and window not in ("insufficient", "conflict", "blocked")
            ):
                screens["S5"] = screens["S4"]
        # Strict answer concerns observable no-gain recurrence, never authorization.
        strict = UNKNOWN
        if full and active and e.all_requirements and e.all_preparation and not revised:
            if inc or prep:
                strict = "progress"
            elif (
                loop == "no_gain"
                and screens["S4"] == "Y"
                and d["status"] != UNKNOWN
                and info["status"] != UNKNOWN
            ):
                strict = "no_gain"
        return dict(
            seq=e.seq,
            issue=problem,
            ignored=ignored,
            revised=revised,
            block=e.block,
            waiting=e.waiting,
            active=bool(active),
            passed=sorted(passed),
            failed=sorted(failed),
            unknown=sorted(unknown),
            gained=sorted(gain),
            lost=sorted(loss),
            first=sorted(first),
            expired=sorted(expired),
            facts=fresh,
            opaque=opaque,
            drop=drop,
            peak_loss=lost,
            delivery=d,
            information=info,
            joint=self.joint if self.informed else UNKNOWN,
            start=start,
            period=p,
            loop=loop,
            strict=strict,
            ready=ready,
            direction=direction,
            reserve=reserve,
            window=window,
            **screens,
        )
