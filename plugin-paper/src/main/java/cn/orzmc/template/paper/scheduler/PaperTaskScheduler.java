package cn.orzmc.template.paper.scheduler;

import cn.orzmc.template.core.lifecycle.ModuleContext;
import cn.orzmc.template.core.scheduler.ManagedTaskHandle;
import cn.orzmc.template.core.scheduler.TaskHandle;
import io.papermc.paper.threadedregions.scheduler.ScheduledTask;
import java.util.Objects;
import java.util.function.Function;
import org.bukkit.Location;
import org.bukkit.entity.Entity;
import io.papermc.paper.threadedregions.scheduler.EntityScheduler;
import org.bukkit.plugin.java.JavaPlugin;

/**
 * Paper/Folia-compatible one-shot scheduler adapter.
 *
 * <p>All four methods use the region-aware scheduler family available on both Paper and Folia.
 * Global work must not access region-owned state; region work must use its target location;
 * entity work must use the entity scheduler; async work must not access Bukkit/Paper state.</p>
 */
public final class PaperTaskScheduler {
    private final JavaPlugin plugin;

    public PaperTaskScheduler(JavaPlugin plugin) {
        this.plugin = Objects.requireNonNull(plugin, "plugin");
    }

    /** Schedules server-wide coordination on the global region. */
    public TaskHandle executeGlobal(ModuleContext owner, Runnable action) {
        Objects.requireNonNull(action, "action");
        return schedule(owner, handle ->
                plugin.getServer().getGlobalRegionScheduler().run(plugin, ignored -> handle.run(action)));
    }

    /** Schedules world/block/chunk work on the region that owns the supplied location. */
    public TaskHandle executeRegion(ModuleContext owner, Location location, Runnable action) {
        Objects.requireNonNull(location, "location");
        Objects.requireNonNull(action, "action");
        return schedule(owner, handle ->
                plugin.getServer().getRegionScheduler().run(plugin, location, ignored -> handle.run(action)));
    }

    /**
     * Schedules work on the region currently owning the entity. The scheduler follows the entity
     * when it moves between regions. The retired callback must not access the retired entity.
     */
    public TaskHandle executeEntity(
            ModuleContext owner, Entity entity, Runnable action, Runnable retired) {
        Objects.requireNonNull(entity, "entity");
        return executeEntity(owner, entity.getScheduler(), action, retired);
    }

    /** Variant for callbacks that captured the entity scheduler before moving to async work. */
    public TaskHandle executeEntity(
            ModuleContext owner, EntityScheduler entityScheduler, Runnable action, Runnable retired) {
        Objects.requireNonNull(entityScheduler, "entityScheduler");
        Objects.requireNonNull(action, "action");
        Objects.requireNonNull(retired, "retired");
        ManagedTaskHandle handle = register(owner);
        try {
            ScheduledTask task = entityScheduler.run(
                    plugin,
                    ignored -> handle.run(action),
                    () -> {
                        handle.cancel();
                        retired.run();
                    });
            if (task == null) {
                // EntityScheduler returns null when the entity is already retired.
                handle.cancel();
            } else {
                handle.attachCancellation(task::cancel);
            }
            return handle;
        } catch (RuntimeException | Error failure) {
            handle.cancel();
            throw failure;
        }
    }

    /** Schedules file/network I/O or pure computation off the tick threads. */
    public TaskHandle executeAsync(ModuleContext owner, Runnable action) {
        Objects.requireNonNull(action, "action");
        return schedule(owner, handle ->
                plugin.getServer().getAsyncScheduler().runNow(plugin, ignored -> handle.run(action)));
    }

    private TaskHandle schedule(ModuleContext owner, Function<ManagedTaskHandle, ScheduledTask> submit) {
        ManagedTaskHandle handle = register(owner);
        try {
            ScheduledTask task = submit.apply(handle);
            handle.attachCancellation(task::cancel);
            return handle;
        } catch (RuntimeException | Error failure) {
            handle.cancel();
            throw failure;
        }
    }

    private ManagedTaskHandle register(ModuleContext owner) {
        Objects.requireNonNull(owner, "owner");
        return owner.resources().register(new ManagedTaskHandle());
    }
}
