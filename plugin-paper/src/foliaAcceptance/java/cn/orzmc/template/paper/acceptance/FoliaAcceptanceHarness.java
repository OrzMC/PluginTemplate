package cn.orzmc.template.paper.acceptance;

import cn.orzmc.template.core.lifecycle.ModuleContext;
import cn.orzmc.template.core.lifecycle.ModuleManager;
import cn.orzmc.template.core.lifecycle.PluginModule;
import cn.orzmc.template.paper.TemplatePlugin;
import cn.orzmc.template.paper.scheduler.PaperTaskScheduler;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.bukkit.Location;
import org.bukkit.World;
import org.bukkit.entity.ArmorStand;
import io.papermc.paper.threadedregions.scheduler.EntityScheduler;
import org.bukkit.plugin.Plugin;
import org.bukkit.plugin.java.JavaPlugin;

/**
 * Disposable integration harness. This plugin is built separately and is never included in the
 * production template JAR. It exercises the actual PaperTaskScheduler adapter on a live server.
 */
public final class FoliaAcceptanceHarness extends JavaPlugin {
    private ModuleManager modules;

    @Override
    public void onEnable() {
        Plugin dependency = getServer().getPluginManager().getPlugin("OrzMCPluginTemplate");
        if (!(dependency instanceof TemplatePlugin templatePlugin)) {
            throw new IllegalStateException("OrzMCPluginTemplate dependency is missing or has the wrong type.");
        }

        AtomicReference<ModuleContext> captured = new AtomicReference<>();
        modules = new ModuleManager(List.of(new PluginModule() {
            @Override
            public void start(ModuleContext context) {
                captured.set(context);
            }

            @Override
            public void stop() {
                // ModuleManager closes the resource scope after this callback.
            }
        }));
        modules.start();

        ModuleContext owner = captured.get();
        if (owner == null) {
            throw new IllegalStateException("Harness module context was not initialized.");
        }

        PaperTaskScheduler scheduler = new PaperTaskScheduler(templatePlugin);
        World world = getServer().getWorlds().stream().findFirst()
                .orElseThrow(() -> new IllegalStateException("No world is loaded."));
        Location target = new Location(world, 0, 80, 0);
        AtomicInteger completed = new AtomicInteger();
        int expected = 6;
        Runnable markPassed = () -> {
            int count = completed.incrementAndGet();
            getLogger().info("Folia scheduler checks completed: " + count + "/" + expected);
            if (count == expected) {
                getLogger().info("FOLIA_ACCEPTANCE_PASS");
            }
        };

        scheduler.executeGlobal(owner, () -> {
            getLogger().info("FOLIA_GLOBAL_PASS");
            markPassed.run();
        });

        scheduler.executeAsync(owner, () -> {
            getLogger().info("FOLIA_ASYNC_PASS");
            markPassed.run();
        });

        scheduler.executeRegion(owner, target, () -> {
            // This world/block read is intentionally inside the owning region callback.
            world.getBlockAt(target).getType();
            getLogger().info("FOLIA_REGION_PASS");
            markPassed.run();

            ArmorStand activeEntity = world.spawn(target, ArmorStand.class);
            scheduler.executeEntity(owner, activeEntity, () -> {
                // Entity state is accessed only from its entity scheduler.
                activeEntity.getLocation();
                getLogger().info("FOLIA_ENTITY_PASS");
                activeEntity.remove();
                markPassed.run();
            }, () -> getLogger().severe("Active entity retired before its scheduled action ran."));

            ArmorStand movingEntity = world.spawn(target, ArmorStand.class);
            EntityScheduler movingEntityScheduler = movingEntity.getScheduler();
            Location destination = new Location(world, 512, 80, 0);
            movingEntity.teleportAsync(destination).whenComplete((teleported, failure) -> {
                if (failure != null || !Boolean.TRUE.equals(teleported)) {
                    getLogger().severe("Cross-region entity teleport failed: " + failure);
                    return;
                }
                scheduler.executeEntity(owner, movingEntityScheduler, () -> {
                    Location actual = movingEntity.getLocation();
                    if (Math.abs(actual.getX() - destination.getX()) > 1.0) {
                        getLogger().severe("Entity scheduler did not follow the entity to its destination region.");
                        return;
                    }
                    getLogger().info("FOLIA_CROSS_REGION_ENTITY_PASS");
                    movingEntity.remove();
                    markPassed.run();
                }, () -> getLogger().severe("Moving entity retired before its entity-scheduled action ran."));
            });

            ArmorStand retiringEntity = world.spawn(target, ArmorStand.class);
            scheduler.executeEntity(owner, retiringEntity,
                    () -> getLogger().severe("Retired entity action unexpectedly ran."),
                    () -> {
                        // Retirement callback deliberately does not access the retired entity.
                        getLogger().info("FOLIA_ENTITY_RETIREMENT_PASS");
                        markPassed.run();
                    });
            retiringEntity.remove();
        });

        getLogger().info("FOLIA_ACCEPTANCE_STARTED");
    }

    @Override
    public void onDisable() {
        if (modules == null) return;
        modules.stop();
    }
}
