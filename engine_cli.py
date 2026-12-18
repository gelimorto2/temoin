"""Remote engine entry point: python engine_cli.py <input> <output_base>  -> prints one JSON line."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blur
kind, out, th, n = blur.process(sys.argv[1], sys.argv[2])
print(json.dumps({"kind": kind, "n": n}))
