# Docker restart policies

A container that exits is not restarted unless a restart policy says so. The policy `unless-stopped` restarts the container after a crash or a Docker daemon restart, but not if an operator stopped it by hand.

The policy `on-failure` restarts the container only when it exits with a non-zero status, and accepts a maximum retry count such as `on-failure:5`. The policy `always` also restarts the container after a manual stop once the daemon restarts.

Use a health check together with the policy. A container that is running but unhealthy is not restarted by Docker itself, so an orchestrator or a watchdog script has to act on the health status.
