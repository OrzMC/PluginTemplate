package cn.orzmc.template.paper.scheduler;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import cn.orzmc.template.core.lifecycle.ModuleContext;
import cn.orzmc.template.core.lifecycle.ModuleManager;
import cn.orzmc.template.core.lifecycle.PluginModule;
import cn.orzmc.template.core.scheduler.TaskHandle;
import cn.orzmc.template.core.scheduler.TaskState;
import java.lang.reflect.Proxy;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.bukkit.Bukkit;
import org.bukkit.Location;
import org.bukkit.entity.Player;
import io.papermc.paper.threadedregions.scheduler.EntityScheduler;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockbukkit.mockbukkit.MockBukkit;
import org.mockbukkit.mockbukkit.ServerMock;
import org.mockbukkit.mockbukkit.plugin.PluginMock;

class PaperTaskSchedulerTest {
    private ServerMock server;
    private PluginMock plugin;
    private ModuleManager modules;
    private ModuleContext owner;
    private PaperTaskScheduler scheduler;

    @BeforeEach
    void setUp() {
        server = MockBukkit.mock();
        plugin = MockBukkit.createMockPlugin("TemplateSchedulerTest");
        AtomicReference<ModuleContext> captured = new AtomicReference<>();
        modules = new ModuleManager(List.of(new PluginModule() {
            @Override
            public void start(ModuleContext context) {
                captured.set(context);
            }

            @Override
            public void stop() {
                // The module scope owns all scheduler handles.
            }
        }));
        modules.start();
        owner = captured.get();
        assertNotNull(owner);
        scheduler = new PaperTaskScheduler(plugin);
    }

    @AfterEach
    void tearDown() {
        modules.stop();
        MockBukkit.unmock();
    }

    @Test
    void globalSchedulerRunsOnNextTickAndCompletesManagedHandle() {
        AtomicInteger calls = new AtomicInteger();

        TaskHandle task = scheduler.executeGlobal(owner, calls::incrementAndGet);

        assertEquals(TaskState.SCHEDULED, task.state());
        server.getScheduler().performOneTick();

        assertEquals(1, calls.get());
        assertEquals(TaskState.COMPLETED, task.state());
    }

    @Test
    void regionSchedulerRunsAtTargetLocationAndCompletesManagedHandle() {
        AtomicInteger calls = new AtomicInteger();
        Location target = new Location(server.addSimpleWorld("scheduler-region"), 4, 64, 4);

        TaskHandle task = scheduler.executeRegion(owner, target, calls::incrementAndGet);
        server.getScheduler().performOneTick();

        assertEquals(1, calls.get());
        assertEquals(TaskState.COMPLETED, task.state());
    }

    @Test
    void entitySchedulerRunsForEntityAndCompletesManagedHandle() {
        Player player = server.addPlayer("scheduler-entity");
        AtomicInteger calls = new AtomicInteger();
        AtomicInteger retired = new AtomicInteger();

        TaskHandle task = scheduler.executeEntity(owner, player, calls::incrementAndGet, retired::incrementAndGet);
        server.getScheduler().performOneTick();

        assertEquals(1, calls.get());
        assertEquals(0, retired.get());
        assertEquals(TaskState.COMPLETED, task.state());
    }

    @Test
    void entityRetirementCancelsPendingWorkAndRunsRetiredCallback() {
        AtomicInteger calls = new AtomicInteger();
        AtomicInteger retired = new AtomicInteger();
        EntityScheduler alreadyRetired = (EntityScheduler) Proxy.newProxyInstance(
                EntityScheduler.class.getClassLoader(),
                new Class<?>[] {EntityScheduler.class},
                (proxy, method, arguments) -> {
                    if (method.getName().equals("run")) {
                        ((Runnable) arguments[2]).run();
                        return null;
                    }
                    return null;
                });

        TaskHandle task = scheduler.executeEntity(
                owner, alreadyRetired, calls::incrementAndGet, retired::incrementAndGet);

        assertEquals(0, calls.get());
        assertEquals(1, retired.get());
        assertEquals(TaskState.CANCELLED, task.state());
    }

    @Test
    void asyncSchedulerDoesNotRunWorkOnPrimaryThread() {
        AtomicBoolean ranOnPrimaryThread = new AtomicBoolean(true);

        TaskHandle task = scheduler.executeAsync(owner,
                () -> ranOnPrimaryThread.set(Bukkit.isPrimaryThread()));
        server.getScheduler().waitAsyncTasksFinished();

        assertEquals(false, ranOnPrimaryThread.get());
        assertEquals(TaskState.COMPLETED, task.state());
    }

    @Test
    void asyncSchedulerRunsWorkAndCompletesManagedHandle() {
        AtomicInteger calls = new AtomicInteger();

        TaskHandle task = scheduler.executeAsync(owner, calls::incrementAndGet);
        server.getScheduler().waitAsyncTasksFinished();

        assertEquals(1, calls.get());
        assertEquals(TaskState.COMPLETED, task.state());
    }
}
