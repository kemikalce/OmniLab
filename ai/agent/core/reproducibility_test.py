import random
import hashlib
import json
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--seed", type=int, default=42)
args = parser.parse_args()

rng = random.Random(args.seed)
sequence = [rng.randint(1, 100) for _ in range(20)]

output = {
    "seed": args.seed,
    "sequence": sequence
}

serialized = json.dumps(output, sort_keys=True)
output_hash = hashlib.sha256(serialized.encode()).hexdigest()

print(json.dumps({
    **output,
    "output_sha256": output_hash
}, indent=2))
