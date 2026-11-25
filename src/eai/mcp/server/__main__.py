"""python -m eai.mcp.server [--transport stdio|streamable-http] [--port N]"""

import sys

from eai.mcp.server.app import main

if __name__ == "__main__":
    sys.exit(main())
