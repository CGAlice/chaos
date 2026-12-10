"""OCR の番号は正しく枚数だけ欠けている場合: python3 counts.py ID "4 4 3 ..." [--note T]"""
import json, os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
q = {x["id"]: x for x in json.load(open(os.path.join(HERE, "queue_rest.json")))}
k, cs = sys.argv[1], sys.argv[2].split()
nums = [c["number"] for c in q[k]["ocr"]]
assert len(nums) == len(cs), (len(nums), len(cs))
cmd = [sys.executable, os.path.join(HERE, "add.py"), k, " ".join(f"{n}x{c}" for n, c in zip(nums, cs))] + sys.argv[3:]
sys.exit(subprocess.call(cmd))
