# Folia 26.3 runtime acceptance

## Purpose

Verify the same PluginTemplate code on an isolated Folia 26.3 server without prematurely claiming Folia support.

## CI smoke behavior

`scripts/smoke-folia.py` reuses the Paper smoke harness and resolves the latest STABLE Folia 26.3 build through the official PaperMC Fill API v3. It verifies the server download SHA-256 and uses JDK 25. The workflow also installs a separate, disposable `OrzMCPluginTemplate-folia-acceptance.jar` harness plugin. It depends on the template plugin and exercises the actual `PaperTaskScheduler` adapter against a live server.

Until the release metadata gate is approved, the runner adds `folia-supported: true` only to a disposable copy of the plugin JAR used by the Folia smoke process. The original build artifact is not modified. Evidence records whether the test-only metadata was injected. This allows runtime code to be exercised before the project makes the compatibility declaration.

After the implementation and acceptance matrix pass, add the metadata to the actual plugin descriptor and rerun the Folia smoke. The final release gate must report `folia_test_metadata_injected: false`, proving that the exact release candidate loaded without test-time metadata modification.

## Automated smoke

Run only after the maintainer has accepted the Minecraft EULA and the repository variable `MINECRAFT_EULA_ACCEPTED=true` is present:

```bash
python3 scripts/smoke-folia.py \
  --plugin-jar plugin-paper/build/libs/OrzMCPluginTemplate-0.1.0-SNAPSHOT.jar \
  --harness-jar plugin-paper/build/libs/OrzMCPluginTemplate-folia-acceptance.jar \
  --work-dir /tmp/plugin-template-folia-smoke
```

The script creates a disposable server directory, downloads and verifies the latest STABLE Folia 26.3 build, starts the server, verifies plugin enablement, executes `/template` and `/template reload` from console, and checks clean shutdown and process exit. It never uses an existing server directory.

## Additional runtime acceptance

The live scheduler harness verifies GlobalRegionScheduler, RegionScheduler (including a region-owned block read), EntityScheduler for a live ArmorStand, AsyncScheduler, the entity-retirement callback after removing a scheduled entity, and EntityScheduler continuity after an asynchronous cross-region teleport. The smoke runner waits for `FOLIA_ACCEPTANCE_PASS` before shutting down. The harness JAR is a test-only artifact and is never included in the production template JAR.

The automated smoke still does not replace the full sender/context matrix. A separate disposable Folia 26.3 runtime must verify:

- Player command execution and player reply are routed through the player's entity scheduler.
- Block command sender replies are routed through the location's region scheduler.
- Console replies use the global scheduler.
- Cross-region entity movement still keeps entity-scheduled work attached to the entity.
- Module shutdown cancels pending owned tasks; the entity-retirement callback never touches the retired entity.
- Configuration reload does not perform filesystem I/O on a region/global tick thread.
- No thread-ownership exceptions occur when test players operate in separate regions.
- Plugin disable and server shutdown complete normally.

Record exact Folia build, Java vendor/version, OS, artifact SHA-256, smoke report, relevant logs, and each matrix result. Do not mark any unobserved case passed.

## Safety

- Never use the production OrzMC server, worlds, plugins, configuration, backups or data.
- Use a clean disposable server directory and a dedicated local port.
- Do not bypass the EULA authorization guard.
- Do not add `folia-supported: true` to the real release artifact until all implementation and runtime gates pass.


## Recorded CI smoke evidence

- Workflow: [CI run #46263737110](https://github.com/OrzMC/PluginTemplate/actions/runs/46263737110)
- CodeQL: [run #46263737149](https://github.com/OrzMC/PluginTemplate/actions/runs/46263737149) — success
- Folia server: 26.3, STABLE build 29 (resolved from official Fill API metadata); Java 25.
- Test artifact: disposable copy of the built plugin JAR with `folia-supported: true` injected into its `plugin.yml`; the original build artifact remained unchanged. The smoke report recorded `folia_test_metadata_injected: true`.
- Observed checks: help probe, plugin enabled, `/template`, `/template reload`, clean shutdown; process exit code 0.
- Paper in the same CI run: Paper 26.3 STABLE build 263; same command/reload/shutdown checks passed; process exit code 0.

This paragraph records the initial console-only smoke run. Subsequent live scheduler harness evidence below now covers global/region/entity/async scheduling, entity retirement and cross-region EntityScheduler continuity. Player/command-block sender-context checks and final real-descriptor validation remain open.


## Live scheduler harness evidence

- CI: [run #46265876133](https://github.com/OrzMC/PluginTemplate/actions/runs/46265876133) — build, Paper smoke and Folia smoke all passed.
- CodeQL: [run #46265876140](https://github.com/OrzMC/PluginTemplate/actions/runs/46265876140) — success.
- Server: Folia 26.3 STABLE build 29; Temurin Java 25.0.5.1.
- Harness: `OrzMCPluginTemplate-0.1.0-SNAPSHOT-folia-acceptance.jar`, SHA-256 `0c9bc1ac053e5504a5df210e57127785a005801cf3dc6de381824fe9e697fc03`.
- Harness assertions: GlobalRegionScheduler callback, RegionScheduler callback with a region-owned block read, live ArmorStand EntityScheduler callback, AsyncScheduler callback, and real entity removal triggering the retirement callback. The runner observed `FOLIA_ACCEPTANCE_PASS` and reported `folia_scheduler_harness: true`.
- Template test artifact: `folia_test_metadata_injected: true`; the production artifact remains unchanged and the actual plugin descriptor still does not declare Folia support.
- Shutdown: clean server shutdown and process exit code 0.

Remaining live acceptance gaps are sender-specific: a player command's response through EntityScheduler and a command-block sender's response through RegionScheduler. The player case is now covered by the headless run below; the command-block case is blocked by the 26.3 command surface (see "Interactive sender-context evidence").


## Cross-region scheduler evidence (latest)

- CI: [run #46266576646](https://github.com/OrzMC/PluginTemplate/actions/runs/46266576646) — success.
- CodeQL: [run #46266576654](https://github.com/OrzMC/PluginTemplate/actions/runs/46266576654) — success; build includes the separate Folia harness source set.
- Folia 26.3 STABLE build 29, Temurin Java 25.0.5.1.
- The harness captures the entity's scheduler before calling `teleportAsync` to x=512, waits for teleport completion, then schedules work through the captured EntityScheduler. The callback verifies the entity is at the destination before emitting `FOLIA_CROSS_REGION_ENTITY_PASS`.
- The overall `FOLIA_ACCEPTANCE_PASS` barrier is not emitted until the cross-region callback, entity retirement callback, global, region and async checks all complete.
- The Folia smoke runner reports `folia_scheduler_harness: true`, clean shutdown and process exit code 0.

Still pending: command-block sender reply, and final validation with the real plugin descriptor declaring Folia support.


## Interactive sender-context evidence (2026-11-29)

Executed locally against a disposable Folia server created by `scripts/smoke-folia.py` (Folia 26.3 STABLE build 29,
Temurin 25.0.5.1), with `ViaVersion 5.12.3` + `ViaBackwards 5.12.3` installed so a headless
[mineflayer](https://github.com/PrismarineJS/mineflayer) client can bridge down to a version the bot library supports.
The client connected as an offline operator (`AcceptanceBot`, level 4) on `127.0.0.1:25599` with `online-mode=false`.

### Player command reply — PASS

Transcript (client-side, complete):

    spawn  pos=(1.5, 79, -13.5)
    /template reload                      -> "Reloading configuration..."
                                          -> "Configuration reloaded."
    console: tp AcceptanceBot 512 100 0   ->  cross-region move (Folia reassigns the region thread)
    pos    = (512.5, 48.3, 0.5)
    /template reload                      -> "Reloading configuration..."
                                          -> "Configuration reloaded."

The second sequence is the case the automated harness could not cover: the reply is produced on the async config
thread and re-enters the *player's* EntityScheduler after the player has been moved to a different region.
Whole-log scan for `called from wrong thread`, `thread-ownership`, region violations, `IllegalStateException`,
`not owned by current thread`, and any exception mentioning `cn.orzmc`: **0 matches**. Server shut down cleanly.

### Command-block reply — tooling solved, Folia execution blocked

The "no GUI client needed" path was found and is reproducible:

- Reading block-entity data works through the client `query_block_nbt` packet (mineflayer emits `nbt_query_response`), so
  the removal of `/data` does not block inspection.
- Writing the command works through `bot.setCommandBlock(pos, command, { mode: 2 })`, the same packet the vanilla GUI sends.
  Verified by reading back `Command = "say …"` from the block.
- `setblock … {…}` block-entity NBT is **not** applied on 26.3 (a chest placed with `Items:[…]` reads empty; the command block
  keeps `Command: ""`), so commands cannot be used to program the block.

Same fixture on both platforms, powered by a redstone block in the same chunk (redstone verified via `piston[extended=true]`):

| Platform | `Command` set | `powered` | `SuccessCount` | Observed output |
|---|---|---|---|---|
| Paper 26.3 build 263 | yes | 1 | **1** | `[Not Secure] [@] PAPER_CB_OK` in the console |
| Folia 26.3 build 29 | yes | 1 | **0** | nothing |

So the remaining gap is **not** client tooling: on Folia 26.3 build 29 a powered command block with a valid command does not
execute, while the identical fixture executes on Paper 26.3 from the same script. Powering it from a player instead of the
console was attempted (bot places a redstone block) but the server rejected the placement (`Server did not answer the
placement`), so that variant is still unproven.

Recorded as BLOCKED for the plugin's block-sender reply: the block never runs on Folia, therefore the plugin's
`BlockCommandSender` → `RegionScheduler` reply path cannot be observed. Next step is to find out why Folia skips the powered
block (region/redstone context, or a Folia 26.3 issue) and re-run this table.

### Client-version note for future runs

Bridged client versions `1.21.9`, `1.21.4` and `26.1` are kicked within ~1 s with
`multiplayer.disconnect.invalid_player_movement`. `1.20.6` worked for a while but later crashed the client on join with a
`PartialReadError` (banner-pattern registry translation), so **`1.19.4` is the reliable choice** for these runs.
Console-issued `execute if block …` throws on Folia (`getCurrentWorldData()` NPE, global region) — run block checks from the
player instead.

For manual or GUI-driven completion of the remaining item, follow the [interactive acceptance handoff](folia-interactive-acceptance-handoff.md).
