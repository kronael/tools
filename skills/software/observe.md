# Observability

## Logging

- Format: `code.md` § Layout and formatting; `key=value` fields follow the message.
- CRITICAL prefix for monitoring alerts
- RUST_LOG: `info` (prod), `debug` (dev), `module::path=debug,info` (selective)

## Monitoring

- Liveness and readiness: `service.md`. Metrics: /metrics (Prometheus)
- Prometheus labels: NEVER unbounded values, ONLY bounded enums. High cardinality -> logs.

## Alerting

- ALWAYS SLO + burn-rate alerts over absolute error counts when the project has stated SLOs
- ALWAYS attach `runbook_url` annotation pointing at the playbook on Prometheus alerts

## Error Handling

- Hierarchy: ApplicationError, InfrastructureError, DomainError
- Retries: `code.md` § System changes.
- Alert on >10 persistent failures
