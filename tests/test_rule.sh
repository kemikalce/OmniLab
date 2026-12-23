# Tests evaluate_rule.py on a temporary database. Run from ~/OmniLab.
T=$(mktemp -d); mkdir "$T/OmniLab"; cp -r ai "$T/OmniLab/"
export HOME="$T" PYTHONDONTWRITEBYTECODE=1
cd "$T/OmniLab/ai/agent/core" || exit 1
for f in "memory_engine.py init" "experiment_engine.py init" migrate_experiment_v02.py migrate_knowledge_v01.py; do python $f >/dev/null; done
echo 'import json; print(json.dumps({"a": 6, "b": 2}))' > demo.py
H=$(sha256sum demo.py | cut -d' ' -f1)
try() { # name, ratio needed, runs to make, expected verdict
  E=$(python experiment_engine.py create --name t --hypothesis h | awk '/Experiment ID/{print $NF}')
  python experiment_engine.py design --experiment $E --methodology m --variables '{}' --controls '{}' --parameters "{\"script\":\"demo.py\",\"source_sha256\":\"$H\",\"runs\":3,\"arguments\":[[],[],[]],\"checks\":[{\"value\":\"a\",\"divide_by\":\"b\",\"at_least\":$2,\"expect\":true}]}" >/dev/null
  for i in $(seq $3); do
    R=$(python experiment_engine.py start --experiment $E --seed $i | awk '/Run ID/{print $NF}')
    python controlled_executor.py execute --run $R --script "$PWD/demo.py" >/dev/null
  done
  got=$(python evaluate_rule.py $E | grep '"verdict"' | cut -d'"' -f4)
  if [ "$got" = "$4" ]; then echo "OK   $1"; else echo "FAIL $1: got $got"; fi
}
try "rule met gives PASS" 2 3 PASS
try "rule not met gives FAIL" 4 3 FAIL
try "missing run is INCONCLUSIVE" 2 2 INCONCLUSIVE
rm -rf "$T"
