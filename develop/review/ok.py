"""queue_rest の OCR をそのまま採用して manual.json に保存する（目視で一致を確認済みのもの）。
python3 ok.py ID [PARTNERxN] [--note TEXT]"""
import json, os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
q = {x["id"]: x for x in json.load(open(os.path.join(HERE, "queue_rest.json")))}
args = sys.argv[1:]; note = None
if "--note" in args:
    i = args.index("--note"); note = args[i + 1]; del args[i:i + 2]
k = args[0]
cards = [f"{c['number']}x{c['count']}" for c in q[k]["ocr"]]
if len(args) > 1:
    cards = [args[1]] + cards
cmd = [sys.executable, os.path.join(HERE, "add.py"), k, " ".join(cards)]
if note: cmd += ["--note", note]
sys.exit(subprocess.call(cmd))
