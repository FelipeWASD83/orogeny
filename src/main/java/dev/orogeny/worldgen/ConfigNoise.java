package dev.orogeny.worldgen;

import com.mojang.serialization.Codec;
import com.mojang.serialization.MapCodec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import dev.orogeny.OrogenyConfig;
import net.minecraft.util.KeyDispatchDataCodec;
import net.minecraft.world.level.levelgen.DensityFunction;
import net.minecraft.world.level.levelgen.DensityFunctions;

import java.util.Optional;

/**
 * A noise whose horizontal frequency is multiplied by a config value ({@code scale_key}), optionally warped by
 * {@code shift_x}/{@code shift_z} (added in noise space, like vanilla {@code shifted_noise}). On wiring it becomes the
 * vanilla noise or shifted noise with the final scale, so generation never touches this class.
 */
public record ConfigNoise(DensityFunction.NoiseHolder noise, double xzScale, double yScale, String scaleKey,
                          Optional<DensityFunction> shiftX, Optional<DensityFunction> shiftZ)
        implements DensityFunction {
    public static final MapCodec<ConfigNoise> MAP_CODEC = RecordCodecBuilder.mapCodec(i -> i.group(
            DensityFunction.NoiseHolder.CODEC.fieldOf("noise").forGetter(ConfigNoise::noise),
            Codec.DOUBLE.fieldOf("xz_scale").forGetter(ConfigNoise::xzScale),
            Codec.DOUBLE.optionalFieldOf("y_scale", 0.0).forGetter(ConfigNoise::yScale),
            Codec.STRING.fieldOf("scale_key").forGetter(ConfigNoise::scaleKey),
            DensityFunction.HOLDER_HELPER_CODEC.optionalFieldOf("shift_x").forGetter(ConfigNoise::shiftX),
            DensityFunction.HOLDER_HELPER_CODEC.optionalFieldOf("shift_z").forGetter(ConfigNoise::shiftZ)
    ).apply(i, ConfigNoise::new));
    public static final KeyDispatchDataCodec<ConfigNoise> CODEC = KeyDispatchDataCodec.of(MAP_CODEC);

    private DensityFunction resolve() {
        double scale = xzScale * OrogenyConfig.value(scaleKey);
        if (shiftX.isPresent() && shiftZ.isPresent()) {
            return DensityFunctions.shiftedNoise2d(shiftX.get(), shiftZ.get(), scale, noise.noiseData());
        }
        return DensityFunctions.noise(noise.noiseData(), scale, yScale);
    }

    @Override
    public double compute(FunctionContext context) {
        // Only reached if something samples the unwired router; the wired one never contains this class.
        return noise.getValue(context.blockX() * xzScale * OrogenyConfig.value(scaleKey), context.blockY() * yScale,
                context.blockZ() * xzScale * OrogenyConfig.value(scaleKey));
    }

    @Override
    public void fillArray(double[] array, ContextProvider provider) {
        provider.fillAllDirectly(array, this);
    }

    @Override
    public DensityFunction mapAll(Visitor visitor) {
        return resolve().mapAll(visitor);
    }

    @Override
    public double minValue() {
        return -maxValue();
    }

    @Override
    public double maxValue() {
        return noise.maxValue();
    }

    @Override
    public KeyDispatchDataCodec<? extends DensityFunction> codec() {
        return CODEC;
    }
}
