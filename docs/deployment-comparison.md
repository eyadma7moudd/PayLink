# PayLink Deployment Comparison

## Scope

This comparison evaluates three deployment approaches for the Phase 2 PayLink
stack: the local Docker Compose environment, a cloud virtual machine (VM), and
a managed container service. The stack includes the FastAPI application,
PostgreSQL, three mock billers, and any broker or split services adopted by the
team.

## Options

| Option | Cost profile | Scaling | Operational risk | Best use |
| --- | --- | --- | --- | --- |
| Local Docker Compose | Lowest direct cost; uses an existing laptop | Manual; limited to the host | Host failure, manual backups, and no built-in high availability | Development, demos, and acceptance testing |
| Cloud VM | Predictable instance and storage cost; database and backups are additional | Manual vertical scaling or VM duplication | The team manages OS patches, networking, deployments, backups, and recovery | Small pilot with full infrastructure control |
| Managed container service | Higher platform cost and possible per-request or per-task charges | Built-in horizontal scaling, rolling deployments, and service health replacement | Lower infrastructure risk, but more vendor configuration and possible lock-in | Production-like deployment and future growth |

## Recommendation

Use Docker Compose locally as the mandatory development and demonstration
environment. It gives every team member the same application, database, mock
biller, and health-check behavior with minimal setup.

For a hosted pilot, use a managed container service such as AWS ECS/Fargate or
Azure Container Apps. It is the best fit for PayLink because the API, mock
billers, notifications, reconciliation, and broker can remain separate
containers with independent health checks and deployment boundaries. A managed
PostgreSQL service should be used instead of running the production database in
the application VM or container.

A single cloud VM is a reasonable lower-cost fallback for a student demo, but it
creates a larger operational burden and a single failure domain. It should not
be the preferred production architecture unless the priority is minimizing
monthly infrastructure cost and the team accepts manual recovery.

## Decision criteria

- **Cost:** Compose is effectively free locally; a VM has a predictable base
  cost; managed containers cost more but reduce operations work.
- **Scaling:** Compose and a single VM scale manually. Managed containers can
  add application replicas and replace unhealthy tasks automatically.
- **Risk:** Compose is safest for reproducible development. A VM concentrates
  failure and maintenance responsibilities. Managed services reduce host
  maintenance but add provider dependency and configuration complexity.
- **Migration path:** Container images and environment-based configuration keep
  the local Compose setup portable to either hosted option.
