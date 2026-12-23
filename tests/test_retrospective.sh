# A retrospective PASS must not establish a claim. Run from ~/OmniLab.
T=$(mktemp -d); mkdir "$T/OmniLab"; cp -r ai "$T/OmniLab/"
export HOME="$T" PYTHONDONTWRITEBYTECODE=1
cd "$T/OmniLab/ai/agent/core" || exit 1
for f in "memory_engine.py init" "experiment_engine.py init" migrate_experiment_v02.py migrate_knowledge_v01.py; do python $f >/dev/null; done
K="python knowledge_engine.py"
try() { # name, evaluation type, expected
  E=$(python experiment_engine.py create --name t --hypothesis h | awk '/Experiment ID/{print $NF}')
  python experiment_engine.py design --experiment $E --methodology m --variables '{}' --controls '{}' --parameters '{}' >/dev/null
  python -c "
import sqlite3, sys, os
db = sqlite3.connect(os.path.expanduser('~/OmniLab/memory/omnilab_memory.db'))
d = db.execute('SELECT id FROM experiment_designs WHERE experiment_id=?', (sys.argv[1],)).fetchone()[0]
db.execute(\"INSERT INTO experiment_evaluations VALUES (?,?,?,?,'{}','{}','PASS','[]','t')\", ('v'+sys.argv[1], sys.argv[1], d, sys.argv[2]))
db.commit()" $E $2
  C=$($K create-claim --name c --statement s --knowledge-type finding --experiment $E | grep claim_id | cut -d'"' -f4)
  $K attach-evidence --claim-id $C --evaluation-id v$E --evidence-type supports --explanation e >/dev/null
  if $K revise-claim --claim-id $C --statement s --knowledge-type finding --status established --human-approved --reviewer me >/dev/null 2>&1; then got=accepted; else got=refused; fi
  if [ $got = $3 ]; then echo "OK   $1"; else echo "FAIL $1: got $got"; fi
}
try "retrospective PASS refused" sqlite_index_performance refused
try "other PASS accepted" design_rule accepted
rm -rf "$T"
