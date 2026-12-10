"""usage: python3 fixc.py ID "4 4 3 ..." "MI-=MJ-,IS-047=MJS-047" [--note T]
Keeps the OCR numbers in order, applies prefix/number substitutions, sets new counts, saves via add.py."""
import json, sys, subprocess
args = sys.argv[1:]
note = []
if "--note" in args:
    k = args.index("--note"); note = ["--note", args[k + 1]]; args = args[:k] + args[k + 2:]
i, cs = args[0], args[1].split()
rep = [r.split("=") for r in args[2].split(",")] if len(args) > 2 and args[2] else []
x = {e["id"]: e for e in json.load(open("queue_rest.json"))}[i]
nums = [o["number"] for o in x["ocr"]]
assert len(nums) == len(cs), (len(nums), len(cs))
out = []
for n, c in zip(nums, cs):
    for a, b in rep:
        if n.startswith(a): n = b + n[len(a):]
    out.append(f"{n}x{c}")
subprocess.run([sys.executable, "add.py", i, " ".join(out)] + note, check=True)
