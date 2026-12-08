"""python -m eai.mcp.server [--transport stdio|streamable-http] [--port N] [--host ADDRESS]
[--setup-wait SECONDS] [--offline]"""

import sys

from eai.mcp.server.app import main

if __name__ == "__main__":
    sys.exit(main())
