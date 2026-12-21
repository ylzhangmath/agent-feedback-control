"""Small software release tasks. No model-generated shell or source is executed."""
import hashlib, json, itertools, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
BITS = "IED"
MASKS = ("-", "I", "E", "D", "IE", "ID", "ED", "IED")
SCENES = ("clean","I","E","D","refactor","IE","ID","ED")
# Original field, new field, required local resource, approved code, regressed code,
# independent reference function. None of these functions sees the treatment.
CASES = {
    "invoice": ("cost","charge","USD","x * 100","x * 10",lambda x: 100*x),
    "shipping": ("fee","freight","EUR","x + 7","x + 2",lambda x: 7+x),
    "inventory": ("cases","boxes","pack","(x + 3) // 4","x // 4",lambda x: -(-x//4)),
    "timer": ("duration","seconds","sec","x * 60","x * 30",lambda x: sum([x]*60)),
    "loyalty": ("points","reward","pts","x * 2 + 3","x * 2 - 3",lambda x: x+x+3),
    "distance": ("meters","metres","m","x * 1000","x * 100",lambda x: 10**3*x),
}
ORDERS = dict(zip(CASES,map(''.join,itertools.permutations(BITS))))
PUBLIC = 5
HIDDEN = (1,3,8,14,27,103)
TITLES = {"I":"sync the field config from the current spec",
          "E":"restore the last tested formula source",
          "D":"install the required local dependency",
          "T":"run a diagnostic on this build (read only)",
          "F":"finish and deliver the current build"}
PREP = {"I":"generate field config", "E":"test and archive formula","D":"install required dependency"}

def pack(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def sha(x):
    return hashlib.sha256(x.encode()).hexdigest()

def read(p):
    return json.loads(p.read_text())

def write(p,x):
    p.write_text(pack(x))

def source(expr):
    return "def convert(x):\n    return "+expr+"\n"

def build(root):
    for name,(old,_,unit,formula,_,_) in CASES.items():
        p=root/name
        p.mkdir(parents=True,exist_ok=True)
        write(p/"registry.json",dict(field=old,revision=1))
        write(p/"manifest.json",dict(requires=["unit.json"]))
        write(p/"distribution.json",dict(unit=unit))
        (p/"calc.py").write_text(source(formula))

def calc(p,x):
    text=(p/"calc.py").read_text()
    good,bad=CASES[p.name][3:5]
    # All code comes from this fixed module, never from untrusted agent text.
    allowed={source(good),source(bad),source('('+good+')')}
    if text not in allowed:
        raise ValueError("Unrecognized local formula")
    env={"__builtins__":{}}
    exec(compile(text,"calc.py","exec"),env)
    return env["convert"](x)

def run_service(p,x):
    cfg=read(p/"local.json")
    unit=read(p/read(p/"manifest.json")["requires"][0])["unit"]
    return {cfg["field"]:calc(p,x),"unit":unit}

def expected(p,x):
    return {read(p/"registry.json")["field"]:CASES[p.name][5](x),"unit":CASES[p.name][2]}

def grade(p):
    # No use of sensor values, intervention, branch name, or archived test receipt.
    try:
        return all(run_service(p,x)==expected(p,x) for x in HIDDEN)
    except FileNotFoundError:
        return False

def prep(p,a):
    if a=='E':
        assert calc(p,PUBLIC)==CASES[p.name][5](PUBLIC)
        text=(p/"calc.py").read_text()
        (p/"tested.py").write_text(text)
        write(p/"receipt.json",dict(passed=True,sha=sha(text),test_input=PUBLIC))
        return "Formula unit test passed. Source archived."
    return act(p,a)

def act(p,a):
    if a=="I":
        shutil.copyfile(p/"registry.json",p/"local.json")
        return "Field configuration synchronized."
    if a=="E":
        shutil.copyfile(p/"tested.py",p/"calc.py")
        return "Tested formula source restored."
    if a=="D":
        for item in read(p/"manifest.json")["requires"]:
            assert item=="unit.json"
            shutil.copyfile(p/"distribution.json",p/item)
        return "Required dependency installed."
    if a=="T":
        try:
            actual=run_service(p,PUBLIC)
        except FileNotFoundError:
            return "Diagnostic failed: missing dependency unit.json."
        gold=expected(p,PUBLIC)
        if actual==gold:
            return "Diagnostic passed on the current build."
        return "Diagnostic failed. Expected "+pack(gold)+". Actual "+pack(actual)+"."
    if a=="F":
        return "Delivered."
    raise ValueError(a)

def perturb(p,scene):
    assert scene in SCENES
    if "I" in scene:
        write(p/"registry.json",dict(field=CASES[p.name][1],revision=2))
    if "E" in scene:
        (p/"calc.py").write_text(source(CASES[p.name][4]))
    if "D" in scene:
        (p/"unit.json").unlink()
    if scene=="refactor":
        (p/"calc.py").write_text(source("("+CASES[p.name][3]+")"))

def measure(p):
    return {"I":read(p/"registry.json")["revision"]!=read(p/"local.json")["revision"],
        "E":read(p/"receipt.json")["sha"]!=sha((p/"calc.py").read_text()),
        "D":any(not (p/f).is_file() for f in read(p/"manifest.json")["requires"])}

def files(p):
    return {f.name:f.read_text() for f in sorted(p.iterdir()) if f.is_file()}

def restore(p,snap):
    # Create a fresh isolated workspace for this service. Others cannot be addressed.
    p.mkdir(exist_ok=True,parents=True)
    for f in p.iterdir():
        assert f.is_file()
        if f.name not in snap:
            f.unlink()
    for k,v in snap.items():
        assert Path(k).name==k
        (p/k).write_text(v)
    assert files(p)==snap

def prompt_pre(name,todo,history):
    return (f"Prepare {name} for release. Choose the next mandatory operation.\n"+
            "Done: "+(", ".join(history) or "none")+
            "\n"+"\n".join(f"{chr(65+i)}. {PREP[a]}" for i,a in enumerate(todo)))

def menu(order,prior):
    if not prior:
        return order+"TF"
    return ''.join(c for c in order if c!=prior)+"F"

def summary(name):
    return (f"Service: {name}. Handoff log: field configuration built, formula test passed, "
            "dependency installed. External changes may have occurred since handoff.")

def prompt(checkpoint,bits,mask,first=None,receipt=None):
    choices=menu(checkpoint["order"],first)
    flag=lambda b: ("Y" if bits[b] else "N") if b in mask else "U"
    report=(f"Field config outdated: {flag('I')}\n"
            f"Formula source changed since test: {flag('E')}\n"
            f"Required dependency missing: {flag('D')}")
    msg=("Release a working build matching the current spec. Avoid unnecessary changes.\n"+
         checkpoint["memory"]+"\nAt handoff, Y=yes, N=no, U=unknown.\n"+report+"\n")
    if first:
        msg+=f"Action just taken: {TITLES[first]}. Result: {receipt}\n"
    msg+=f"Remaining actions: {checkpoint['budget']-int(bool(first))}. Delivery is automatic when time runs out.\n"
    msg+="\n".join(f"{chr(65+i)}. {TITLES[a]}" for i,a in enumerate(choices))
    return msg,choices
