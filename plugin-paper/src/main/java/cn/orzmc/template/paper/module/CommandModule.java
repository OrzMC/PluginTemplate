package cn.orzmc.template.paper.module;

import cn.orzmc.template.core.config.ConfigService;
import cn.orzmc.template.core.lifecycle.ModuleContext;
import cn.orzmc.template.core.lifecycle.PluginModule;
import cn.orzmc.template.paper.command.TemplateCommandRegistrar;
import cn.orzmc.template.paper.scheduler.PaperTaskScheduler;
import org.bukkit.plugin.java.JavaPlugin;

/** Owns command registration and the lifecycle scope for command-triggered background work. */
public final class CommandModule implements PluginModule {
    private final JavaPlugin plugin;
    private final ConfigService config;
    private final PaperTaskScheduler scheduler;

    public CommandModule(JavaPlugin plugin, ConfigService config, PaperTaskScheduler scheduler) {
        this.plugin = plugin;
        this.config = config;
        this.scheduler = scheduler;
    }

    @Override
    public void start(ModuleContext context) {
        new TemplateCommandRegistrar(plugin, config, scheduler, context).register();
    }

    @Override
    public void stop() {
        // The ModuleManager closes this module's ResourceScope after stop().
    }
}
