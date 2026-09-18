"""Verify .env.example documents every OLLAMA_HOST-style variable
referenced in docker-compose.yml, catching drift between the two.
"""

import re
import sys
from pathlib import Path

COMPOSE_FILE = Path("docker-compose.yml")
ENV_EXAMPLE = Path(".env.example")


def main() -> None:
    compose_text = COMPOSE_FILE.read_text()
    env_example_text = ENV_EXAMPLE.read_text()

    # Find variables referenced as ${VAR...} or ${VAR:-default} in compose
    referenced = set(re.findall(r"\$\{(\w+)(?::-[^}]*)?\}", compose_text))
    documented = set(re.findall(r"^(\w+)=", env_example_text, re.MULTILINE))

    missing = referenced - documented
    if missing:
        print(f"❌ .env.example is missing: {', '.join(sorted(missing))}")
        sys.exit(1)

    print("✅ .env.example is in sync with docker-compose.yml")


if __name__ == "__main__":
    main()
