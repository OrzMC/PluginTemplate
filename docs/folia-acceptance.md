# Folia 26.3 runtime acceptance

## Purpose

Verify the same PluginTemplate code on an isolated Folia 26.3 server without prematurely claiming Folia support.

## CI smoke behavior

`scripts/smoke-folia.py` reuses the Paper smoke harness and resolves the latest STABLE Folia 26.3 build through the official PaperMC Fill API v3. It verifies the server download SHA-256 and uses JDK 25.

Until the release metadata gate is approved, the runner adds `folia-supported: true` only to a disposable copy of the plugin JAR used by the Folia smoke process. The original build artifact is not modified. Evidence records whether the test-only metadata was injected. This allows runtime code to be exercised before the project makes the compatibility declaration.

After the implementation and acceptance matrix pass, add the metadata to the actual plugin descriptor and rerun the Folia smoke. The final release gate must report `folia_test_metadata_injected: false`, proving that the exact release candidate loaded without test-time metadata modification.

## Automated smoke

Run only after the maintainer has accepted the Minecraft EULA and the repository variable `MINECRAFT_EULA_ACCEPTED=true` is present:

```bash
python3 scripts/smoke-folia.py \
  --plugin-jar plugin-paper/build/libs/OrzMCPluginTemplate-0.1.0-SNAPSHOT.jar \
  --work-dir /tmp/plugin-template-folia-smoke
```

The script creates a disposable server directory, downloads and verifies the latest STABLE Folia 26.3 build, starts the server, verifies plugin enablement, executes `/template` and `/template reload` from console, and checks clean shutdown and process exit. It never uses an existing server directory.

## Additional runtime acceptance

The automated console smoke does not replace the full scheduler matrix. A separate disposable Folia 26.3 runtime must verify:

- Player command execution and player reply are routed through the player's entity scheduler.
- Block command sender replies are routed through the location's region scheduler.
- Console replies use the global scheduler.
- Global, region, entity and async one-shot tasks execute in the intended context.
- Entity retirement cancels pending work and invokes the retirement callback without touching the retired entity.
- Module shutdown cancels pending owned tasks.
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

This is the initial server smoke only. It does not complete the player EntityScheduler, RegionScheduler, cross-region movement, entity-retirement, or full Folia thread-safety matrix. The real plugin descriptor must remain without `folia-supported: true` until those gates pass.
