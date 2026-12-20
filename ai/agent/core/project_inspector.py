import os
import re
import json
import hashlib
from datetime import datetime
from report_exporter import export_report

PROJECT = os.path.expanduser(
    "~/OmniLab/projects/Pixelforge-AI"
)

OUTPUT = os.path.expanduser(
    "~/OmniLab/ai/agent/reports"
)

EXTENSIONS = {".js", ".html", ".css", ".py", ".md", ".json"}


def inspect_project():
    results = []

    for root, dirs, files in os.walk(PROJECT):
        dirs[:] = [d for d in dirs if d != ".git"]

        for filename in files:
            path = os.path.join(root, filename)
            ext = os.path.splitext(filename)[1].lower()

            if ext not in EXTENSIONS:
                continue

            try:
                with open(path, "rb") as f:
                    raw = f.read()

                content = raw.decode("utf-8")
                lines = content.splitlines()

                functions = re.findall(
                    r"\bfunction\s+([A-Za-z_$][\w$]*)",
                    content
                )

                classes = re.findall(
                    r"\bclass\s+([A-Za-z_$][\w$]*)",
                    content
                )

                todos = re.findall(
                    r"TODO|FIXME",
                    content,
                    re.IGNORECASE
                )

                imports = re.findall(
                    r"""(?:import\s+.*?from\s+|require\()["']([^"']+)["']""",
                    content
                )

                results.append({
                    "file": os.path.relpath(path, PROJECT),
                    "size_bytes": len(raw),
                    "lines": len(lines),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "functions": functions,
                    "classes": classes,
                    "imports": imports,
                    "todo_count": len(todos)
                })

            except (OSError, UnicodeDecodeError) as error:
                results.append({
                    "file": os.path.relpath(path, PROJECT),
                    "error": str(error)
                })

    return results


def main():
    os.makedirs(OUTPUT, exist_ok=True)

    report = {
        "project": os.path.basename(PROJECT),
        "inspection_time": datetime.now().isoformat(),
        "inspection_type": "read-only",
        "files": inspect_project()
    }

    destination = os.path.join(
        OUTPUT, "pixelforge_inventory.json"
    )

    with open(destination, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("OMNILAB PROJECT INSPECTION COMPLETE")
    print("Files inspected:", len(report["files"]))

    for item in report["files"]:
        if "error" in item:
            print("ERROR:", item["file"], item["error"])
            continue

        print(
            f"{item['file']}: "
            f"{item['lines']} lines | "
            f"{item['size_bytes']} bytes | "
            f"{len(item['functions'])} functions | "
            f"{item['todo_count']} TODO/FIXME"
        )

    print("\nJSON report saved:", destination)

    try:
        export_report(
            destination,
            title="OmniLab Project Inspection"
        )
    except Exception as error:
        print("HTML EXPORT FAILED:", error)


if __name__ == "__main__":
    main()
