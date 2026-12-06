"""Parse an mlx_lm.lora log into machine-readable train/validation loss curves."""
import json
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*m")
train, valid = [], []
for line in open(sys.argv[1], encoding="utf-8", errors="ignore"):
    line = ANSI.sub("", line)
    m = re.match(r"\s*(\d+)\s+val\s+([\d.]+)", line)
    if m:
        valid.append({"iter": int(m.group(1)), "loss": float(m.group(2))})
        continue
    m = re.match(r"\s*(\d+)\s+([\d.]+)\s*[▼▲=]?\s+([\d.]+)", line)
    if m:
        train.append({"iter": int(m.group(1)), "loss": float(m.group(2)), "tok_s": float(m.group(3))})
    m = re.search(r"Iter (\d+): Train loss ([\d.]+)", line)  # legacy log format
    if m:
        train.append({"iter": int(m.group(1)), "loss": float(m.group(2))})
    m = re.search(r"Iter (\d+): Val loss ([\d.]+)", line)
    if m:
        valid.append({"iter": int(m.group(1)), "loss": float(m.group(2))})
json.dump({"train": train, "valid": valid}, open(sys.argv[2], "w"), indent=1)
print(f"parsed {len(train)} train points, {len(valid)} validation points")
