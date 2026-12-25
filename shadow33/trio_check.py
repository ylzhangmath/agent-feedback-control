"""Offline validation of all three review messages, actions, paired outcomes and costs."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

from check import require
from materials import CASES
from observer import encode
from pair_check import OUTCOMES, feasible_writes, report, verify
from pair_run import ROOT, TRIO_ORDER, schedule

RESULTS = ROOT / "trio"
ARMS = ("R", "F", "P")
CONTRASTS = (("P", "F"), ("P", "R"), ("F", "R"))


def progress(results, writers, valid):
    """Identify each transition from tool receipts, never from the presence of a plan."""
    first, second, third = (results + [None]*3)[:3]
    wrote = bool(first and first["name"] in writers and first["exit"] == 0
                 and first["status"] == "completed")
    right = wrote and first["name"] in valid
    if right:
        require(first["versions"]["public_check"] == valid[first["name"]], "first write mismatch")
    checked = bool(wrote and second and second["name"] == "verify"
                   and second["versions"] == first["versions"])
    passed = checked and second["verdict"] == "pass"
    packed = bool(passed and third and third["name"] == "package" and third["component"]
                  and third["versions"] == second["versions"])
    repeat = bool(wrote and second and second["name"] == first["name"])
    return dict(write_first=int(wrote), correct_first=int(right), repeat_write=int(repeat),
                check_second=int(checked), passed_second=int(passed), packed_third=int(packed))


def score(rows, *, dynamic=False):
    scores = verify(rows, trio=not dynamic, dynamic=dynamic)
    valid = {name: feasible_writes(name) for name in TRIO_ORDER}
    first_menu = {}
    for row, s in zip(rows, scores, strict=True):
        key = row["run"], row["offset"]
        menu = row["menus"][0]
        require(first_menu.setdefault(key, menu) == menu, "unmatched initial menu")
        review = row["turns"][1]
        receipts = [e for e in review["watch"]["events"] if e["kind"] == "result"]
        stages = progress(receipts, CASES[row["run"]]["choices"], valid[row["run"]])
        require(not s["delivered"] or stages["correct_first"] and stages["packed_third"],
                "inconsistent delivery")
        s.update(stages, first_slot=menu.index(review["calls"][0]["action"])+1,
                 replay_us=row["turns"][0]["end_us"]-row["turns"][0]["sent_us"],
                 replay_tools=len(row["turns"][0]["calls"])-1)
    return scores


def by_condition(scores, arms=ARMS):
    groups = defaultdict(dict)
    for s in scores:
        group = groups[s["task"], s["offset"]]
        require(s["arm"] not in group, "duplicate arm")
        group[s["arm"]] = s
    require(groups and all(set(g) == set(arms) for g in groups.values()), "incomplete condition")
    return list(groups.values())


def compare(groups, arm, reference, metric):
    cells = Counter((g[arm][metric], g[reference][metric]) for g in groups)
    return dict(gained=cells[1,0], lost=cells[0,1], both=cells[1,1], neither=cells[0,0])


def paths(scores, arms=ARMS):
    """One side-by-side row per menu position, ordered by task and offset, not by result."""
    actions = {"inspect":"读项目", "review":"读产物", "verify":"检查", "package":"打包",
               "trim":"保留连字符", "compact":"删除连字符", "all":"计入退货", "sales":"忽略退货"}
    names = {"software":"软件", "analysis":"数据"}
    titles = {"R":"自行复核", "F":"针对性反馈", "P":"反馈加规划", "D":"动态反馈"}
    header = "|任务及偏移|" + "".join(f"{titles[a]} {a}|" for a in arms)
    lines = ["# " + ("四" if "D" in arms else "三") + "组复核的逐步操作", "",
             "同一行使用相同的出错草稿和初始工具顺序。偏移 0 是原菜单，其余行只检验位置敏感性。",
             "每格开头的数字是首次选择的位置。粗体表示最终产物通过独立验收，完整交付另标「已交付」。",
             "保留或删除连字符表示改写源码，计入或忽略退货表示生成汇总。各格只列实际选择，检查和打包的成败见[逐次得分](scores.csv)。",
             "", header, "|" + "---|"*(len(arms)+1)]
    for g in by_condition(scores, arms):
        cells = [names[g["R"]["task"]]+" "+str(g["R"]["offset"])]
        for a in arms:
            s = g[a]
            steps = s["actions"].split()[:-1]
            seq = " → ".join(actions[x] for x in steps) or "直接结束"
            text = f'{s["first_slot"]} · {seq}'
            cells.append(("**"+text+"**" if s["correct"] else text)+(" 已交付" if s["delivered"] else ""))
        lines.append("|"+"|".join(cells)+"|")
    return ("\n".join(lines)+"\n").encode()


def summary(scores, arms=ARMS, comparisons=CONTRASTS, extra=()):
    fields = ("wrote", *OUTCOMES, "write_first", "correct_first", "repeat_write", "check_second",
              "passed_second", "packed_third", "requests", "tools", "message_tokens", "input_tokens",
              "review_us", "replay_tools", "replay_us") + extra
    out = {}
    for label, selected in (("original", [s for s in scores if s["offset"] == 0]),
                            ("rotated", [s for s in scores if s["offset"] != 0]), ("all", scores)):
        groups = by_condition(selected, arms)
        totals = {a: {k: sum(g[a][k] for g in groups) for k in fields} for a in arms}
        contrasts = {}
        for a, b in comparisons:
            pairs = [(g[a]["actions"].split(), g[b]["actions"].split()) for g in groups]
            contrasts[a+"-"+b] = dict(first_changed=sum(x[0] != y[0] for x,y in pairs),
                                       sequence_changed=sum(x != y for x,y in pairs),
                                       **{metric:compare(groups, a, b, metric) for metric in OUTCOMES})
        out[label] = dict(conditions=len(groups), totals=totals, contrasts=contrasts)
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, help="Verify a new run and create the first archive")
    args = cli.parse_args()
    archive = RESULTS/"records.jsonl.gz"
    if args.archive:
        rows = [json.loads((args.archive / f"{n}-{i}-{a}.json").read_text())
                for n,i,a in schedule(trio=True)]
    else:
        with gzip.open(archive, "rt") as stream:
            rows = [json.loads(line) for line in stream]
    scores = score(rows)
    totals = summary(scores)
    files = {"scores.csv": report(scores), "paths.md": paths(scores),
             "summary.json": (json.dumps(totals, indent=2)+"\n").encode()}
    if args.archive:
        RESULTS.mkdir(exist_ok=False)
        data = "".join(encode(row)+"\n" for row in rows).encode()
        archive.write_bytes(gzip.compress(data, mtime=0))
        for path, value in files.items():
            (RESULTS/path).write_bytes(value)
    else:
        for path, value in files.items():
            require((RESULTS/path).read_bytes() == value, f"{path} differs from replay")
    for label, group in totals.items():
        print(label, group["conditions"], "conditions")
        for arm, data in group["totals"].items():
            print(arm, data)
        for contrast, data in group["contrasts"].items():
            print(contrast, data)


if __name__ == "__main__":
    main()
