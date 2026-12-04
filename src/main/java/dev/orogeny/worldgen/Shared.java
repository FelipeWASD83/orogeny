package dev.orogeny.worldgen;

import com.mojang.serialization.MapCodec;
import net.minecraft.util.KeyDispatchDataCodec;
import net.minecraft.world.level.levelgen.DensityFunction;

/**
 * Marks a density function that many others reference. The game rebuilds the whole function graph for every chunk
 * (and for the world's random state) by walking it as a tree, so a piece referenced from many places is walked and
 * copied once per path to it; for a height field built from shared pieces that grows into millions of nodes. This
 * node remembers what it was mapped to for the visitor currently walking (per thread), so every shared piece is walked
 * once and the result stays a graph. Evaluation just passes through.
 */
public final class Shared implements DensityFunction {
    public static final MapCodec<Shared> MAP_CODEC = DensityFunction.HOLDER_HELPER_CODEC
            .fieldOf("argument").xmap(Shared::new, Shared::argument);
    public static final KeyDispatchDataCodec<Shared> CODEC = KeyDispatchDataCodec.of(MAP_CODEC);

    private record Memo(Visitor visitor, DensityFunction result) {
    }

    private final DensityFunction argument;
    private final ThreadLocal<Memo> memo = new ThreadLocal<>();

    public Shared(DensityFunction argument) {
        this.argument = argument;
    }

    public DensityFunction argument() {
        return argument;
    }

    @Override
    public double compute(FunctionContext context) {
        return argument.compute(context);
    }

    @Override
    public void fillArray(double[] array, ContextProvider provider) {
        argument.fillArray(array, provider);
    }

    @Override
    public DensityFunction mapAll(Visitor visitor) {
        Memo m = memo.get();
        if (m != null && m.visitor() == visitor) return m.result();
        DensityFunction result = visitor.apply(new Shared(argument.mapAll(visitor)));
        memo.set(new Memo(visitor, result));
        return result;
    }

    @Override
    public double minValue() {
        return argument.minValue();
    }

    @Override
    public double maxValue() {
        return argument.maxValue();
    }

    @Override
    public KeyDispatchDataCodec<? extends DensityFunction> codec() {
        return CODEC;
    }
}
