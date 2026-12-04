package dev.orogeny.worldgen;

import com.mojang.serialization.Codec;
import com.mojang.serialization.MapCodec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.core.Holder;
import net.minecraft.util.KeyDispatchDataCodec;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.SurfaceRules;
import net.minecraft.world.level.levelgen.synth.NormalNoise;

import java.util.List;

/**
 * Surface material rule: horizontal rock layers (strata) that repeat every few dozen blocks, bent up and down by a
 * noise and tilted a little, so cliff faces show bands of different stone instead of a single grey. The noise must be
 * given by id (a noise in the registry), not inline.
 */
public record StrataRule(List<Layer> layers, Holder<NormalNoise.NoiseParameters> noise, double warp, double dipX,
                         double dipZ) implements SurfaceRules.RuleSource {
    public record Layer(BlockState state, int thickness) {
        public static final Codec<Layer> CODEC = RecordCodecBuilder.create(i -> i.group(
                BlockState.CODEC.fieldOf("state").forGetter(Layer::state),
                Codec.intRange(1, 64).fieldOf("thickness").forGetter(Layer::thickness)
        ).apply(i, Layer::new));
    }

    public static final MapCodec<StrataRule> MAP_CODEC = RecordCodecBuilder.mapCodec(i -> i.group(
            Layer.CODEC.listOf().fieldOf("layers").forGetter(StrataRule::layers),
            NormalNoise.NoiseParameters.CODEC.fieldOf("noise").forGetter(StrataRule::noise),
            Codec.DOUBLE.optionalFieldOf("warp", 12.0).forGetter(StrataRule::warp),
            Codec.DOUBLE.optionalFieldOf("dip_x", 0.0).forGetter(StrataRule::dipX),
            Codec.DOUBLE.optionalFieldOf("dip_z", 0.0).forGetter(StrataRule::dipZ)
    ).apply(i, StrataRule::new));
    public static final KeyDispatchDataCodec<StrataRule> CODEC = KeyDispatchDataCodec.of(MAP_CODEC);

    @Override
    public KeyDispatchDataCodec<? extends SurfaceRules.RuleSource> codec() {
        return CODEC;
    }

    @Override
    public SurfaceRules.SurfaceRule apply(SurfaceRules.Context context) {
        NormalNoise n = context.randomState.getOrCreateNoise(noise.unwrapKey().orElseThrow());
        int period = 0;
        for (Layer layer : layers) period += layer.thickness();
        BlockState[] byOffset = new BlockState[period];
        int k = 0;
        for (Layer layer : layers) {
            for (int t = 0; t < layer.thickness(); t++) byOffset[k++] = layer.state();
        }
        int p = period;
        return new SurfaceRules.SurfaceRule() {
            private int lastX = Integer.MIN_VALUE, lastZ = Integer.MIN_VALUE;
            private double shift;

            @Override
            public BlockState tryApply(int x, int y, int z) {
                if (x != lastX || z != lastZ) {
                    lastX = x;
                    lastZ = z;
                    shift = n.getValue(x, 0.0, z) * warp + x * dipX + z * dipZ;
                }
                return byOffset[Math.floorMod((int) Math.floor(y + shift), p)];
            }
        };
    }
}
