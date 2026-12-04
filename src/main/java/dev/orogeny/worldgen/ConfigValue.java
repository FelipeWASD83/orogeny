package dev.orogeny.worldgen;

import com.mojang.serialization.Codec;
import com.mojang.serialization.MapCodec;
import dev.orogeny.OrogenyConfig;
import net.minecraft.util.KeyDispatchDataCodec;
import net.minecraft.world.level.levelgen.DensityFunction;
import net.minecraft.world.level.levelgen.DensityFunctions;

/**
 * {@code {"type": "orogeny:config_value", "key": "mountain_scale"}}: a number from config/orogeny-common.toml.
 * When the world wires its noise router it turns into a plain vanilla constant, so it costs nothing per sample.
 */
public record ConfigValue(String key) implements DensityFunction.SimpleFunction {
    public static final MapCodec<ConfigValue> MAP_CODEC = Codec.STRING.fieldOf("key").xmap(ConfigValue::new, ConfigValue::key);
    public static final KeyDispatchDataCodec<ConfigValue> CODEC = KeyDispatchDataCodec.of(MAP_CODEC);

    private double value() {
        return OrogenyConfig.value(key);
    }

    @Override
    public double compute(FunctionContext context) {
        return value();
    }

    @Override
    public DensityFunction mapAll(Visitor visitor) {
        return visitor.apply(DensityFunctions.constant(value()));
    }

    @Override
    public double minValue() {
        return value();
    }

    @Override
    public double maxValue() {
        return value();
    }

    @Override
    public KeyDispatchDataCodec<? extends DensityFunction> codec() {
        return CODEC;
    }
}
