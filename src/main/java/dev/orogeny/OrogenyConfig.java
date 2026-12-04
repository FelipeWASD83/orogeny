package dev.orogeny;

import net.neoforged.neoforge.common.ModConfigSpec;

import java.util.List;

/**
 * config/orogeny-common.toml. Read when a world is created or loaded: the height is fixed per world at creation
 * (the world remembers which height variant it uses), the two terrain values apply to every chunk generated from then on.
 */
public final class OrogenyConfig {
    /** Heights offered, counted from y = -64. Each one has its own dimension type and noise settings in the data. */
    public static final List<Integer> HEIGHTS = List.of(384, 512, 640, 768);

    public static final ModConfigSpec SPEC;
    public static final ModConfigSpec.BooleanValue REPLACE_OVERWORLD;
    public static final ModConfigSpec.IntValue WORLD_HEIGHT;
    public static final ModConfigSpec.DoubleValue MOUNTAIN_SCALE;
    public static final ModConfigSpec.DoubleValue RANGE_FREQUENCY;

    static {
        ModConfigSpec.Builder b = new ModConfigSpec.Builder();
        b.push("world");
        REPLACE_OVERWORLD = b
                .comment("true: the \"Default\" world type becomes Orogeny (the vanilla one disappears from new worlds).",
                        "false: Default stays vanilla and Orogeny is chosen in World Type when creating the world.",
                        "Existing worlds keep the generator they were created with either way. Restart needed.")
                .define("replaceOverworld", true);
        WORLD_HEIGHT = b
                .comment("Total build height of new Orogeny worlds, from y = -64: 384 (vanilla, top at 319), 512 (447),",
                        "640 (575) or 768 (703). Mountains are scaled to fit. Only affects worlds created after the change.")
                .defineInRange("worldHeight", 640, 384, 768);
        b.pop();
        b.push("terrain");
        MOUNTAIN_SCALE = b
                .comment("Multiplies how tall mountains rise above the land around them (0.5 to 1.5). Changing it on an",
                        "existing world leaves a step where new chunks meet old ones.")
                .defineInRange("mountainScale", 1.0, 0.5, 1.5);
        RANGE_FREQUENCY = b
                .comment("How often mountain ranges appear (0.5 = half as many, 2.0 = twice as many). Same caveat as above.")
                .defineInRange("rangeFrequency", 1.0, 0.5, 2.0);
        b.pop();
        SPEC = b.build();
    }

    private OrogenyConfig() {
    }

    /** The configured height snapped to the closest variant that exists in the data. */
    public static int worldHeight() {
        int wanted = SPEC.isLoaded() ? WORLD_HEIGHT.get() : 640;
        int best = HEIGHTS.getFirst();
        for (int h : HEIGHTS) {
            if (Math.abs(h - wanted) < Math.abs(best - wanted)) best = h;
        }
        return best;
    }

    public static boolean replaceOverworld() {
        return !SPEC.isLoaded() || REPLACE_OVERWORLD.get();
    }

    /** Values the density functions read through {@code orogeny:config_value}. */
    public static double value(String key) {
        boolean loaded = SPEC.isLoaded();
        return switch (key) {
            case "mountain_scale" -> loaded ? MOUNTAIN_SCALE.get() : 1.0;
            case "range_frequency" -> loaded ? RANGE_FREQUENCY.get() : 1.0;
            default -> throw new IllegalArgumentException("Unknown orogeny:config_value key: " + key);
        };
    }
}
