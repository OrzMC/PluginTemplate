# Folia compatibility audit

- Status: **P2.5/P2.6/P2.7 complete**; `folia-supported: true` declared after the same-JAR dual-platform gate
  (Paper 26.3 build 263 + Folia 26.3 build 30, identical SHA-256, `folia_test_metadata_injected: false`)
- Target: Paper 26.3 and Folia 26.3
- Audited baseline: `main` after v1.0.0 scope PR #55
- Compatibility declaration: intentionally absent until implementation and runtime gates pass

## Findings

### Runtime inventory

| Area | Current implementation | Folia assessment |
|---|---|---|
| Plugin entry point | `TemplatePlugin` loads config, starts modules, registers command | No explicit Bukkit main-thread assumption found in entry-point code |
| Module lifecycle | `ModuleManager` and `ResourceScope` own startup/shutdown resources | Core lifecycle is platform-neutral; scope synchronization protects its registry, not arbitrary module state |
| Scheduler adapter | `PaperTaskScheduler` uses global, region, entity and async schedulers | MockBukkit covers all four paths; Paper 26.3 build 263 and Folia 26.3 build 29 console smoke passed; player/region/retirement matrix remains pending |
| Commands | Paper Lifecycle API / Brigadier; reads immutable current config and sends a message to the command sender | Commands execute in the sender's owning context; do not move sender access to async work |
| Configuration | Core config state is atomically published; reload I/O runs through AsyncScheduler; YAML store captures data-folder path at construction and performs file-only operations afterward | Sender responses return through EntityScheduler, RegionScheduler (block sender), or GlobalRegionScheduler (console); runtime smoke verifies console reload |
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


## Thread ownership review (P2.6)

### Confirmed from current source

- A source scan of all Java main sources found no remaining `BukkitScheduler`, `Bukkit.getScheduler()`, `runTask`, `runTaskAsynchronously`, `isPrimaryThread`, world lookup, block lookup, or online-player iteration in production code.
- `plugin-core` remains platform-neutral: it imports only JDK types and publishes immutable `TemplateSettings` snapshots through `AtomicReference`.
- `ConfigService.load/reload` is synchronized, so concurrent reloads are serialized; readers only access the immutable active snapshot.
- `PaperYamlConfigStore` now captures the plugin data-folder path during construction. Async reload performs file/YAML operations only; if the file is missing it throws and lets `ConfigService` handle default initialization, rather than calling `JavaPlugin.saveResource` from an async thread.
- Command entry callbacks read immutable config and message the sender while still in the sender's command context. Reload captures an entity scheduler or block location before leaving that context; the async callback touches only config, logging and the captured scheduler; the final message is sent from entity/region/global scheduler context.
- Current sample modules have no mutable gameplay state, world/block/entity listeners, or cross-region collections. Future modules must document ownership and use the corresponding scheduler for platform state.
- `PaperListenerRegistrar` only registers/unregisters listeners. Listener implementations remain responsible for using the region/entity context of each event; there are no sample gameplay listeners to audit yet.

### Regression coverage

- MockBukkit tests exercise GlobalRegionScheduler, RegionScheduler, EntityScheduler and AsyncScheduler adapter paths.
- A mocked EntityScheduler contract test simulates an already-retired entity by invoking the retirement callback and returning `null`; it verifies the pending action is not run and the handle becomes cancelled. This is not a substitute for real Folia entity-retirement acceptance.
- Async scheduler test asserts the work does not execute on the primary thread.
- Core tests cover task cancellation before adapter attachment, late attachment after completion, and run-after-cancel prevention.
- Paper 26.3 and Folia 26.3 console smoke verifies plugin startup, command, async config reload, clean shutdown.

### Remaining P2.6/P2.7 gaps

- Verify a live player command's final response on Folia and exercise entity scheduling after the player crosses region boundaries.
- Verify actual entity removal/retirement behavior on a real Folia runtime; the current MockBukkit test only simulates the EntityScheduler contract.
- Verify block-command response on the block's owning region.
- Verify retirement callback behavior on real Folia, including plugin shutdown racing with entity retirement.
- Capture and inspect Folia logs for thread-ownership/region violations during those cases.
- Only after these checks pass may the real plugin descriptor gain `folia-supported: true`.


### Remaining P2.6/P2.7 gaps

- [x] Live Folia harness verifies entity retirement callback and captured EntityScheduler continuity after `teleportAsync` moves the entity across a region boundary (CI #46266576646).
- [x] Verify a live player command's final response on Folia through EntityScheduler. Headless run on 2026-11-29:
  `/template reload` replied `Reloading configuration...` + `Configuration reloaded.` both before and after a
  cross-region teleport (x=1.5 to x=512.5); see [folia-acceptance.md](folia-acceptance.md#interactive-sender-context-evidence-2026-11-29).
- [x] Verify block-command response on the block's owning region through RegionScheduler — **N/A on Folia**: Folia disables
  command blocks by design ([FAQ](https://docs.papermc.io/folia/faq/), [#429](https://github.com/PaperMC/Folia/issues/429),
  [#473](https://github.com/PaperMC/Folia/issues/473)). Verified in this run: powered block with a valid command stays at
  `SuccessCount = 0` on Folia while the same fixture executes on Paper 26.3. The `BlockCommandSender` → `RegionScheduler`
  reply therefore only has Paper-side relevance.
- [x] Capture and inspect Folia logs for thread-ownership/region violations during the player sender case: zero matches for
  wrong-thread/region-violation patterns and zero plugin exceptions across the run.
- [ ] Only after these sender-context checks pass may the real plugin descriptor gain `folia-supported: true`.
