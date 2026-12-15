"""Identity and import hygiene of eai.mcp.server (2.2.3)."""

import subprocess
import sys

from eai.mcp import server as mcp_server
from tests.support.paths import SRC


def test_version_is_pinned_so_a_bump_is_deliberate():
    assert mcp_server.__version__ == "0.2.0"


def test_server_name_is_pinned():
    assert mcp_server.SERVER_NAME == "eai"


def test_importing_the_package_loads_no_heavy_modules_and_prints_nothing():
    code = (
        "import sys\n"
        "import eai.mcp.server\n"
        "heavy = [m for m in ('chromadb', 'sentence_transformers', 'torch') if m in sys.modules]\n"
        "print('HEAVY:' + ','.join(heavy))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(SRC), "PATH": ""},
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "HEAVY:"
