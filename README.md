# ABABIL (Autonomous Build, Audit, and Backlog Integration Layer)

A locally deployable software factory. A business request goes in, and tested, approved software with a traceable record comes out. 

Ababil operates through a continuous three-stage lifecycle:

- **Learn:** Convert a business request into a product document and numbered requirements.
- **Deliver:** Generate code in a workspace repository, execute tests, obtain approval, and log an audit trail.
- **Operate:** Monitor the running application and convert findings into new backlog items.

Global policies enforce rules across all three stages and can block a release if criteria are not met.

## Status

The core foundation is in place, with the **Learn** stage currently in development.


## Quick start

**Prerequisites:** 

Docker with Compose v2. 

_(An NVIDIA GPU is optional for hardware acceleration.)_

1. Configure the environment and start the services:

```bash
cp .env.example .env
docker compose up -d
docker compose exec ollama-engine ollama list
```

## Layout

- `factory/`: the Python core, including the role-based model client.
- `config/`: `roles.toml` maps each stage's role to a model.
- `docs/`: vision, roadmap, and design decisions.
- `workspace/`: generated projects, each with its own git repo. Not tracked here.
- `legacy/`: frozen earlier work (sandbox, agent, evaluations). Not integrated with the factory.
- `docker-compose.yml`: model engine and model puller.