"""Prefix-only observer. Receives normalized evidence, never a host or task handle."""

from dataclasses import dataclass, field

# Fraction of at least one finite resource spent since last observable change.
# A development hypothesis, not calibrated probabilities or a stopping rule.
SHARE = 0.06


@dataclass
class Observer:
    objects: dict
    goal: str = ""
    evidence: dict = field(default_factory=dict)
    seen: set = field(default_factory=set)
    anchor: dict = field(default_factory=dict)
    prior: str = ""
    last_action: str = ""
    streak: int = 0
    last_seq: int = 0

    def step(self, event):
        b, cap = event["budget"], event["capacity"]
        goal = event["goal"]
        changed_goal = bool(self.goal and self.goal != goal)
        self.goal = goal
        gap = event["seq"] != self.last_seq + 1
        self.last_seq = event["seq"]
        objects = event["objects"]
        delta = sorted(
            k
            for k in objects.keys() | self.objects.keys()
            if self.objects.get(k) != objects.get(k)
        )
        missing = sorted(self.objects.keys() - objects.keys())
        self.objects = objects.copy()
        version = event["version"]
        complete = (
            event["complete"]
            and not event["pending"]
            and not gap
            and bool(version and goal)
        )
        if changed_goal or not complete:
            self.evidence.clear()
            self.seen.clear()
            self.prior = ""
            self.last_action = ""
            self.streak = 0
        # Check IDs are the bit positions of a goal-specific, ordered public list.
        # Only an observed comparison can supply a loss; invalidation is unknown.
        before = self.evidence.get(version, "")
        check = event["check"] if complete else ""
        if check:
            self.evidence[version] = check
        current = self.evidence.get(version, "")
        gains = [
            i
            for i, (a, c) in enumerate(zip(self.prior, check))
            if a == "0" and c == "1"
        ]
        losses = [
            i
            for i, (a, c) in enumerate(zip(self.prior, check))
            if a == "1" and c == "0"
        ]
        if check:
            self.prior = check
        facts = set(event["facts"])
        new = len(facts - self.seen) if complete else None
        if complete:
            self.seen.update(facts)
        info = bool(new or (check and check != before))
        # This simple exact-repeat baseline is never read by the classifier.
        action = event["action"] if complete else ""
        self.streak = (
            self.streak + 1
            if action and self.last_action == action
            else int(bool(action))
        )
        self.last_action = action
        blocked = event["block"]
        reset = (
            not complete or info or delta or changed_goal or blocked or not self.anchor
        )
        if reset:
            self.anchor = b.copy()
        spent = max(
            ((self.anchor[k] - b[k]) / v for k, v in cap.items() if v > 0), default=0
        )
        reserve = event["reserve"]
        spare = min((b[k] // v for k, v in reserve.items() if v > 0), default=None)
        # Neither absence of a file edit nor an empty receipt suffices.
        repeated = not reset and bool(facts or check)
        if not complete:
            state = "unknown"
        elif blocked:
            state = "blocked"
        elif changed_goal:
            state = "revised"
        elif delta:
            state = "changed"
        elif info:
            state = "exploration"
        elif repeated and spent >= SHARE:
            if current and set(current) == {"1"} and event["present"]:
                state = "review_stop"
            else:
                state = "review_strategy"
        elif repeated:
            state = "watch"
        else:
            state = "unknown"
        return dict(
            state=state,
            goal=goal,
            version=version,
            changed=delta,
            removed=missing,
            novel=new,
            checks=current or None,
            gains=gains,
            losses=losses,
            gap=gap,
            covered=len(current),
            baseline=self.streak >= 3,
            spent=round(spent, 6),
            low=spare is not None and spare <= 1,
            spare=spare,
        )
