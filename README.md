# OmniLab

> **Status: early development.** OmniLab is experimental and incomplete. Expect bugs and changes, and do not treat its results as scientific proof.

An experimental AI research environment for hypothesis development, controlled experimentation, evaluation, and research knowledge management. It runs in Termux on Android, under human oversight.

## Setup

Clone into ~/OmniLab (the code expects this exact path):

~~~bash
pkg install python git -y
git clone https://github.com/kemikalce/OmniLab.git ~/OmniLab
cd ~/OmniLab
pip install -r requirements.txt
~~~

Create the database (once, in this order):

~~~bash
python ai/agent/core/memory_engine.py init
python ai/agent/core/experiment_engine.py init
python ai/agent/core/migrate_experiment_v02.py
python ai/agent/core/migrate_knowledge_v01.py
python ai/agent/core/migrate_feedback_v04.py
~~~

## AI planning (optional)

~~~bash
termux-setup-storage
python ai/agent/core/setup_groq.py
python ai/agent/core/orchestrator.py "your objective"
~~~

The API key is stored in ~/.config/omnilab/, outside the repository.

## Tests

From ~/OmniLab, using a temporary database:

~~~bash
bash tests/run_tests.sh
~~~

All 10 lines should start with OK.

## Limits

- A PASS covers only the tested script and environment.
- The script executor is not a sandbox. Only run code you trust.
- The database is not tracked by Git. Back it up separately.
