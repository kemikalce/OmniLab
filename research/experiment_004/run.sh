# Experiment 004: run once. Usage: bash research/experiment_004/run.sh
cd ~/OmniLab || exit 1
C=ai/agent/core
NAME="Experiment 004 - Index 2x Threshold Confirmation"
if python -c "import sqlite3,sys; db=sqlite3.connect('memory/omnilab_memory.db'); sys.exit(0 if db.execute('SELECT 1 FROM experiments WHERE name LIKE ?', ('Experiment 004%',)).fetchone() else 1)"; then
  echo "Experiment 004 already exists. Stopped."; exit 1
fi
python $C/memory_engine.py backup --destination ~/OmniLab/backups/before_experiment_004.db || exit 1
H=$(sha256sum $C/index_benchmark.py | cut -d' ' -f1)
E=$(python $C/experiment_engine.py create --name "$NAME" --hypothesis "Indexed lookup is at least 2x faster at 1000 rows in all five runs, and not in all five runs at 100 rows." | awk '/Experiment ID/{print $NF}')
[ -n "$E" ] || exit 1
python $C/experiment_engine.py design --experiment $E --methodology "Five captured runs of index_benchmark.py, alternating which condition goes first." --variables '{"independent":["index","rows"],"dependent":["lookup_seconds"]}' --controls '{"same":["data","keys","code","device"]}' --parameters "{\"source_sha256\":\"$H\",\"runs\":5}" || exit 1
N=0
for F in plain index plain index plain; do
  N=$((N+1))
  R=$(python $C/experiment_engine.py start --experiment $E --seed $N | awk '/Run ID/{print $NF}')
  [ -n "$R" ] || exit 1
  echo "Run $N of 5..."
  python $C/controlled_executor.py execute --run $R --script "$PWD/$C/index_benchmark.py" --script-args --first $F >/dev/null || break
done
python $C/evaluate_index_rule.py $E
