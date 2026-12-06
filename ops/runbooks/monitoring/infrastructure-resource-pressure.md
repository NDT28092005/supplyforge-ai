# Runbook: Infrastructure resource pressure

## Scope

Use this runbook for host CPU, memory, filesystem, network-error and container
CPU-throttling alerts. The metrics come from `node-exporter`; container
metrics additionally need the optional cAdvisor profile.

## Triage

1. Open Grafana dashboard `SupplyForge - 08. Infrastructure Health` and use a
   six-hour range. Identify the affected `instance`, mountpoint, interface or
   container before making changes.
2. Confirm the exporter can be scraped:

   ```bash
   curl -fsS http://127.0.0.1:9100/metrics | rg 'node_(cpu_seconds_total|memory_MemAvailable_bytes|filesystem_avail_bytes)'
   ```

3. On the affected host, collect a non-mutating snapshot:

   ```bash
   uptime
   free -h
   df -hT
   docker stats --no-stream
   ```

4. For an unexpected network-error alert, inspect interface counters and the
   Docker network before restarting anything:

   ```bash
   ip -s link
   docker network inspect supplyforge-ai_default
   ```

## Recovery guidance

Free capacity or reduce the workload that caused sustained pressure, then
verify that the metric falls below the threshold. Treat a read-only filesystem
as a storage incident: preserve logs, inspect kernel/storage messages and
repair the underlying host before restarting dependent services.
