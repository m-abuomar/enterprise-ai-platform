"""The MCP server service in docker-compose.prod.yml (Story 2.6.4).

The file is only parsed here, nothing is started. Messages are literals on purpose, so a change
fails loudly.
"""

import yaml

from tests.support.paths import REPO_ROOT

COMPOSE_FILE = REPO_ROOT / "docker-compose.prod.yml"


def load_services():
    with COMPOSE_FILE.open() as handle:
        return yaml.safe_load(handle)["services"]


def test_the_mcp_service_exists():
    assert "mcp" in load_services()


def test_the_mcp_service_has_no_profile_so_up_and_down_manage_it():
    assert "profiles" not in load_services()["mcp"]


def test_the_mcp_service_publishes_only_the_loopback_port():
    assert load_services()["mcp"]["ports"] == ["127.0.0.1:3001:3001"]


def test_the_mcp_service_restarts_unless_stopped():
    assert load_services()["mcp"]["restart"] == "unless-stopped"


def test_the_mcp_service_memory_limit_is_700m():
    assert load_services()["mcp"]["mem_limit"] == "700m"


def test_the_mcp_service_runs_the_streamable_http_server_offline():
    assert load_services()["mcp"]["command"] == [
        "python",
        "-m",
        "eai.mcp.server",
        "--transport",
        "streamable-http",
        "--host",
        "0.0.0.0",
        "--offline",
        "--ready-file",
        "/tmp/eai-mcp-ready",
    ]


def test_the_mcp_service_uses_the_app_image_and_the_same_environment():
    services = load_services()

    assert services["mcp"]["image"] == services["app"]["image"]
    assert services["mcp"]["environment"] == services["app"]["environment"]
    assert services["mcp"]["volumes"] == services["app"]["volumes"]


def test_the_mcp_service_waits_for_a_healthy_chroma():
    depends_on = load_services()["mcp"]["depends_on"]

    assert depends_on["chroma"]["condition"] == "service_healthy"


def test_the_mcp_service_has_a_healthcheck():
    assert "test" in load_services()["mcp"]["healthcheck"]


def test_the_healthcheck_requires_the_ready_file_the_server_writes():
    mcp = load_services()["mcp"]
    ready_file = mcp["command"][mcp["command"].index("--ready-file") + 1]

    assert mcp["healthcheck"]["test"].startswith(f"[ -f {ready_file} ] || exit 1;")


def test_chroma_stays_unpublished():
    assert "ports" not in load_services()["chroma"]


def test_the_app_service_stays_a_one_off_cli_service():
    app = load_services()["app"]

    assert app["profiles"] == ["cli"]
    assert app["restart"] == "no"


def test_the_mcp_client_is_a_one_off_service_on_the_server_network():
    client = load_services()["mcp-client"]

    assert client["profiles"] == ["cli"]
    assert client["restart"] == "no"
    assert client["network_mode"] == "service:mcp"
    assert client["depends_on"]["mcp"]["condition"] == "service_healthy"
    assert "ports" not in client
    assert "extra_hosts" not in client


def test_the_mcp_client_uses_the_app_image_and_the_same_environment():
    services = load_services()

    assert services["mcp-client"]["image"] == services["app"]["image"]
    assert services["mcp-client"]["environment"] == services["app"]["environment"]
