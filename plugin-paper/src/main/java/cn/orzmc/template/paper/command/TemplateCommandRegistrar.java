package cn.orzmc.template.paper.command;

import cn.orzmc.template.core.config.ConfigLoadResult;
import cn.orzmc.template.core.config.ConfigService;
import cn.orzmc.template.core.lifecycle.ModuleContext;
import cn.orzmc.template.paper.scheduler.PaperTaskScheduler;
import io.papermc.paper.command.brigadier.Commands;
import io.papermc.paper.plugin.lifecycle.event.types.LifecycleEvents;
import io.papermc.paper.threadedregions.scheduler.EntityScheduler;
import java.io.IOException;
import java.util.logging.Level;
import net.kyori.adventure.text.Component;
import org.bukkit.Location;
import org.bukkit.command.BlockCommandSender;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Entity;
import org.bukkit.plugin.java.JavaPlugin;

/** Registers commands through the Paper Lifecycle API with region-safe callback handling. */
public final class TemplateCommandRegistrar {
    private final JavaPlugin plugin;
    private final ConfigService config;
    private final PaperTaskScheduler scheduler;
    private final ModuleContext owner;

    public TemplateCommandRegistrar(
            JavaPlugin plugin, ConfigService config, PaperTaskScheduler scheduler, ModuleContext owner) {
        this.plugin = plugin;
        this.config = config;
        this.scheduler = scheduler;
        this.owner = owner;
    }

    public void register() {
        plugin.getLifecycleManager().registerEventHandler(LifecycleEvents.COMMANDS,
                event -> event.registrar().register(Commands.literal("template")
                        .executes(context -> {
                            CommandSender sender = context.getSource().getSender();
                            if (!config.current().enabled()) {
                                sender.sendMessage(Component.text("Plugin is disabled by configuration."));
                                return 0;
                            }
                            sender.sendMessage(Component.text(config.current().message()));
                            return 1;
                        })
                        .then(Commands.literal("reload")
                                .requires(source -> source.getSender().hasPermission(PermissionNodes.CONFIG_RELOAD))
                                .executes(context -> reload(context.getSource().getSender())))
                        .build()));
    }

    private int reload(CommandSender sender) {
        // Capture the entity scheduler while still in the sender's valid region context.
        EntityScheduler entityScheduler = sender instanceof Entity entity ? entity.getScheduler() : null;
        Location blockLocation = sender instanceof BlockCommandSender blockSender
                ? blockSender.getBlock().getLocation()
                : null;
        sender.sendMessage(Component.text("Reloading configuration..."));

        scheduler.executeAsync(owner, () -> {
            String response;
            try {
                ConfigLoadResult result = config.reload();
                result.warnings().forEach(plugin.getLogger()::warning);
                response = "Configuration reloaded.";
            } catch (IOException | RuntimeException exception) {
                plugin.getLogger().log(Level.WARNING,
                        "Configuration reload rejected; active settings unchanged.", exception);
                response = "Configuration reload failed; previous settings remain active.";
            }

            String finalResponse = response;
            Runnable sendResponse = () -> sender.sendMessage(Component.text(finalResponse));
            if (entityScheduler != null) {
                scheduler.executeEntity(owner, entityScheduler, sendResponse, () -> { });
            } else if (blockLocation != null) {
                scheduler.executeRegion(owner, blockLocation, sendResponse);
            } else {
                scheduler.executeGlobal(owner, sendResponse);
            }
        });
        return 1;
    }
}
