# Folia compatibility audit

- Status: implementation baseline for M1 / P2.5
- Target: Paper 26.3 and Folia 26.3
- Audited baseline: `main` after v1.0.0 scope PR #55
- Compatibility declaration: intentionally absent until implementation and runtime gates pass

## Findings

### Runtime inventory

| Area | Current implementation | Folia assessment |
|---|---|---|
| Plugin entry point | `TemplatePlugin` loads config, starts modules, registers command | No explicit Bukkit main-thread assumption found in entry-point code |
| Module lifecycle | `ModuleManager` and `ResourceScope` own startup/shutdown resources | Core lifecycle is platform-neutral; scope synchronization protects its registry, not arbitrary module state |
| Scheduler adapter | Baseline `PaperTaskScheduler` used `BukkitScheduler`; PR #56 replaces it with global, region, entity and async schedulers | New adapter follows Paper's region-aware API family; compile, adapter lifecycle and runtime validation are still pending |
| Commands | Paper Lifecycle API / Brigadier; reads immutable current config and sends a message to the command sender | Commands execute in the sender's owning context; do not move sender access to async work |
| Configuration | Core config state is atomically published; Paper YAML adapter performs filesystem I/O | No region-owned world access, but reload currently performs disk I/O inside command execution and should be moved off tick threads |
| Events/listeners | No feature listener registrations or world/entity/block handlers in current sample | No event-specific region assumptions found in the current sample |
| Shared mutable state | No plugin-owned mutable gameplay state in current sample; config snapshot is immutable/atomically published | Future modules must explicitly own and synchronize shared state |

### Scheduler API decision

Use the scheduler family available in Paper 26.3 and Folia 26.3 for the same artifact:

- Global region scheduler: server-wide coordination not tied to a location or entity.
- Region scheduler: world/block/chunk work at a supplied location.
- Entity scheduler: work on a supplied entity; it follows the entity across region changes.
- Async scheduler: file/network I/O and pure computation only; never access Bukkit world, block, inventory, or entity state from this context.

Do not emulate region/entity operations through a global or legacy Bukkit scheduler. Do not expose a generic `runSync` method.

### Required adapter contract

Keep scheduler integration in `plugin-paper`: no current Core use case requests scheduling, and Core must remain free of Bukkit/Paper/Folia types.

Expose one-shot operations only for the initial release:

- `executeGlobal(owner, action)`
- `executeRegion(owner, location, action)`
- `executeEntity(owner, entity, action, retired)`
- `executeAsync(owner, action)`

Each operation returns a Core `TaskHandle` registered in the owning module's `ResourceScope`. Adapter cancellation must be idempotent. If an entity retires before its task can run, the task handle must become terminal and the optional retirement callback must run without touching the retired entity. Scheduling failures must not leave a registered orphan handle.

No delayed/repeating abstraction is added until a concrete feature requires explicit tick or wall-clock semantics.

## Implementation work

1. Replace the legacy main-thread scheduler call with the four Paper/Folia scheduler APIs.
2. Make scheduling registration transactional: if platform scheduling fails, do not leak a task handle into the module scope.
3. Model entity retirement and cancellation races explicitly.
4. Add adapter-level tests using scheduler fakes or MockBukkit-supported seams; add Core state-machine tests for retirement/cancellation races.
5. Move configuration reload I/O off the sender's region/global tick thread, then marshal the response back to the sender's entity/global context. Do not access sender or other Bukkit state from async work.
6. Audit all platform API call sites again after changes and record evidence.
7. Add an isolated Folia 26.3 smoke workflow and runtime acceptance procedure. Keep Paper smoke green.
8. Add `folia-supported: true` only after both Paper and Folia runtime acceptance pass.

## Runtime acceptance matrix

| Case | Paper 26.3 | Folia 26.3 |
|---|---:|---:|
| Plugin enable / disable | Required | Required |
| `/template` from console | Required | Required |
| `/template` from player | Required | Required |
| Global task executes | Required | Required |
| Region task executes at target location | Required | Required |
| Entity task executes for player | Required | Required |
| Entity retirement callback | Required | Required |
| Async task executes without platform-state access | Required | Required |
| Module scope cancels pending tasks | Required | Required |
| Config reload does not block a tick thread | Required | Required |
| No thread-ownership exceptions | Required | Required |
| Normal process shutdown | Required | Required |

## Safety constraints

- Use only disposable local/GitHub-hosted test servers.
- Never install or test this candidate on production OrzMC servers.
- Do not alter `OrzMC/RealTime` or `OrzMC/OrzMCPlugin`; they remain read-only references.
- The Folia support metadata remains absent until all required runtime evidence exists.
- No EULA bypass: the existing `MINECRAFT_EULA_ACCEPTED=true` authorization gate remains mandatory for automated server startup.
- Do not publish marketplace versions from feature branches or pull requests.
