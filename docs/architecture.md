# Architecture

- `plugin-core` is platform-independent and must not import Bukkit, Paper or Folia classes.
- `plugin-paper` owns the JavaPlugin entry point, metadata, command registration, platform adapters and Paper/Folia scheduler integration.
- The entry point is the composition root; dependencies are wired explicitly.
- Modules start in declaration order and stop in reverse order. Startup failure triggers rollback including the failing module (for partial initialization); shutdown attempts every started module. Stop is idempotent; restart is unsupported.
- A module must clean up resources acquired before its own start failed. Async tasks and scheduler handles belong to the initiating module's `ResourceScope`.
- Commands use traditional `plugin.yml` and the Paper Lifecycle API + Brigadier registration.
- Scheduler integration uses Paper's region-aware scheduler family on both Paper and Folia: global, region, entity and async. There is no generic `runSync` API.
- Entity work must use the entity scheduler; location/block work must use the region scheduler; async work must not touch Bukkit/Paper server state.
- Configuration reload I/O runs asynchronously; any sender response is marshalled back to the sender's entity scheduler or the global scheduler for console senders.
- Folia compatibility is not declared until the isolated Folia 26.3 runtime gate and the full acceptance matrix pass.

See [P2 runtime design](p2-runtime-design.md) and [Folia compatibility audit](folia-compatibility-audit.md).
