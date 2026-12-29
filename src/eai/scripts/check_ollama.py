"""Quick healthcheck for Ollama connectivity.

Usage:
    python -m eai.scripts.check_ollama
"""

import os
import sys
import urllib.error
import urllib.request

from eai.text import one_line

DEFAULT_OLLAMA_HOST = "http://localhost:11434"


def main() -> int:
    # Read at call time, not import time, so the environment (and tests) can change it.
    host = os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
    url = f"{host}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            if response.status == 200:
                print(f"✅ Ollama reachable at {host}")
                return 0
            print(f"❌ Ollama responded with unexpected status {response.status}")
            return 1
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"❌ Ollama not reachable at {host}: {one_line(e)}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
