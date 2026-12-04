package dev.orogeny;

import com.mojang.logging.LogUtils;
import com.mojang.serialization.MapCodec;
import dev.orogeny.worldgen.ColumnCache;
import dev.orogeny.worldgen.ConfigNoise;
import dev.orogeny.worldgen.ConfigValue;
import dev.orogeny.worldgen.Erosion;
import dev.orogeny.worldgen.Shared;
import dev.orogeny.worldgen.SlopeCondition;
import dev.orogeny.worldgen.StrataRule;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.packs.PackType;
import net.minecraft.server.packs.repository.Pack;
import net.minecraft.server.packs.repository.PackSource;
import net.minecraft.world.level.levelgen.DensityFunction;
import net.minecraft.world.level.levelgen.SurfaceRules;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.ModContainer;
import net.neoforged.fml.common.Mod;
import net.neoforged.fml.config.ModConfig;
import net.neoforged.neoforge.event.AddPackFindersEvent;
import net.neoforged.neoforge.registries.DeferredRegister;
import org.slf4j.Logger;

@Mod(Orogeny.ID)
public final class Orogeny {
    public static final String ID = "orogeny";
    public static final Logger LOG = LogUtils.getLogger();

    private static final DeferredRegister<MapCodec<? extends DensityFunction>> DENSITY_FUNCTIONS =
            DeferredRegister.create(Registries.DENSITY_FUNCTION_TYPE, ID);
    private static final DeferredRegister<MapCodec<? extends SurfaceRules.ConditionSource>> SURFACE_CONDITIONS =
            DeferredRegister.create(Registries.MATERIAL_CONDITION, ID);
    private static final DeferredRegister<MapCodec<? extends SurfaceRules.RuleSource>> SURFACE_RULES =
            DeferredRegister.create(Registries.MATERIAL_RULE, ID);

    static {
        DENSITY_FUNCTIONS.register("config_value", () -> ConfigValue.MAP_CODEC);
        DENSITY_FUNCTIONS.register("config_noise", () -> ConfigNoise.MAP_CODEC);
        DENSITY_FUNCTIONS.register("erosion", () -> Erosion.MAP_CODEC);
        DENSITY_FUNCTIONS.register("column_cache", () -> ColumnCache.MAP_CODEC);
        DENSITY_FUNCTIONS.register("shared", () -> Shared.MAP_CODEC);
        SURFACE_CONDITIONS.register("slope", () -> SlopeCondition.MAP_CODEC);
        SURFACE_RULES.register("strata", () -> StrataRule.MAP_CODEC);
    }

    public Orogeny(IEventBus bus, ModContainer container) {
        container.registerConfig(ModConfig.Type.COMMON, OrogenyConfig.SPEC);
        DENSITY_FUNCTIONS.register(bus);
        SURFACE_CONDITIONS.register(bus);
        SURFACE_RULES.register(bus);
        bus.addListener(Orogeny::addPacks);
    }

    /**
     * The world presets live in small built-in packs, one per height: "preset_H" defines the Orogeny world type with
     * height H and "replace_H" also points the Default world type at it. Only the pair matching the config is turned
     * on, and a world keeps its height afterwards because it stores which dimension type and noise settings it uses.
     */
    private static void addPacks(AddPackFindersEvent event) {
        if (event.getPackType() != PackType.SERVER_DATA) return;
        int height = OrogenyConfig.worldHeight();
        event.addPackFinders(ResourceLocation.fromNamespaceAndPath(ID, "resourcepacks/preset_" + height),
                PackType.SERVER_DATA, Component.literal("Orogeny world type (" + height + ")"),
                PackSource.BUILT_IN, true, Pack.Position.TOP);
        if (OrogenyConfig.replaceOverworld()) {
            event.addPackFinders(ResourceLocation.fromNamespaceAndPath(ID, "resourcepacks/replace_" + height),
                    PackType.SERVER_DATA, Component.literal("Orogeny as the default world type"),
                    PackSource.BUILT_IN, true, Pack.Position.TOP);
        }
        LOG.info("Orogeny: new worlds use height {} (from y=-64), default world type {}", height,
                OrogenyConfig.replaceOverworld() ? "replaced" : "kept vanilla");
    }
}
