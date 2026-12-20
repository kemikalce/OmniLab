import os
import getpass
import requests
from pathlib import Path

print("OMNILAB - SECURE GROQ CONFIGURATION")

key = getpass.getpass("Enter your Groq API key (hidden): ").strip()

if not key:
    raise SystemExit("No API key supplied.")

secret = Path.home() / ".config" / "omnilab" / "groq_api_key"
secret.parent.mkdir(parents=True, exist_ok=True)

fd = os.open(str(secret), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)

with os.fdopen(fd, "w") as f:
    f.write(key)

os.chmod(secret, 0o600)

print("\nChecking Groq API connection...")

try:
    response = requests.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {key}"},
        timeout=30
    )

    if response.status_code == 200:
        models = response.json().get("data", [])
        print("CONNECTION SUCCESSFUL")
        print("Available models:", len(models))

        for model in models:
            name = model.get("id", "")
            if "gpt-oss" in name or "qwen" in name:
                print("-", name)

    else:
        print("API ERROR:", response.status_code)
        print(response.text[:500])

except requests.RequestException as error:
    print("CONNECTION ERROR:", error)

print("\nAPI configuration saved with restricted permissions.")
