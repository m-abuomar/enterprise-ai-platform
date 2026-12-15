"""Verify .env.example documents every OLLAMA_HOST-style variable
referenced in docker-compose.yml, catching drift between the two.
"""

import re
import sys
from pathlib import Path

from eai.repo_paths import REPO_ROOT

# The repo root is anchored on this module's location, not the working directory, so the
# check gives the same answer from the repo root (pre-commit), a subfolder or a test.
# eai.repo_paths uses only the standard library, so the pre-commit hook needs no project
# dependencies.
COMPOSE_FILE = REPO_ROOT / "docker-compose.yml"
ENV_EXAMPLE = REPO_ROOT / ".env.example"


def referenced_variables(compose_text: str) -> set[str]:
    """Variables referenced as ${VAR...} or ${VAR:-default} in compose."""
    return set(re.findall(r"\$\{(\w+)(?::-[^}]*)?\}", compose_text))


def documented_variables(env_example_text: str) -> set[str]:
    """Variables assigned at the start of a line (VAR=...) in .env.example."""
    return set(re.findall(r"^(\w+)=", env_example_text, re.MULTILINE))


def missing_variables(compose_text: str, env_example_text: str) -> set[str]:
    return referenced_variables(compose_text) - documented_variables(env_example_text)


def main(compose_file: Path | None = None, env_example: Path | None = None) -> int:
    compose_text = (compose_file or COMPOSE_FILE).read_text()
    env_example_text = (env_example or ENV_EXAMPLE).read_text()

    missing = missing_variables(compose_text, env_example_text)
    if missing:
        print(f"❌ .env.example is missing: {', '.join(sorted(missing))}")
        return 1

    print("✅ .env.example is in sync with docker-compose.yml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
