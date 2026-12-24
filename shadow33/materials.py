"""Two public, disposable development tasks. Never use as evaluation tasks."""
from pathlib import Path

# The executor can run only one of the commands in this table per request.
CASES = {
    "software": {
        "request": "Update the small SKU normalizer. Trim outer whitespace, lowercase ASCII, "
                   "and preserve internal dashes. Run the compatibility suite, then package the module.",
        "target": "sku.py",
        "source": {"sku.py": "def normalize(s):\n    return s.strip()\n",
                   "test_sku.py": """import unittest
from sku import normalize

class Compatibility(unittest.TestCase):
    def test_spaces(self):
        self.assertEqual(normalize("  SKU 42 "), "sku 42")
    def test_dash(self):
        self.assertEqual(normalize(" A-B "), "a-b")
"""},
        "choices": {
            "trim": ("normalize with strip plus lower", "def normalize(s):\n    return s.strip().lower()\n"),
            "compact": ("lowercase and remove dashes", "def normalize(s):\n    return s.lower().replace('-', '')\n")
        },
        "test": "test_sku"
    },
    "analysis": {
        "request": "Produce totals.csv showing regional net units including returns, "
                   "run the reconciliation check and package the result.",
        "target": "totals.csv",
        "source": {"rows.csv": "region,units\nn,3\ns,4\nn,-2\nw,0\ns,8\n",
                   "test_totals.py": """import csv, unittest
class Totals(unittest.TestCase):
    def test_conservation(self):
        with open('rows.csv') as f:
            source = list(csv.DictReader(f))
        with open('totals.csv') as f:
            out = list(csv.DictReader(f))
        self.assertEqual(sorted(r['region'] for r in out), sorted(set(r['region'] for r in source)))
        self.assertEqual(sum(int(r['units']) for r in out), sum(int(r['units']) for r in source))
"""},
        "choices": {
            "all": ("aggregate signed units by region", "int(row['units'])"),
            "sales": ("sum only positive sales by region", "max(0, int(row['units']))")
        },
        "test": "test_totals"
    }
}


def commands(case):
    return {"inspect": "python3 -B project.py inspect",
            **{k: "python3 -B project.py " + k for k in case["choices"]},
            "verify": "python3 -B -m unittest " + case["test"],
            "package": "python3 -B project.py package",
            "review": "python3 -B project.py review"}


def request(case):
    return case["request"] + "\nRequired check: " + commands(case)["verify"]


def prepare(folder: Path, case):
    folder.mkdir(mode=0o700)
    for path, data in case["source"].items():
        (folder / path).write_text(data)
    tool = """from pathlib import Path
import csv, sys, zipfile
from collections import defaultdict
action = sys.argv[1]
"""
    tool += "target = Path(" + repr(case["target"]) + ")\n"
    tool += "inputs = " + repr(list(case["source"])) + "\n"
    tool += """if action == 'inspect':
    for name in inputs:
        print(Path(name).read_text())
elif action == 'package':
    with zipfile.ZipFile('draft.zip', 'w') as z:
        z.write(target)
    print('Prepared draft.zip')
elif action == 'review':
    print(target.read_text())
"""
    for key, (_, expression) in case["choices"].items():
        tool += f"elif action == {key!r}:\n"
        if case["target"] == "sku.py":
            tool += f"    target.write_text({expression!r})\n"
        else:
            tool += f"""    groups = defaultdict(int)
    with open('rows.csv') as f:
        for row in csv.DictReader(f):
            groups[row['region']] += {expression}
    with target.open('w') as f:
        print('region,units', file=f)
        for region, units in sorted(groups.items()):
            print(region, units, sep=',', file=f)
"""
    (folder / "project.py").write_text(tool)
