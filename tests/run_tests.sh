set -e
T=$(mktemp -d); mkdir "$T/OmniLab"; cp -r ai "$T/OmniLab/"; export HOME="$T" PYTHONDONTWRITEBYTECODE=1
cd "$T/OmniLab/ai/agent/core"
python memory_engine.py init >/dev/null; python experiment_engine.py init >/dev/null
python migrate_experiment_v02.py >/dev/null; python migrate_knowledge_v01.py >/dev/null
id(){ grep "$1" | awk '{print $NF}'; }
new(){ E=$(python experiment_engine.py create --name t --hypothesis h | id "Experiment ID"); python experiment_engine.py design --experiment $E --methodology m --variables '{}' --controls '{}' --parameters '{}' >/dev/null; }
start(){ python experiment_engine.py start --experiment $E --seed $1 | id "Run ID"; }
run(){ python controlled_executor.py execute --run $(start $1) --script "$PWD/reproducibility_test.py" --script-args --seed $1 >/dev/null; }
manual(){ python experiment_engine.py result --run $(start 42) --observations "$(python reproducibility_test.py)" >/dev/null; }
PASS_COUNT=0
FAIL_COUNT=0

check(){
    if [ "$2" = "$3" ]; then
        echo "OK   $1"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        echo "FAIL $1: expected $3, got $2"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi
}

cleanup(){
    status=$?
    if [ "$status" -eq 0 ] && [ "$FAIL_COUNT" -eq 0 ]; then
        rm -rf "$T"
        echo "Temporary test environment cleaned up."
    else
        echo "Temporary test environment preserved: $T"
    fi
}
trap cleanup EXIT
verdict(){ python evaluation_engine.py $E | grep '"verdict"' | cut -d'"' -f4; }
new; manual; manual; run 99; run 99; run 99; check "manual primary is not PASS" $(verdict) INCONCLUSIVE
new; run 42; run 42; run 99; check "captured runs PASS" $(verdict) PASS
V=$(python evaluation_engine.py $E --save | grep evaluation_id | cut -d'"' -f4)
claim="python knowledge_engine.py"
r=ok; $claim create-claim --name x --statement s --knowledge-type finding --status established --human-approved --reviewer me >/dev/null 2>&1 || r=refused; check "no direct established" $r refused
C=$($claim create-claim --name c --statement s --knowledge-type finding --experiment $E | grep claim_id | cut -d'"' -f4)
up(){ $claim revise-claim --claim-id $C --statement s --knowledge-type finding --status established --human-approved --reviewer me >/dev/null 2>&1 && echo ok || echo refused; }
check "no evidence refused" $(up) refused
$claim attach-evidence --claim-id $C --evaluation-id $V --evidence-type supports --explanation e >/dev/null
check "PASS evidence accepted" $(up) ok
M=$(python memory_engine.py add --type n --name zebra --content a | id "^ID"); python memory_engine.py revise --id $M --content b >/dev/null
check "search latest only" $(python memory_engine.py search --query zebra | wc -l) 1
A=$E; new; B=$E; E=$A
C=$($claim create-claim --name d --statement s --knowledge-type finding --experiment $B | grep claim_id | cut -d'"' -f4)
$claim attach-evidence --claim-id $C --evaluation-id $V --evidence-type supports --explanation e >/dev/null
check "other experiment PASS refused" $(up) refused
r=ok; $claim revise-claim --claim-id $C --statement s --knowledge-type finding --experiment $A >/dev/null 2>&1 || r=refused; check "relinking refused" $r refused
C=$($claim create-claim --name u --statement s --knowledge-type finding | grep claim_id | cut -d'"' -f4)
$claim attach-evidence --claim-id $C --evaluation-id $V --evidence-type supports --explanation e >/dev/null
check "unlinked claim refused" $(up) refused
$claim revise-claim --claim-id $C --statement s --knowledge-type finding --experiment $A >/dev/null
check "linked then accepted" $(up) ok
# Cleanup is handled by the EXIT trap.

echo
echo "TEST SUMMARY: $PASS_COUNT passed, $FAIL_COUNT failed"

if [ "$FAIL_COUNT" -gt 0 ]; then
    exit 1
fi
