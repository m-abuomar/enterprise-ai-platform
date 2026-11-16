"""Tests for scripts/launch-oci-instance.sh with fake terraform and oci commands (Story 2.2.7).

The script is copied into a temporary tree next to an empty infra/oci folder, so nothing in
the repo is read. The fake commands answer only what the script asks, and the retry intervals
are set to 0 so no test waits. No real OCI call is made.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "launch-oci-instance.sh"
BASH = shutil.which("bash")
SYSTEM_PATH = "/usr/bin:/bin"

pytestmark = pytest.mark.skipif(BASH is None, reason="bash not found")

FAKE_TERRAFORM = """case "$*" in
  "output -raw compartment_id") echo compartment ;;
  "output -raw public_subnet_id") echo subnet ;;
  "output -raw instance_id") echo first-instance ;;
  "output -raw instance_shape") echo VM.Standard.E2.1.Micro ;;
  *) exit 9 ;;
esac"""

FAKE_OCI = """echo "$*" >> "$CALLS"
case "$1 $2 $3" in
  "compute instance get") echo value ;;
  "compute instance list-vnics") echo 203.0.113.7 ;;
  "compute instance list")
    case "$*" in
      *--lifecycle-state*) echo running-instance ;;
      *) echo 0 ;;
    esac ;;
  "compute instance launch")
    launches=$(grep -c "compute instance launch" "$CALLS")
    if [ "$launches" -le "$FAIL_FIRST" ]; then
      echo '{"code": "InternalError", "message": "Out of host capacity."}'
      exit 1
    fi
    echo '"lifecycle-state": "RUNNING"' ;;
  *) exit 9 ;;
esac"""


def write_command(path, body):
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def run_launch(tmp_path, max_attempts=None, fail_first=99):
    tree = tmp_path / "tree"
    (tree / "scripts").mkdir(parents=True)
    (tree / "infra" / "oci").mkdir(parents=True)
    script = tree / "scripts" / "launch-oci-instance.sh"
    shutil.copy(SCRIPT, script)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    write_command(bin_dir / "terraform", FAKE_TERRAFORM)
    write_command(bin_dir / "oci", FAKE_OCI)
    key = tmp_path / "key.pub"
    key.write_text("ssh-ed25519 AAAA test\n")

    env = {
        "PATH": f"{bin_dir}:{SYSTEM_PATH}",
        "HOME": str(tmp_path),
        "SSH_KEY_PATH": str(key),
        "CALLS": str(tmp_path / "calls.log"),
        "FAIL_FIRST": str(fail_first),
        "CAPACITY_RETRY_INTERVAL_SECONDS": "0",
        "RATE_LIMIT_RETRY_INTERVAL_SECONDS": "0",
        "NETWORK_RETRY_INTERVAL_SECONDS": "0",
    }
    if max_attempts is not None:
        env["MAX_ATTEMPTS"] = max_attempts
    return subprocess.run(
        [BASH, str(script), "test-vm"], capture_output=True, text=True, env=env, timeout=60
    )


def launch_calls(tmp_path):
    path = tmp_path / "calls.log"
    lines = path.read_text().splitlines() if path.exists() else []
    return [line for line in lines if line.startswith("compute instance launch")]


def test_limit_of_three_stops_after_three_failed_attempts(tmp_path):
    result = run_launch(tmp_path, max_attempts="3")

    assert result.returncode == 3
    assert "Stopped after 3 attempt(s)" in result.stderr
    assert len(launch_calls(tmp_path)) == 3
    assert result.stdout.count("Attempt #") == 3


def test_limit_of_one_stops_after_one_failed_attempt(tmp_path):
    result = run_launch(tmp_path, max_attempts="1")

    assert result.returncode == 3
    assert "Stopped after 1 attempt(s)" in result.stderr
    assert len(launch_calls(tmp_path)) == 1


def test_limit_of_one_allows_a_launch_that_succeeds(tmp_path):
    result = run_launch(tmp_path, max_attempts="1", fail_first=0)

    assert result.returncode == 0
    assert "SUCCESS - test-vm is RUNNING." in result.stdout
    assert "VM_IP=203.0.113.7" in result.stdout
    assert len(launch_calls(tmp_path)) == 1


def test_without_a_limit_it_retries_until_a_launch_succeeds(tmp_path):
    result = run_launch(tmp_path, fail_first=4)

    assert result.returncode == 0
    assert "SUCCESS - test-vm is RUNNING." in result.stdout
    assert len(launch_calls(tmp_path)) == 5


@pytest.mark.parametrize("value", ["abc", "-1", "1.5"])
def test_invalid_limit_is_rejected_before_any_oci_call(tmp_path, value):
    result = run_launch(tmp_path, max_attempts=value)

    assert result.returncode == 2
    assert "MAX_ATTEMPTS must be a whole number" in result.stderr
    assert not (tmp_path / "calls.log").exists()
