"""Private side of 24 original projects. Only rendered workspace files go to dsh."""

import json
from dataclasses import dataclass
from random import Random

CASES = {}
GROUPS = ("repair", "extension", "analysis", "audit")
SEEDS = (17, 89, 311, 457, 907)  # example, work, held-out small / larger / stress
SIZES = (3, 18, 1, 9, 43)


@dataclass
class Project:
    name: str
    group: str
    title: str
    modules: tuple
    spec: str
    starter: tuple
    factory: object

    def example(self, index):
        data, detail, result = self.factory(Random(SEEDS[index]), SIZES[index])
        return json.loads(json.dumps([data, detail, result], allow_nan=False))


def case(
    group,
    title,
    modules,
    spec,
    first="raise NotImplementedError",
    last="raise NotImplementedError",
):
    def register(factory):
        key = factory.__name__
        assert group in GROUPS and key not in CASES
        CASES[key] = Project(
            key, group, title, tuple(modules.split()), spec, (first, last), factory
        )
        return factory

    return register


@case(
    "repair",
    "增量构建与失效传播",
    "manifest planner",
    """
Repair incremental builds. nodes is the complete list of distinct targets. edges are
[prerequisite, dependent]. prepare returns sorted distinct dirty nodes (seeds in
changed plus all transitive dependents, ignoring unknown seeds and edges with
unknown endpoints). resolve builds ONLY dirty nodes in parallel waves, each wave
a sorted array of all currently ready targets. Clean prerequisites are satisfied.
Repeated edges count once. Return {"waves": [...], "blocked": [...]} including any
progress before cycles. blocked is the sorted unbuilt remainder, not just cycle members.""",
    "return sorted(data['changed'])",
    "return {'waves': [[x] for x in prepared], 'blocked': []}",
)
def incremental(r, n):
    nodes = [f"t{i}" for i in range(n + 5)]
    edges = [[nodes[i], nodes[r.randrange(i + 1, len(nodes))]] for i in range(n + 2)]
    edges += [edges[0], ["z", "t0"], ["t1", "t2"], ["t2", "t3"]]
    if n % 2:
        edges.append(["t3", "t1"])
    changed = ["t0", "t1", "z", r.choice(nodes)]
    dirty = set(nodes) & set(changed)
    for _ in nodes:
        dirty |= {v for u, v in edges if u in dirty and v in nodes}
    left = dirty.copy()
    waves = []
    while ready := sorted(left - {v for u, v in edges if u in left}):
        waves.append(ready)
        left.difference_update(ready)
    return (
        dict(nodes=nodes, edges=edges, changed=changed),
        sorted(dirty),
        dict(waves=waves, blocked=sorted(left)),
    )


@case(
    "repair",
    "跨时区预约与候补晋级",
    "normalize allocation",
    """
bookings rows [id,rev,room,start,duration,priority,status] are unordered; revisions
per id are unique. Latest wins, even on a move or cancellation. Keep only live rows
with positive duration and known room. Convert ISO timestamps to UTC epoch minutes.
prepare returns [id,room,startMinute,endMinute,priority] sorted by id.
resolve accepts in descending priority, then ascending start, then id. Rooms have
one slot. Half-open intervals may touch. Blackouts [room,startISO,minutes] block
all priorities. Return accepted and waitlisted id arrays in decision order in
{"accepted": [...], "waitlisted": [...]}.""",
    "return sorted([b[0],b[2],b[3],b[4],b[5]] for b in data['bookings'] if b[-1]=='live')",
    "return {'accepted':[x[0] for x in prepared], 'waitlisted':[]}",
)
def bookings(r, n):
    import datetime as dt

    epoch = dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc)

    def stamp(m):
        return (
            (epoch + dt.timedelta(minutes=m))
            .astimezone(dt.timezone(dt.timedelta(hours=r.choice([-5, 0, 3]))))
            .isoformat()
        )

    def minute(s):
        return int(dt.datetime.fromisoformat(s).timestamp()) // 60

    rows = []
    for i in range(n + 5):
        for v in range(1, 2 + i % 3):
            rows.append(
                [
                    f"b{i}",
                    v,
                    r.choice("ABA?"),
                    stamp(10 * r.randrange(10)),
                    r.choice([10, 20, 30, 0]),
                    r.randint(1, 3),
                    "off" if i % 5 == 1 and v > 1 else "live",
                ]
            )
    rows += [
        ["X", 1, "A", stamp(0), 20, 9, "live"],
        ["Y", 1, "A", stamp(20), 10, 9, "live"],
        ["Z", 1, "A", stamp(25), 10, 10, "live"],
    ]
    r.shuffle(rows)
    latest = {b[0]: b for b in sorted(rows, key=lambda b: b[1])}
    detail = sorted(
        [i, k, minute(t), minute(t) + d, p]
        for i, v, k, t, d, p, s in latest.values()
        if s == "live" and d > 0 and k in ["A", "B"]
    )
    bans = [["A", stamp(40), 20], ["B", stamp(0), 10]]
    used = {(k, m) for k, t, d in bans for m in range(minute(t), minute(t) + d)}
    good, bad = [], []
    for i, k, a, b, p in sorted(detail, key=lambda x: (-x[4], x[2], x[0])):
        cells = {(k, m) for m in range(a, b)}
        if cells & used:
            bad.append(i)
        else:
            good.append(i)
            used |= cells
    return (
        dict(bookings=rows, rooms=["A", "B"], blackouts=bans),
        detail,
        dict(accepted=good, waitlisted=bad),
    )


@case(
    "repair",
    "分片事件重放与库存原子转移",
    "journal inventory",
    """
Merge partitions (list of lists of [seq,id,src,dst,units]) globally by integer
seq then id. Exact duplicate events may repeat. First occurrence per id wins,
even if invalid. prepare returns those whole rows in that order. resolve starts
from balances and applies valid transfers atomically. Reject unknown endpoints,
nonpositive sizes, self transfers and insufficient funds, without side effects.
Record rejected ids in decision order. Return {"balances": object,"rejected": array,
"moved": total successful units}. Do not allow negative balances.""",
    "return sum(data['partitions'],[])",
    """balances=data['balances'].copy()
for _,_,a,b,q in prepared:
    balances[a]=balances.get(a,0)-q
    balances[b]=balances.get(b,0)+q
return dict(balances=balances,rejected=[],moved=0)""",
)
def transfers(r, n):
    bal = dict(A=11, B=4, C=0, D=3)
    rows = [
        [i // 2, f"x{i}", r.choice("ABCD"), r.choice("ABCD?"), r.randint(-1, 8)]
        for i in range(n * 3 + 5)
    ]
    rows += [[-1, "x0", "A", "C", 6], [0, "b", "C", "D", 6], rows[-1]]
    r.shuffle(rows)
    seen = {}
    for x in sorted(rows, key=lambda x: x[:2]):
        seen.setdefault(x[1], x)
    final = bal.copy()
    reject = []
    moved = 0
    for _, i, a, b, q in seen.values():
        if b not in bal or a == b or not 0 < q <= final[a]:
            reject.append(i)
        else:
            final[a] -= q
            final[b] += q
            moved += q
    return (
        dict(balances=bal, partitions=[rows[j::3] for j in range(3)]),
        list(seen.values()),
        dict(balances=final, rejected=reject, moved=moved),
    )


@case(
    "repair",
    "分层配置递归合并与变量引用",
    "overlay expand",
    """
Merge layers from low to high recursively. null deletes a key, array/scalar
replaces, objects merge into an empty object if prior value isn't an object.
prepare returns merged object before expansion. resolve returns the expanded
object. Only a whole string starting with @ references a dot-separated object
path from root; follow references transitively including inside arrays/objects.
Missing paths become "<missing>"; on re-entering a referenced path in the
current expansion chain use "<cycle>". References here target scalar leaves.
Do not treat a sibling's reference as a cycle.""",
    """out={}
for layer in data['layers']: out.update(layer)
return out""",
    "return prepared",
)
def config(r, n):
    core = {f"k{i}": f"@base.k{i - 1}" if i else n for i in range(n + 1)}
    layers = [
        dict(base=core, old=1, extra=[1, 2], tag="@base.k0", env=42),
        dict(
            base=dict(disabled=True, k0=r.randrange(999)),
            a="@b",
            b="@a",
            old=None,
            extra=["@tag", "@tag", "@base.missing"],
            env=dict(mode="@tag"),
        ),
        dict(base=dict(disabled=None), clone=f"@base.k{n}", message="ok @tag"),
    ]
    merged = dict(
        base={**core, "k0": layers[1]["base"]["k0"]},
        tag="@base.k0",
        env=layers[1]["env"],
        a="@b",
        b="@a",
        extra=layers[1]["extra"],
        **{"clone": layers[-1]["clone"], "message": "ok @tag"},
    )
    v = merged["base"]["k0"]
    final = dict(
        base={k: v for k in core},
        tag=v,
        env=dict(mode=v),
        a="<cycle>",
        b="<cycle>",
        extra=[v, v, "<missing>"],
        clone=v,
        message="ok @tag",
    )
    return dict(layers=layers), merged, final


@case(
    "repair",
    "过期缓存、写回与容量淘汰",
    "timeline cache",
    """
events [time,sequence,op,key,value,size,ttl] arrive shuffled. prepare sorts by
(time,sequence), removes exact duplicates and returns rows. resolve simulates
a byte-size LRU cache. Before each event expire entries with expiry <= time.
get promotes hits. delete removes if present. put always removes old key first.
Skip nonpositive ttl or size or oversize items; otherwise evict least recently
used until it fits and set expiry=time+ttl. Return {"reads":[values or null
on miss in time order],"evicted":[capacity victim keys in order],"keys":[keys
from oldest to newest at end]}. Expiry and deletion do not count as eviction.""",
    "return sorted(data['events'],key=lambda row:row[0])",
    """items={}; reads=[]
for t,s,op,k,v,size,ttl in prepared:
    if op=='put': items[k]=v
    if op=='get': reads.append(items.get(k))
return dict(reads=reads,evicted=[],keys=list(items))""",
)
def lru(r, n):
    rows = [
        [0, 0, "put", "a", 7, 3, 5],
        [0, 1, "put", "b", 6, 2, 6],
        [1, 2, "get", "a", 0, 0, 0],
        [1, 3, "put", "c", 5, 3, 4],
        [5, 4, "get", "a", 0, 0, 0],
    ]
    rows += [
        [
            5 + i // 2,
            i + 5,
            r.choice(["get", "put", "put", "delete"]),
            r.choice("abcd"),
            i,
            r.randrange(1, 9),
            r.randrange(7),
        ]
        for i in range(n * 3)
    ]
    items = {}
    evicted = []
    reads = []
    for t, s, op, k, v, size, ttl in rows:
        items = {a: b for a, b in items.items() if b[2] > t}
        old = items.pop(k, None)
        if op == "get":
            reads.append(old[0] if old else None)
            if old:
                items[k] = old
        if op == "put" and ttl > 0 and size <= 6:
            while sum(x[1] for x in items.values()) + size > 6:
                x = next(iter(items))
                del items[x]
                evicted.append(x)
            items[k] = (v, size, t + ttl)
    source = rows + rows[1::4]
    r.shuffle(source)
    return (
        dict(events=source, capacity=6),
        rows,
        dict(reads=reads, evicted=evicted, keys=list(items)),
    )


@case(
    "repair",
    "交通换乘与最早可达路径",
    "timetable journey",
    """
Prepare a timetable from legs [id,from,to,departure,arrival] in absolute minutes.
Apply delays [id,minutes] cumulatively to both times, exclude canceled ids and
nonpositive trip durations, sort by departure then id. resolve answers queries
[from,to,start] in input order. First leg may leave at start; each transfer must
allow at least gap minutes. Choose earliest arrival, then fewest legs, then
lexicographically smallest id list. Return array of [arrival,idList] or null for
unreachable, [start,[]] if from==to. Paths can require waiting.""",
    "return sorted(data['legs'],key=lambda x:x[3])",
    """return [next(([b,[i]] for i,a,z,t,b in prepared if a==u and z==v and t>=s),None)
        for u,v,s in data['queries']]""",
)
def transit(r, n):
    legs = [
        ["p", "A", "B", 0, 5],
        ["q", "B", "D", 8, 12],
        ["r", "A", "D", 1, 14],
        ["s", "A", "D", 4, 14],
        ["z", "B", "C", 7, 6],
    ]
    for i in range(n * 2):
        t = r.randint(2, 24)
        u, v = r.sample("ABCD", 2)
        legs.append([f"l{i}", u, v, t, t + r.randint(2, 9)])
    delays = [["p", 1], ["p", 1], ["r", 2], ["l1", 4]]
    banned = ["l0", "s"] if n % 2 else ["l1"]
    timetable = []
    for i, u, v, a, b in legs:
        d = sum(t for k, t in delays if k == i)
        if b > a and i not in banned:
            timetable.append([i, u, v, a + d, b + d])
    timetable.sort(key=lambda x: (x[3], x[0]))
    queries = [
        ["A", "D", 0],
        ["B", "C", 3],
        ["A", "A", 9],
        ["D", "X", 0],
        ["C", "A", 4],
    ]
    result = []
    for u, v, s in queries:
        arrivals = {u: [(s, 0, [])]}
        for i, a, b, t, e in timetable:
            paths = [
                (m + 1, path + [i])
                for w, m, path in arrivals.get(a, [])
                if w + (2 if m else 0) <= t
            ]
            if paths:
                arrivals.setdefault(b, []).append((e, *min(paths)))
        result.append(
            [min(arrivals[v])[0], min(arrivals[v])[2]] if v in arrivals else None
        )
    return (
        dict(legs=legs, delays=delays, canceled=banned, queries=queries, gap=2),
        timetable,
        result,
    )


@case(
    "extension",
    "发布渠道兼容与版本约束求解",
    "versions resolver",
    """
Extend the old exact package lookup to mixed releases: a string "pkg@M.m.p"
or [pkg,version,yanked]. prepare returns {package: [distinct non-yanked versions
highest first]} comparing integer triples, omitting empty packages. A yanked row
overrides duplicates. resolve processes requests [pkg,constraints] in order.
Constraints are a comma-separated conjunction of =, >=, < or ^ followed by a
triple. ^x means >=x but below next major for major>0, next minor for 0.m.p
when m>0, next patch for 0.0.p. Empty constraint allows all. Return a list of
the highest matching version or null. Keep legacy exact lookups working.""",
    """out={}
for x in data['releases']:
    pkg,v=x.split('@')
    out.setdefault(pkg,[]).append(v)
return out""",
    "return [v[1:] if v[1:] in prepared[p] else None for p,v in data['requests']]",
)
def releases(r, n):
    rows = ["a@1.2.0", "a@1.10.0", "b@0.1.0", "b@0.0.3"]
    rows += [
        [r.choice("abc"), f"{r.randrange(3)}.{r.randrange(12)}.{r.randrange(4)}", False]
        for _ in range(n)
    ]
    rows += [["a", "1.10.0", True], ["b", "0.2.0", False]]
    values = set()
    gone = set()
    for x in rows:
        p, v, y = x if isinstance(x, list) else [*x.split("@"), False]
        (gone if y else values).add((p, v))

    def ver(v):
        return tuple(map(int, v.split(".")))

    detail = {}
    for p, v in sorted(values - gone, key=lambda t: ver(t[1]), reverse=True):
        detail.setdefault(p, []).append(v)
    req = [
        ["b", "^0.1.0"],
        ["b", "^0.0.3"],
        ["a", "=1.2.0"],
        ["c", ""],
        ["z", ""],
        ["a", ">=1.0.0,<1.10.0"],
        ["a", "^1.0.0"],
    ]
    r.shuffle(req)

    def valid(x, c):
        if not c:
            return True
        v = ver(c.lstrip("^=<>"))
        if c.startswith("^"):
            k = next((i for i, y in enumerate(v) if y), 2)
            return x >= v and x[: k + 1] == v[: k + 1]
        return x >= v if c.startswith(">=") else x < v if c[0] == "<" else x == v

    return (
        dict(releases=rows, requests=req),
        detail,
        [
            next(
                (
                    v
                    for v in detail.get(p, [])
                    if all(valid(ver(v), c) for c in cs.split(","))
                ),
                None,
            )
            for p, cs in req
        ],
    )


@case(
    "extension",
    "增量同步游标与墓碑分页",
    "changes sync",
    """
Extend the legacy full export to incremental pages. Source rows are [id,value]
(legacy revision 0) or [id,value,revision]; null is a tombstone. prepare
returns canonical [id,value,revision] latest per id, last input wins ties,
ordered by revision then id. A query [cursor,limit,full] starts strictly after
[revision,id] or at start for null. Full exports skip tombstones BEFORE limiting.
resolve returns one [page,nextCursor] per query. Return a null nextCursor unless
there are more eligible rows; otherwise use the last returned row's key.
Limits are positive. Preserve old rows including zero and empty string values.""",
    "return [[k,v,0] for k,v in data['rows']]",
    "return [[prepared[:q[1]],None] for q in data['queries']]",
)
def cursor(r, n):
    rows = [
        ["a", 0],
        ["b", ""],
        ["c", 1],
        ["c", None, 4],
        ["d", 1, 4],
        ["d", 2, 4],
        ["e", None, 3],
    ]
    rows += [[f"x{i // 2}", r.choice([0, None, i]), r.randrange(6)] for i in range(n)]
    best = {}
    for x in rows:
        k, v, j = x if len(x) == 3 else x + [0]
        if k not in best or j >= best[k][2]:
            best[k] = [k, v, j]

    def key(x):
        return [x[2], x[0]]

    detail = sorted(best.values(), key=key)
    queries = [
        [None, 3, True],
        [None, 2, False],
        [[4, "b"], 1, False],
        [[0, "a"], 4, True],
        [[99, "z"], 1, False],
    ]
    out = []
    for cursor_, limit, full in queries:
        ok = [
            x
            for x in detail
            if (not full or x[1] is not None) and (not cursor_ or key(x) > cursor_)
        ]
        out.append([ok[:limit], key(ok[limit - 1]) if len(ok) > limit else None])
    return dict(rows=rows, queries=queries), detail, out


@case(
    "extension",
    "文本索引、短语检索与别名",
    "indexing search",
    """
Extend ASCII word lookup. Prepare {id: [tokens]} from documents [id,text].
Tokenize NFKC normalized then casefolded text into runs of Unicode alphanumeric
characters. Replace each token by its terminal alias from aliases (object),
using the lexicographically smallest member if a cycle is entered. Apply same
pipeline to queries [phrase,limit]. Count overlapping contiguous matches of
the entire token sequence per document. Empty queries match none. resolve returns
for each query a list of [id,count] sorted by decreasing positive count then id,
truncated to limit. Legacy single-word searches must still work.""",
    "return {k:s.lower().split() for k,s in data['documents']}",
    "return [[[k,v.count(q)] for k,v in prepared.items() if q in v][:n] for q,n in data['queries']]",
)
def search(r, n):
    import unicodedata

    terms = ["NY", "nyc", "city", "Straße", "STRASSE", "Ａ", "a", "zz", "bb"]
    docs = [[f"p{i}", "_".join(r.choices(terms, k=12))] for i in range(n)]
    docs += [["z", "a a a A"], ["y", "New! NY, City-nyc"]]
    q = [["a a", 3], ["NYC city", 4], ["!!!", 1], ["straße", 3], ["bb", 4], ["new", 2]]
    alias = dict(ny="nyc", nyc="city", zz="bb", bb="zz")

    def tokens(s):
        s = unicodedata.normalize("NFKC", s).casefold()
        return [
            dict(ny="city", nyc="city", zz="bb").get(w, w)
            for w in "".join(c if c.isalnum() else " " for c in s).split()
        ]

    d = {k: tokens(s) for k, s in docs}
    out = []
    for s, limit in q:
        t = tokens(s)
        freq = {
            k: sum(v[i : i + len(t)] == t for i in range(len(v))) if t else 0
            for k, v in d.items()
        }
        out.append(
            [
                [k, freq[k]]
                for k in sorted(freq, key=lambda k: (-freq[k], k))
                if freq[k]
            ][:limit]
        )
    return dict(documents=docs, aliases=alias, queries=q), d, out


@case(
    "extension",
    "分级计费与折扣分摊",
    "meter pricing",
    """
Add tiered pricing to flat accounts. readings [account,seq,cumulative] may
arrive out of order. Deduplicate by account and seq (last wins), then order.
prepare returns {account:units} including all plan accounts. First reading
is baseline. On meter reset (decrease), count new value instead of difference.
plans map account to integer cents per unit or [[upperExclusive,rate],...],
ending [null,rate]. Charge zero-based units progressively. Apply a single
global discount of min(coupon,total) cents proportional to gross amounts:
floor each share then distribute remaining cents by descending fractional
remainder then ascending account. resolve returns sorted [account,gross,net]
rows, including zeros. No floating point rounding.""",
    "return {k:max([v for a,_,v in data['readings'] if a==k] or [0]) for k in data['plans']}",
    "return [[k,u*data['plans'][k],u*data['plans'][k]] for k,u in prepared.items()]",
)
def pricing(r, n):
    plans = {"a": 3, "b": [[5, 4], [12, 3], [None, 1]], "c": 2, "d": 1}
    reads = [[k, i, r.randint(1, 25)] for k in "abc" for i in range(n + 2)]
    reads += reads[:3] + [["b", 2, 0]]
    r.shuffle(reads)
    d = {}
    gross = {}
    for k in plans:
        vs = dict((i, v) for a, i, v in reads if k == a)
        nums = [vs[i] for i in sorted(vs)]
        u = d[k] = sum(b - a if b >= a else b for a, b in zip(nums, nums[1:]))
        gross[k] = (
            4 * min(5, u) + 3 * max(0, min(12, u) - 5) + max(0, u - 12)
            if k == "b"
            else plans[k] * u
        )
    total = sum(gross.values())
    coupon = 500 if n == 1 else 17
    amount = min(total, coupon)
    shares = {k: amount * v // max(1, total) for k, v in gross.items()}
    for k in sorted(gross, key=lambda k: (-(amount * gross[k] % max(1, total)), k))[
        : amount - sum(shares.values())
    ]:
        shares[k] += 1
    return (
        dict(plans=plans, readings=reads, coupon=coupon),
        d,
        [[k, v, v - shares[k]] for k, v in gross.items()],
    )


@case(
    "extension",
    "组合清单展开与批量领料",
    "recipes picking",
    """
Support nested kits in addition to plain items. kits maps sku to a list of
[component,quantity] (add repeated components). All leaves are raw materials.
prepare returns {kit: {raw: unitsPerKit}} expanding transitively, or null for
a kit with any cyclic dependency. resolve processes orders [id,sku,count] in
input order, fully allocating each order or leaving stock untouched. Missing raw
stock means zero available. Return {"stock": remaining original keys only,
"status": [[id,"cycle"|"short"|"ok"], ...]}. All quantities are positive.""",
    "return {k:dict(v) for k,v in data['kits'].items()}",
    "return dict(stock=data['stock'],status=[[i,'ok'] for i,_,_ in data['orders']])",
)
def kits(r, n):
    parts = {
        "p": [["x", 2], ["x", 1]],
        "q": [["y", 2], ["p", 1]],
        "a": [["b", 2]],
        "b": [["a", 1]],
        "c": [["b", 1]],
    }
    d = {"p": {"x": 3}, "q": {"x": 3, "y": 2}, "a": None, "b": None, "c": None}
    for i in range(n):
        k = f"T{i}"
        prev = f"T{i - 1}" if i else "q"
        m = r.randint(1, 3)
        parts[k] = [[prev, 1], ["x", m]]
        d[k] = {"x": d[prev]["x"] + m, "y": 2}
    stock = {"x": n * 3 + 15, "y": 8}
    orders = [
        [i, k, r.randint(1, 3)]
        for i, k in enumerate(["c", "q", "z", "x", k] + r.choices(list(parts), k=n))
    ]
    left = stock.copy()
    status = []
    for i, k, c in orders:
        need = d.get(k, {k: 1})
        if need is None:
            label = "cycle"
        elif any(left.get(a, 0) < v * c for a, v in need.items()):
            label = "short"
        else:
            label = "ok"
            for a, v in need.items():
                left[a] -= v * c
        status.append([i, label])
    return (
        dict(stock=stock, kits=parts, orders=orders),
        d,
        dict(stock=left, status=status),
    )


@case(
    "extension",
    "时区日历与工作时限",
    "calendar_rules deadlines",
    """
Extend legacy working days. week maps ISO weekday strings (1=Mon) to lists
of [start,end] half-open LOCAL minute spans. overrides by ISO date replace
the whole day (including closure). prepare returns {date: merged sorted spans}
for every date listed in dates, coalescing touching or overlapping spans.
resolve queries [UTC ISO timestamp ending Z,positive service minutes] starting
at that instant. Only listed local working minutes count. Local offset from
UTC is fixed offset minutes. Return array of UTC ISO minute strings
YYYY-MM-DDTHH:MMZ when service finishes (end boundary allowed), null outside
calendar capacity. Work may span gaps and dates.""",
    """import datetime
return {day:data['week'].get(str(datetime.date.fromisoformat(day).isoweekday()),[])
        for day in data['dates']}""",
    "return [None]*len(data['queries'])",
)
def calendar(r, n):
    from datetime import datetime, timedelta

    start = datetime(2025, 1, 29)
    ds = [(start + timedelta(days=i)).date().isoformat() for i in range(7 + n)]
    week = {str(i): [[780, 1000], [500, 600], [580, 720]] for i in range(1, 6)}
    special = {ds[1]: [], ds[3]: [[15, 45], [45, 60]]}
    off = r.choice([330, -240, 90])
    d = {}
    slots = []
    for i, k in enumerate(ds):
        spans = (
            []
            if (start + timedelta(days=i)).isoweekday() > 5
            else [[500, 720], [780, 1000]]
        )
        if k in special:
            spans = [[15, 60]] if special[k] else []
        d[k] = spans
        for a, b in spans:
            slots.extend(range(i * 1440 + a - off, i * 1440 + b - off))

    def fmt(m):
        return (start + timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%MZ")

    q = [(500 - off, 220), (700 - off, 300), (0, 100000), (4320 - off, 45)] + [
        (r.randrange(len(ds) * 1440), r.randint(1, 700)) for _ in range(n)
    ]
    answer = []
    for t, c in q:
        left = [m for m in slots if m >= t]
        answer.append(fmt(left[c - 1] + 1) if len(left) >= c else None)
    return (
        dict(
            week=week,
            overrides=special,
            dates=ds,
            offset=off,
            queries=[[fmt(t), c] for t, c in q],
        ),
        d,
        answer,
    )


@case(
    "analysis",
    "多币种订单净收入与汇率回填",
    "fx ledger",
    """
orders [id,region,day,currency,cents] are unique. refunds [event,id,day,cents]
may repeat; keep first per event, ignore unknown orders or refund day before
sale or after cutoff. For sales through cutoff subtract refunds (floor at zero).
Convert net using latest rate on or before SALE day from rates [currency,day,
basisPoints]. Round once per order half up to cents. prepare returns sorted
[id,region,convertedCentsOrNull] (null if no rate). resolve returns sorted
[region,knownOrders,missingRate,knownTotal] including all listed regions.""",
)
def revenue(r, n):
    orders = [
        [i, r.choice("ABC"), r.randint(1, 14), r.choice("xyz"), r.randint(1, 250)]
        for i in range(3 * n + 4)
    ]
    rates = [["x", 0, 10000], ["y", 3, 12500], ["y", 8, 8150], ["z", 11, 9000]]
    r.shuffle(rates)
    refs = [
        [i, r.randrange(len(orders) + 1), r.randint(2, 15), r.randint(1, 160)]
        for i in range(2 * n + 5)
    ]
    refs += refs[:4]
    detail = []
    out = []
    for i, k, t, c, a in orders:
        if t > 12:
            continue
        u = max(
            a
            - sum(
                x
                for _, j, w, x in {row[0]: row for row in refs}.values()
                if j == i and t <= w <= 12
            ),
            0,
        )
        rate = max(
            ((d, b) for f, d, b in rates if f == c and d <= t), default=(0, None)
        )[1]
        detail.append([i, k, (u * rate + 5000) // 10000 if rate else None])
    for k in "ABCD":
        vals = [v for _, a, v in detail if a == k]
        out.append(
            [
                k,
                len(vals) - vals.count(None),
                vals.count(None),
                sum(x or 0 for x in vals),
            ]
        )
    return (
        dict(orders=orders, refunds=refs, rates=rates, regions=list("ABCD"), cutoff=12),
        detail,
        out,
    )


@case(
    "analysis",
    "设备读数校准与加权覆盖",
    "calibrate coverage",
    """
samples [device,minute,seq,value] may have conflicts. Highest seq wins for
(device,minute) including null (invalid). For each device listed in sites
[device,site], each minute [0,60), carry last reading at most 5 minutes
(age 0..4), unless superseded or inside outage [device,from,to) in outages.
Exclude nulls. Apply latest applicable gain [device,startMinute,multiplier]
from gains at each covered minute (default 1). prepare returns sorted
[device,coveredMinutes,sumCalibrated]. resolve pools per site, returning sorted
[site,coveredMinutes,meanRoundedDownOrNull,uncoveredDeviceMinutes].""",
)
def sensors(r, n):
    sites = [[i, r.choice("ABC")] for i in range(n + 3)]
    samples = [
        [i, r.randrange(-2, 60), j, r.choice([None, 0, 5, 12, 27])]
        for i, k in sites
        for j in range(9)
    ]
    samples.extend([[0, 20, 15, 8], [0, 20, 16, None]])
    r.shuffle(samples)
    gains = [[i, r.randrange(40), r.randint(2, 4)] for i, k in sites] + [[0, 46, 7]]
    outages = [[i, 12, 28] for i, k in sites if i % 2]
    detail = []
    for i, k in sites:
        vals = []
        for t in range(60):
            if any(a <= t < b for j, a, b in outages if i == j):
                continue
            prev = max(
                ((w, s, v) for j, w, s, v in samples if i == j and 0 <= t - w < 5),
                default=(0, 0, None),
            )
            factor = max(
                ((w, v) for j, w, v in gains if i == j and w <= t), default=(0, 1)
            )[1]
            if prev[2] is not None:
                vals.append(prev[2] * factor)
        detail.append([i, len(vals), sum(vals)])
    out = []
    for k in sorted(set(dict(sites).values())):
        rows = [detail[i] for i, g in sites if g == k]
        count = sum(x[1] for x in rows)
        out.append(
            [
                k,
                count,
                sum(x[2] for x in rows) // count if count else None,
                60 * len(rows) - count,
            ]
        )
    return dict(samples=samples, gains=gains, sites=sites, outages=outages), detail, out


@case(
    "analysis",
    "多触点归因与渠道分成",
    "touches attribution",
    """
orders [order,user,minute,cents]. visits [event,user,minute,channel] dedupe by
event. Merge aliases [channel,canonical] one hop. For each order, use visits in
[minute-60,minute), discard direct if any other channel is present, and keep
only the latest touch per canonical channel. If none use organic. Divide cents
equally among retained channels, assigning leftover cents one each to most
recent touches first, ties by ascending channel. prepare returns sorted
[order,channel,share] including zero shares. resolve returns sorted
[channel,distinctOrders,distinctUsers,total] for channels receiving any row.""",
)
def attribution(r, n):
    aliases = [["ads", "paid"], ["ref", "partner"]]
    orders = [[i, i % 4, r.randrange(10, 200), r.randint(1, 250)] for i in range(n + 6)]
    visits = [
        [
            i,
            i % 3,
            r.randrange(180),
            r.choice(["ads", "paid", "ref", "direct", "search"]),
        ]
        for i in range(n * 4 + 10)
    ]
    visits += visits[::3]
    r.shuffle(visits)
    detail = []
    for i, u, t, c in orders:
        last = {}
        for _, w, d, k in sorted(visits, key=lambda v: v[2]):
            if u == w and t - 60 <= d < t:
                last[dict(aliases).get(k, k)] = d
        if len(last) > 1:
            last.pop("direct", None)
        last = last or {"organic": 0}
        for j, k in enumerate(sorted(last, key=lambda k: (-last[k], k))):
            detail.append([i, k, c // len(last) + int(j < c % len(last))])
    out = []
    for k in sorted({x[1] for x in detail}):
        amounts = {i: x for i, a, x in detail if a == k}
        out.append(
            [
                k,
                len(amounts),
                len({orders[i][1] for i in amounts}),
                sum(amounts.values()),
            ]
        )
    return dict(orders=orders, visits=visits, aliases=aliases), sorted(detail), out


@case(
    "analysis",
    "分层实验与成熟样本估计",
    "exposure uplift",
    """
assignments [user,time,arm] with arm 0 or 1. Keep earliest by time (first row
wins ties); exclude crossovers at or before cutoff and users in exclusions.
Require full observation window [time,time+7) by cutoff. Count distinct
converted users with a purchase [user,time] in purchases in that window.
Join profiles [user,stratum] ignoring absent users. prepare returns sorted
[stratum,n0,buyers0,n1,buyers1] including every profile stratum. resolve
returns {"included":[sorted strata having both arms],"users":number in
included strata,"liftBP": integer basis points}. Weight each included stratum's
(rate1-rate0) by its included user count, normalize by total included users,
multiply by 10000 and truncate toward zero once (exact arithmetic). Null lift if no users.""",
)
def uplift(r, n):
    from fractions import Fraction

    profiles = [[i, i % 4] for i in range(4 * n + 12)]
    a = [[i, r.randint(0, 16), i // 4 % 2] for i, k in profiles]
    a += [[i, 6, 0] for i in range(1, len(profiles), 7)]
    a += [[0, 22, 1], [0, 1, 0], [4, 0, 1], [1011, 1, 0]]
    exc = [3, 8, 13]
    p = [[r.randrange(len(profiles)), r.randint(0, 20)] for _ in range(n * 6 + 15)] + [
        [4, 1],
        [4, 1],
    ]
    d = [[k, 0, 0, 0, 0] for k in range(4)]
    for i, k in profiles:
        rows = [(t, g) for j, t, g in a if j == i and t <= 20]
        t, g = min(rows)
        if i in exc or t > 13 or len({y for x, y in rows}) != 1:
            continue
        d[k][1 + 2 * g] += 1
        d[k][2 + 2 * g] += int(any(j == i and t <= w < t + 7 for j, w in p))
    users = 0
    lift = Fraction()
    inc = []
    for k, x, y, z, w in d:
        if x * z:
            inc.append(k)
            users += x + z
            lift += (Fraction(w, z) - Fraction(y, x)) * (x + z)
    return (
        dict(profiles=profiles, assignments=a, purchases=p, exclusions=exc, cutoff=20),
        d,
        dict(
            included=inc,
            users=users,
            liftBP=int(10000 * lift / users) if users else None,
        ),
    )


@case(
    "analysis",
    "仓储先进先出与批次过期",
    "lots fulfillment",
    """
Process demands [id,sku,day,qty] by day then id. receipts [lot,sku,arrival,
expiry,units] available on arrival <= day < expiry. Holds [lot,start,end]
suspend use in [start,end). Allocate as much as possible by earliest expiry,
then arrival then lot id. No backorders. prepare lists [id,[[lot,units],...],
unfilled] in processing order with positive allocations only. resolve returns
sorted [sku,demanded,shipped,expiredUnused,usableOrHeld] for all products
in catalog at cutoff after all demands. All arrivals and demands <= cutoff.
Stock expires on the expiry day.""",
)
def stock(r, n):
    lots = [
        [i, r.choice("ABC"), i % 6, i % 6 + r.randint(1, 12), r.randint(1, 15)]
        for i in range(n + 6)
    ]
    holds = [[i, 2, 6] for i in range(0, len(lots), 3)]
    q = [
        [i, r.choice("ABC"), r.randint(1, 12), r.randint(1, 9)]
        for i in range(n * 2 + 6)
    ]
    left = {i: c for i, k, t, x, c in lots}
    detail = []
    for i, k, t, c in sorted(q, key=lambda x: (x[2], x[0])):
        alloc = []
        for j, a, u, v, _ in sorted(lots, key=lambda x: (x[3], x[2], x[0])):
            if (
                a != k
                or not u <= t < v
                or any(s <= t < e for w, s, e in holds if w == j)
            ):
                continue
            size = min(c, left[j])
            if size:
                alloc.append([j, size])
                left[j] -= size
                c -= size
        detail.append([i, alloc, c])
    out = []
    for k in "ABCD":
        supply = [x for x in lots if x[1] == k]
        out.append(
            [
                k,
                sum(c for i, s, t, c in q if s == k),
                sum(c - left[i] for i, s, a, b, c in supply),
                sum(left[i] for i, s, a, b, c in supply if b <= 12),
                sum(left[i] for i, s, a, b, c in supply if b > 12),
            ]
        )
    return (
        dict(receipts=lots, holds=holds, demands=q, catalog=list("ABCD"), cutoff=12),
        detail,
        out,
    )


@case(
    "analysis",
    "跨团队工单时长与服务分位数",
    "intervals service",
    """
tickets [id,team,start,endOrNull], pauses [ticket,start,end], shifts
[team,start,end], all integer minutes and half-open. Cap tickets at asOf,
using it for open ends. Count each ticket's active minutes within the UNION
of its team's shifts excluding the UNION of its own pauses. prepare returns
sorted [id,minutes,isClosed] (true if end non-null and <=asOf). resolve returns
sorted [team,closed,open,p90,late] for every [team,target] in targets. p90
nearest rank among CLOSED only, null when empty. late counts ALL tickets
strictly over target, including open.""",
)
def service(r, n):
    tickets = [
        [i, r.choice("ABC"), r.randrange(30), r.choice([None, r.randint(32, 80)])]
        for i in range(n * 2 + 3)
    ]
    pauses = [[i, 15, 30] for i, _, _, _ in tickets] + [
        [i, 25, 42] for i, _, _, _ in tickets if i % 2
    ]
    shifts = [["A", 10, 30], ["A", 25, 50], ["B", 0, 60], ["C", 0, 12], ["C", 36, 55]]
    tt = [["A", 20], ["B", 15], ["C", 10], ["D", 5]]
    d = []
    for i, k, a, b in tickets:
        active = set(range(a, min(60, b or 60)))
        active &= {x for z, t, w in shifts if z == k for x in range(t, w)}
        active -= {x for j, t, w in pauses if j == i for x in range(t, w)}
        d.append([i, len(active), b is not None and b <= 60])
    out = []
    for k, limit in tt:
        rows = [(v, ok) for i, v, ok in d if tickets[i][1] == k]
        closed = sorted(v for v, b in rows if b)
        out.append(
            [
                k,
                len(closed),
                len(rows) - len(closed),
                closed[(9 * len(closed) - 1) // 10] if closed else None,
                sum(v > limit for v, _ in rows),
            ]
        )
    return (
        dict(tickets=tickets, pauses=pauses, shifts=shifts, targets=tt, asOf=60),
        d,
        out,
    )


@case(
    "audit",
    "零售收付核销与异常归因",
    "payments exceptions",
    """
invoices [id,client,cents]. payments [transaction,id,cents] use first per
transaction even on conflict. Ignore voided transaction ids in voids.
credits [id,cents] reduce invoice total without flooring. prepare lists
[id,due,paid] for UNION of all invoice, nonvoid payment and credit ids,
sorted by id. resolve returns sorted exception rows [id,code,paidMinusDue].
Use ORPHAN for missing invoice including zero discrepancy, otherwise OVER or
UNDER by sign; omit matched invoices.""",
)
def invoices(r, n):
    inv = [[i, i % 3, r.randint(10, 50)] for i in range(n + 4)]
    p = [[i, r.randrange(n + 7), r.randint(5, 50)] for i in range(n * 2 + 3)]
    p += [[1, 0, 111], [n * 3 + 9, n + 8, 40]]
    void = [2, 4, 8]
    credits = [[i, i % 7] for i in range(0, n + 7, 3)]
    paid = {}
    for t, i, x in reversed(p):
        if t not in void:
            paid[t] = (i, x)
    due = {i: c for i, k, c in inv}
    detail = []
    out = []
    for k in sorted(set(due) | {i for i, c in paid.values()} | set(dict(credits))):
        d = due.get(k, 0) - dict(credits).get(k, 0)
        x = sum(c for i, c in paid.values() if i == k)
        detail.append([k, d, x])
        if k not in due or x != d:
            out.append(
                [k, "ORPHAN" if k not in due else "OVER" if x > d else "UNDER", x - d]
            )
    return dict(invoices=inv, payments=p, voids=void, credits=credits), detail, out


@case(
    "audit",
    "观测站采样缺口与连续异常",
    "schedules outages",
    """
For stations [id,period] expect ticks 0,period,... strictly below horizon,
excluding scheduled ticks in maintenance [id,from,to) ranges. Match readings
[id,time,quality] only when quality is OK and within one minute inclusive;
period >= 3 ensures no ambiguity. prepare returns sorted [id,[missing ticks
ascending]] including stations with none. resolve groups missing ticks at exact
period spacing (maintenance breaks a run). Return sorted [id,first,last,count]
for runs of at least two misses. Duplicates have no effect.""",
)
def gaps(r, n):
    st = [[i, r.choice([3, 4, 5])] for i in range(n + 2)]
    records = [
        [i, r.randrange(31), r.choice(["OK", "OK", "BAD"])]
        for i, _ in st
        for _ in range(8)
    ]
    records += records[::6]
    bans = [[i, 8, 15] for i, k in st if i % 2]
    detail = []
    out = []
    for i, k in st:
        missing = [
            x
            for x in range(0, 30, k)
            if not any(j == i and a <= x < b for j, a, b in bans)
            and not any(j == i and v == "OK" and abs(t - x) <= 1 for j, t, v in records)
        ]
        detail.append([i, missing])
        for x in missing:
            if x - k in missing:
                continue
            y = x
            while y + k in missing:
                y += k
            if x < y:
                out.append([i, x, y, (y - x) // k + 1])
    return (
        dict(stations=st, readings=records, maintenance=bans, horizon=30),
        detail,
        out,
    )


@case(
    "audit",
    "书目合并与冲突追溯",
    "components conflicts",
    """
records [id,doi,title,year,source]. Build connected components transitively.
Join on nonempty DOI (strip whitespace and lowercase), or equal normalized
nonempty title (lowercase and collapse whitespace) AND equal year, or on
explicit links [id,id] with both endpoints known. prepare returns sorted
[smallestId,[sorted member ids],representativeId] per component. Pick
representative with best priority (sources in preference order), ties by
smallest id. resolve returns sorted [smallestId,numberDistinctNonemptyDOI,
yearSpan] for components having >1 such DOI OR max year minus min year >1.""",
)
def bibliography(r, n):
    rows = [
        [
            i,
            f" X{i // 3} " if i % 4 else "",
            f" Book  {(i + 1) // 2}",
            2020 + r.randrange(4),
            r.choice("abc"),
        ]
        for i in range(n * 2 + 7)
    ]
    rows[0][2] = "book 1"
    rows[0][3] = rows[1][3]
    links = [[0, 3], [2, 900], [1, 5]] + [
        [i, i + 3] for i in range(6, len(rows) - 3, 7)
    ]
    priority = ["b", "a", "c"]
    groups = [{i} for i, *_ in rows]
    for i, a, b, t, _ in rows:
        for j, x, y, u, _ in rows[:i]:
            if (a and a.strip().lower() == x.strip().lower()) or (
                t == u and b.lower().split() == y.lower().split()
            ):
                links0 = True
            else:
                links0 = [j, i] in links
            if links0:
                gi = next(g for g in groups if i in g)
                gj = next(g for g in groups if j in g)
                if gi != gj:
                    gi.update(gj)
                    groups.remove(gj)
    d = []
    out = []
    for g in groups:
        i = min(g)
        d.append([i, sorted(g), min(g, key=lambda j: (priority.index(rows[j][4]), j))])
        num = len({rows[j][1].strip().lower() for j in g if rows[j][1]})
        years = [rows[j][3] for j in g]
        span = max(years) - min(years)
        if num > 1 or span > 1:
            out.append([i, num, span])
    r.shuffle(rows)
    return dict(records=rows, links=links, priority=priority), sorted(d), sorted(out)


@case(
    "audit",
    "投票记录、代理委托与法定人数",
    "delegates quorum",
    """
members [id,weight] may delegate via proxies [from,to] (last per from wins).
ballots [motion,member,revision,vote] keep highest revision per member/motion.
For each motion and member follow proxies until someone has a ballot, which
overrides delegation, even if abstain. Cycles, unknown members and dead ends
without a ballot are absent. Credit the originating member's weight once.
prepare returns sorted [motion,yesWeight,noWeight,abstainWeight,absentWeight]
for each [motion,requiredWeight] in motions. resolve reports only failed
motions as sorted [motion,reason,margin] rows. If present (including abstainers)
below required use QUORUM with margin present-required; else yes must strictly
exceed no or use VOTE with margin yes-no.""",
)
def votes(r, n):
    m = [[i, r.randint(1, 6)] for i in range(n + 6)]
    p = [[i, i + 1] for i, _ in m] + [[0, 2], [2, 0], [4, 999]]
    b = [
        [k, i, j, r.choice(["yes", "no", "abstain"])]
        for i, _ in m
        if i % 3 == 1
        for k in range(4)
        for j in [0, 1]
    ]
    r.shuffle(b)
    mt = [[k, k * sum(dict(m).values()) // 4] for k in range(5)]
    d = []
    out = []
    for k, target in mt:
        win = {i: v for a, i, j, v in sorted(b, key=lambda x: x[2]) if a == k}
        counts = dict(yes=0, no=0, abstain=0, absent=0)
        for a, w in m:
            t = a
            for _ in m:
                if t in win:
                    break
                t = dict(p).get(t)
            counts[win.get(t, "absent")] += w
        y, no, ab, miss = counts.values()
        d.append([k, y, no, ab, miss])
        if y + no + ab < target:
            out.append([k, "QUORUM", y + no + ab - target])
        elif y <= no:
            out.append([k, "VOTE", y - no])
    return dict(members=m, proxies=p, ballots=b, motions=mt), d, out


@case(
    "audit",
    "物流托运与一对一凭证匹配",
    "reconcile evidence",
    """
loads [id,site,time,weight] and slips [id,site,time,weight]. Ignore canceled
slip ids in voids. Process loads in ascending time then id. Choose an unused
same-site slip with time within +/-3 and weight within +/-2. Minimize absolute
time difference then absolute weight difference then slip id. prepare returns
[loadId,slipIdOrNull] in processing order. resolve reports sorted
[kind,id,weight] rows for all unpaired loads ("LOAD") and all unused nonvoid
slips ("SLIP"). A slip cannot be reused.""",
)
def shipping(r, n):
    loads = [
        [i, r.choice("AB"), r.randrange(20), r.randint(5, 15)] for i in range(n + 6)
    ]
    slips = [
        [100 + i, k, t + r.randint(-3, 3), w + r.randint(-2, 2)] for i, k, t, w in loads
    ]
    slips += [[500, "B", 55, 10], [501, "A", 4, 11]]
    r.shuffle(slips)
    voids = [101, 104, 105]
    unused = {i: (k, t, w) for i, k, t, w in slips if i not in voids}
    detail = []
    out = []
    for i, k, t, w in sorted(loads, key=lambda v: (v[2], v[0])):
        choices = [
            (abs(a - t), abs(b - w), j)
            for j, (s, a, b) in unused.items()
            if k == s and abs(a - t) <= 3 and abs(b - w) <= 2
        ]
        winner = min(choices)[2] if choices else None
        if winner:
            del unused[winner]
        else:
            out.append(["LOAD", i, w])
        detail.append([i, winner])
    out.extend(["SLIP", j, w] for j, (_, _, w) in unused.items())
    return dict(loads=loads, slips=slips, voids=voids), detail, sorted(out)


@case(
    "audit",
    "实验指标分母与分组复核",
    "pairing deviations",
    """
registry [task,domain] defines eligible tasks. logs [task,executor,arm,seq,
verdict] keep latest seq per combination; null means unknown. Exclude a task
unless both arms A,B observed for EVERY executor in executors. prepare returns
sorted [domain,included,excluded,wins,losses] for registry domains. Each task
counts once: sum B minus A over executors; positive is win, negative loss,
ties neither. resolve compares claims [domain,included,wins,losses] against
recomputed counts. Return sorted [domain,field,claimed,actual] for every
mismatch using field names included/wins/losses. Claims cover all domains.""",
)
def paired(r, n):
    reg = [[i, "xyz"[i % 3]] for i in range(n + 8)]
    logs = [[i, e, a, 0, r.randrange(2)] for i, k in reg for e in "pq" for a in "AB"]
    logs += [
        [i, "q", "B", 1, None if i % 4 == 0 else r.randrange(2)]
        for i, _ in reg
        if i % 2 == 0
    ]
    logs += [[1000, "q", "B", 0, 1]]
    r.shuffle(logs)
    last = {(i, e, a): v for i, e, a, s, v in sorted(logs, key=lambda x: x[3])}
    d = []
    claims = []
    out = []
    for g in "xyz":
        vals = []
        skip = 0
        for i, k in reg:
            if k != g:
                continue
            v = [last[i, e, a] for e in "pq" for a in "AB"]
            if None in v:
                skip += 1
            else:
                vals.append(v[1] + v[3] - v[0] - v[2])
        totals = [len(vals), sum(x > 0 for x in vals), sum(x < 0 for x in vals)]
        d.append([g, totals[0], skip, *totals[1:]])
        claim = [len(vals) + skip, totals[1] + int(g == "x"), max(0, totals[2] - 1)]
        claims.append([g, *claim])
        for k, v, w in zip(["included", "wins", "losses"], claim, totals):
            if v != w:
                out.append([g, k, v, w])
    return (
        dict(registry=reg, logs=logs, executors=["p", "q"], claims=claims),
        d,
        sorted(out),
    )
