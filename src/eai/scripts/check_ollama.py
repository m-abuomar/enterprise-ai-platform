"""Quick healthcheck for Ollama connectivity.

Usage:
    python scripts/check_ollama.py
"""

import os
import sys
import urllib.error
import urllib.request

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")


def main() -> None:
    url = f"{OLLAMA_HOST}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            if response.status == 200:
                print(f"✅ Ollama reachable at {OLLAMA_HOST}")
                sys.exit(0)
            print(f"❌ Ollama responded with unexpected status {response.status}")
            sys.exit(1)
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"❌ Ollama not reachable at {OLLAMA_HOST}: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
