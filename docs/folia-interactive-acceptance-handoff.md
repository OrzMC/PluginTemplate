# Folia interactive acceptance handoff

## Purpose

Complete the remaining sender-context checks that cannot be exercised by the headless GitHub-hosted smoke runner. This handoff is intended for a local coding agent with access to a Minecraft client and a disposable Folia server.

## Current verified baseline

- Folia 26.3 STABLE build 29, Java 25.
- Live harness already verifies GlobalRegionScheduler, RegionScheduler, EntityScheduler, AsyncScheduler, entity retirement, and a captured EntityScheduler following an entity across an asynchronous cross-region teleport.
- CI run #46266576646 and CodeQL run #46266576654 passed.
- The template plugin JAR used for Folia testing receives `folia-supported: true` only in a disposable test copy. The repository descriptor and release artifact remain unchanged.

## Safety requirements

- Use a fresh disposable Folia 26.3 server directory outside any production server directory.
- Do not use the production OrzMC server, its world, plugins, configuration, backups, port, or data.
- Use a dedicated local port and a test world.
- Do not bypass the EULA. Stop if the isolated server does not have a reviewed `eula=true` acceptance.
- Do not modify the source JAR or commit a test-only metadata change.
- Keep logs and evidence free of private paths, usernames, tokens, and unrelated server information.

## Preparation

1. Read `AGENTS.md`, `docs/folia-compatibility-audit.md`, and `docs/folia-acceptance.md`.
2. Build the template and test harness:

   ```bash
   ./gradlew --no-daemon clean check build :plugin-paper:foliaAcceptanceJar
   ```

3. Run the automated isolated smoke (the runner creates a disposable server and a test-only copy of the template JAR):

   ```bash
   python3 scripts/smoke-folia.py \
     --plugin-jar plugin-paper/build/libs/OrzMCPluginTemplate-0.1.0-SNAPSHOT.jar \
     --harness-jar plugin-paper/build/libs/OrzMCPluginTemplate-0.1.0-SNAPSHOT-folia-acceptance.jar \
     --work-dir /tmp/plugin-template-folia-interactive
   ```

4. Confirm the report contains `folia_scheduler_harness: true`, `folia_test_metadata_injected: true`, clean shutdown and exit code 0. The runner leaves the disposable server directory and installed test plugins in the supplied work directory after stopping the automated smoke server.

## Restart the disposable server for interactive tests

1. Keep the work directory created by the successful smoke run; do not rerun the smoke script because it recreates that directory.
2. Edit `<work-dir>/server.properties` and set a dedicated local port (for example `server-port=25599`), `server-ip=127.0.0.1`, and `enable-command-block=true`. Keep `online-mode=false` and `max-players=1` for this disposable local-only test.
3. From the work directory, start the server interactively:

   ```bash
   java -Xms512M -Xmx1G -jar paper.jar --nogui
   ```

4. Wait for `FOLIA_ACCEPTANCE_PASS` from the test harness before proceeding. Connect the local Minecraft client to `127.0.0.1:25599`.

## Interactive player command test

1. Start a Minecraft client that can connect to the disposable server.
2. Join as an operator or grant `orzmc.template.admin.reload`.
3. Run `/template reload`.
4. Verify the player receives, in order:
   - `Reloading configuration...`
   - `Configuration reloaded.`
5. Walk or teleport the player between separated regions (for example, x=0 to x=512). Repeat `/template reload` before and after crossing.
6. Verify the final response still reaches the player, and inspect server logs for no thread-ownership or region violation.
7. Record the exact server build, player test steps, response evidence and log excerpt.

## Command-block sender test

1. In the disposable world, place a command block in a loaded chunk.
2. Configure it to execute `template reload` and power it.
3. Verify the command passes the reload permission check and its response is delivered from the command block's owning region without a thread-ownership exception.
4. Repeat in a different region.
5. Record command-block location (relative coordinates only), output/LastOutput evidence, and relevant logs.

If the platform does not expose a reliable command-block output channel, record the case as BLOCKED with the observed behavior; do not mark it passed based on the command executing alone.

## Final metadata gate

Only after player and command-block checks pass:

1. Add `folia-supported: true` to the real `plugin-paper/src/main/resources/plugin.yml` in a separate implementation PR.
2. Build the release candidate.
3. Run Paper 26.3 and Folia 26.3 smoke again.
4. Confirm the Folia report says `folia_test_metadata_injected: false`; this proves the actual release candidate loads without test-time descriptor modification.
5. Confirm identical plugin JAR SHA-256 across Paper and Folia test runs.
6. Update the acceptance record and only then mark Folia support complete.

## Headless recipe used on 2026-11-29 (player case done, command block blocked)

A real 26.3 client is not required for the *player* half any more. This is what was actually run; reuse it instead of
rediscovering the pitfalls.

1. Start the disposable server exactly as described above (Folia 26.3 build 29; `server-port=25599`,
   `server-ip=127.0.0.1`, `online-mode=false`, `enable-command-block=true`), keep it running, and drive the console through
   a FIFO (`mkfifo console_in; java … < console_in > console.log 2>&1 &`).
2. Install `ViaVersion` + `ViaBackwards` into `plugins/` (both publish `folia` builds on Modrinth) so an older protocol can
   bridge up to 26.3.
3. `npm i mineflayer` and connect with **protocol 1.19.4** (`version: '1.19.4'`, `auth: 'offline'`), then `op <name>` from
   the console. Bridged `1.21.9` / `1.21.4` / `26.1` clients are kicked with `multiplayer.disconnect.invalid_player_movement`
   within a second, and `1.20.6` eventually crashed on join with a `PartialReadError` (banner-pattern registry translation);
   `1.19.4` (and `1.16.5`) held sessions reliably.
4. Send `/template reload` from the bot, capture `message` events, `tp <name> 512 100 0` from the console, repeat, then scan
   the log for wrong-thread/region-violation patterns.

For block-state checks use the **player**, not the console: console `execute if block …` throws on Folia
(`Level.getCurrentWorldData()` NPE, global region). `execute if block` from the player works and was used to confirm
`piston[extended=true]`, `redstone_lamp[lit=true]` and the presence of the command-block chain.

## Command block: headless programming works, Folia execution does not

Forget the "needs a real client" conclusion — the bridged client can do it:

- **Read** block-entity data with the `query_block_nbt` packet (`bot._client.write('query_block_nbt', {transactionId, location})`,
  answer arrives as `nbt_query_response`). This replaces the removed `/data` command.
- **Write** the command with `bot.setCommandBlock(new Vec3(x, y, z), 'template reload', { mode: 2, trackOutput: true })`
  (`mode`: 0 = sequence, 1 = auto, 2 = redstone; the position must be a `vec3` instance). Read the NBT back to confirm
  `Command` was stored.
- `setblock … {…}` block-entity NBT is *not* applied on 26.3, so commands cannot program the block; the packet can.

What blocks the acceptance now is Folia itself: with `Command` set and `powered=1`, the block reports `SuccessCount=0` and
never runs on Folia 26.3 build 29, while the identical fixture on Paper 26.3 build 263 runs it (`SuccessCount=1`, output in
the console). Redstone works in the same chunk on Folia (`piston[extended=true]`). Next steps: power it from a player action
instead of a console `setblock` (the bot's block placement was rejected with `Server did not answer the placement`), and if
that still fails, treat it as a Folia 26.3 command-block issue and record it upstream.

## Evidence template

| Check | Result | Evidence |
|---|---|---|
| Folia 26.3 build / Java 25 | Pending | |
| Player `/template reload` response | Pending | |
| Player command after region crossing | Pending | |
| Command-block `template reload` response | Pending | |
| No thread-ownership/region violations | Pending | |
| Final JAR with real `folia-supported: true` | Pending | |
| Final smoke with `folia_test_metadata_injected: false` | Pending | |

After the interactive checks, stop the server normally from its console. Clean up only the disposable work directory created for this run.

Do not mark a row passed without observed evidence. If any step cannot be completed safely, stop and report the exact blocker.
