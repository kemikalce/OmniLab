import os
import sys
import json
import uuid
import re
from datetime import datetime

from groq_client import ask_ai
from report_exporter import export_report
from memory_context import get_project_context


BASE = os.path.expanduser("~/OmniLab/ai/agent")
PLAN_DIR = os.path.join(BASE, "plans")

ALLOWED_ACTIONS = {
    "research",
    "analysis",
    "python",
    "file_read",
    "file_write",
    "testing",
    "git_commit",
    "publish",
    "system_change",
    "delete"
}

RESTRICTED_ACTIONS = {
    "git_commit",
    "publish",
    "system_change",
    "delete"
}


def extract_json(response):
    response = response.strip()

    response = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        response,
        flags=re.IGNORECASE
    )

    start = response.find("{")
    end = response.rfind("}")

    if start == -1 or end == -1:
        raise ValueError("AI response did not contain valid JSON.")

    return json.loads(response[start:end + 1])


def validate_plan(data):
    if not isinstance(data, dict):
        raise ValueError("Plan must be a JSON object.")

    if not isinstance(data.get("objective"), str):
        raise ValueError("Plan objective is missing.")

    tasks = data.get("tasks")

    if not isinstance(tasks, list) or not tasks:
        raise ValueError("Plan must contain at least one task.")

    if len(tasks) > 12:
        raise ValueError("Plan exceeds the 12-task limit.")

    validated = []

    for number, task in enumerate(tasks, start=1):

        if not isinstance(task, dict):
            raise ValueError(f"Task {number} is not an object.")

        action = task.get("action_type")
        title = task.get("title")
        description = task.get("description")

        if action not in ALLOWED_ACTIONS:
            raise ValueError(
                f"Task {number} has an unsupported action type."
            )

        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"Task {number} has no title.")

        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"Task {number} has no description.")

        validated.append({
            "id": number,
            "title": title.strip(),
            "description": description.strip(),
            "action_type": action,
            "approval_required": action in RESTRICTED_ACTIONS,
            "execution_status": "not_executed"
        })

    return {
        "objective": data["objective"].strip(),
        "tasks": validated
    }


def create_plan(objective):

    # Retrieve relevant persistent project memory.
    memory = get_project_context()

    memory_context = json.dumps(
        memory,
        ensure_ascii=False,
        indent=2
    )

    prompt = f"""
You are the planning intelligence of OmniLab,
an AI research and development environment.

Create a practical, logically ordered plan for this objective:

{objective}

PERSISTENT OMNILAB MEMORY:

{memory_context}

MEMORY INTERPRETATION RULES:

1. Treat memory records according to their stated classifications.
2. A project_goal describes an intended objective, not an achieved capability.
3. A hypothesis is an unproven proposition, not an established finding.
4. An unresolved record represents an open question or uncertainty.
5. Do not describe stored AI-generated content as verified evidence
   unless its classification and supporting information justify that status.
6. Use relevant existing research questions to avoid unnecessary duplication.
7. Identify useful gaps between current records and the requested objective.
8. If memory is unavailable or empty, plan using the objective alone.
9. Do not invent prior experiments, results, tools or capabilities.
10. Treat knowledge_claims separately from ordinary project memory.
11. A provisional claim is not an established scientific conclusion.
12. An established claim must retain its recorded supporting evidence and approval status.
13. A contradicted claim must be presented with its contradiction, not as settled knowledge.
14. Distinguish supporting, challenging and contextualizing evidence.
15. Preserve evaluation verdicts and limitations when interpreting experimental evidence.
16. An INCONCLUSIVE evaluation must never be presented as proof of a hypothesis.
17. Do not infer scientific validity merely from successful execution or valid output hashes.
18. Use existing knowledge claims to avoid repeating completed work unnecessarily.
19. Identify unresolved contradictions and evidence gaps relevant to the objective.

Return ONLY valid JSON.

Use exactly this structure:

{{
  "objective": "Clear objective",
  "tasks": [
    {{
      "title": "Short task title",
      "description": "Specific explanation of the task",
      "action_type": "research"
    }}
  ]
}}

Allowed action_type values:
- research
- analysis
- python
- file_read
- file_write
- testing
- git_commit
- publish
- system_change
- delete

Rules:
1. Create between 1 and 12 tasks.
2. Order tasks logically.
3. Prefer research, analysis, coding and testing tasks.
4. Do not invent tool names or claim tools have been executed.
5. Do not put shell commands or executable code in descriptions.
6. Mark Git commits, publishing, system changes and deletion
   as their corresponding restricted action types.
7. Never classify an irreversible action as an ordinary task.
8. Keep descriptions clear and actionable.
"""

    response = ask_ai(prompt)
    data = extract_json(response)
    plan = validate_plan(data)

    # Preserve exactly which memory records informed this plan.
    plan["memory_context"] = memory
    plan["memory_references"] = [
        {
            "id": entry["id"],
            "type": entry["type"],
            "name": entry["name"],
            "revision": (
                entry["latest_revision"]["version"]
                if entry.get("latest_revision") else None
            ),
            "classification": (
                entry["latest_revision"]["classification"]
                if entry.get("latest_revision") else None
            )
        }
        for entry in memory.get("entries", [])
    ]

    # Preserve traceability to research claims and their evidence.
    for claim in memory.get("knowledge_claims", []):
        plan["memory_references"].append({
            "id": claim["id"],
            "type": "knowledge_claim",
            "name": claim["name"],
            "revision": claim.get("revision"),
            "classification": claim.get("classification"),
            "status": claim.get("content", {}).get("status"),
            "evidence_ids": [
                evidence["evidence_id"]
                for evidence in claim.get("evidence", [])
            ]
        })

    return plan

def save_plan(plan):

    os.makedirs(PLAN_DIR, exist_ok=True)

    plan_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    plan_id += "_" + uuid.uuid4().hex[:6]

    document = {
        "plan_id": plan_id,
        "created_at": datetime.now().isoformat(),
        "provider": "GroqCloud",
        "status": "planned",
        **plan
    }

    destination = os.path.join(
        PLAN_DIR,
        f"plan_{plan_id}.json"
    )

    with open(destination, "w", encoding="utf-8") as file:
        json.dump(document, file, indent=2, ensure_ascii=False)

    return destination, document


def main():

    if len(sys.argv) < 2:
        print('Usage: python orchestrator.py "Your objective"')
        return

    objective = " ".join(sys.argv[1:]).strip()

    if not objective:
        print("Please provide an objective.")
        return

    print("\nOMNILAB CORE")
    print("Objective:", objective)
    print("\nRequesting an AI-generated plan...")

    try:
        plan = create_plan(objective)
        destination, document = save_plan(plan)

        print("\nPLAN CREATED SUCCESSFULLY")
        print("Plan ID:", document["plan_id"])
        print("Tasks:", len(document["tasks"]))

        for task in document["tasks"]:
            permission = (
                "APPROVAL REQUIRED"
                if task["approval_required"]
                else "AUTONOMOUS"
            )

            print(
                f"\n{task['id']}. {task['title']}"
                f"\n   Action: {task['action_type']}"
                f"\n   Permission: {permission}"
            )

        print("\nPlan saved:", destination)

        export_report(
            destination,
            title="OmniLab AI Task Plan",
            output_name=f"omnilab_plan_{document['plan_id']}.html"
        )

    except Exception as error:
        print("\nOMNILAB PLANNING ERROR")
        print(type(error).__name__ + ":", error)


if __name__ == "__main__":
    main()
