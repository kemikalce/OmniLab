
import os
import time
import requests

API_KEY_FILE = os.path.expanduser(
    "~/.config/omnilab/groq_api_key"
)

API_URL = "https://api.groq.com/openai/v1/chat/completions"

DEFAULT_MODEL = "openai/gpt-oss-20b"


def ask_ai(prompt, model=DEFAULT_MODEL, max_tokens=2500):

    with open(API_KEY_FILE, "r") as file:
        api_key = file.read().strip()

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": model,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.3,
        "max_completion_tokens": max_tokens
    }

    delays = [5, 15, 30]

    for attempt in range(4):

        try:
            response = requests.post(
                API_URL,
                headers=headers,
                json=payload,
                timeout=120
            )

            if response.status_code == 429:
                if attempt == 3:
                    raise RuntimeError(
                        "Groq rate limit persists after retries. "
                        "Try again later."
                    )

                retry_after = response.headers.get(
                    "retry-after"
                )

                try:
                    wait = float(retry_after)
                except (TypeError, ValueError):
                    wait = delays[attempt]

                wait = max(1, min(wait, 120))

                print(
                    f"Groq rate limit reached. "
                    f"Waiting {wait:g} seconds..."
                )

                time.sleep(wait)
                continue

            if response.status_code >= 500:
                if attempt == 3:
                    response.raise_for_status()

                time.sleep(delays[attempt])
                continue

            response.raise_for_status()

            result = response.json()

            choice = result["choices"][0]
            content = choice["message"]["content"]

            if not content:
                raise RuntimeError(
                    "Groq returned an empty response."
                )

            return content

        except requests.exceptions.Timeout:
            if attempt == 3:
                raise RuntimeError(
                    "Groq request timed out after retries."
                )

            time.sleep(delays[attempt])

        except requests.exceptions.HTTPError as error:
            raise RuntimeError(
                f"Groq HTTP error: {error.response.status_code}"
            ) from None

    raise RuntimeError("Groq request failed.")
