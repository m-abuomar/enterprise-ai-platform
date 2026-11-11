"""python -m eai.mcp_server [--transport stdio|streamable-http] [--port N]"""

import sys

from eai.mcp_server.server import main

if __name__ == "__main__":
    sys.exit(main())
