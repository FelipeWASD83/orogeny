package dev.orogeny.worldgen;

import com.mojang.serialization.MapCodec;
import net.minecraft.util.KeyDispatchDataCodec;
import net.minecraft.world.level.levelgen.DensityFunction;

import java.util.concurrent.atomic.AtomicLong;

/**
 * Remembers recent columns of a 2D function, per thread, in every context. Vanilla's {@code cache_2d} only caches
 * inside chunk generation and only the last column; outside it (structure biome checks, spawn search, locate, the slope
 * surface condition) every reference is recomputed from scratch, and the erosion filter asks for the neighbours of
 * every point, so the same columns come back again and again. The argument must not depend on y.
 * <p>
 * All instances share one direct-mapped table per thread, keyed by (instance, x, z): no allocation per instance (the
 * game copies the whole function tree for every chunk) and nothing kept per world.
 */
public final class ColumnCache implements DensityFunction {
    public static final MapCodec<ColumnCache> MAP_CODEC = DensityFunction.HOLDER_HELPER_CODEC
            .fieldOf("argument").xmap(ColumnCache::new, ColumnCache::argument);
    public static final KeyDispatchDataCodec<ColumnCache> CODEC = KeyDispatchDataCodec.of(MAP_CODEC);

    private static final int BITS = 14;
    private static final int MASK = (1 << BITS) - 1;
    private static final AtomicLong NEXT_ID = new AtomicLong(1);

    private static final class Table {
        final long[] owner = new long[1 << BITS];
        final int[] xs = new int[1 << BITS];
        final int[] zs = new int[1 << BITS];
        final double[] values = new double[1 << BITS];
    }

    private static final ThreadLocal<Table> TABLE = ThreadLocal.withInitial(Table::new);

    private final DensityFunction argument;
    private final long id = NEXT_ID.getAndIncrement();

    public ColumnCache(DensityFunction argument) {
        this.argument = argument;
    }

    public DensityFunction argument() {
        return argument;
    }

    @Override
    public double compute(FunctionContext context) {
        int x = context.blockX(), z = context.blockZ();
        int h = (int) (id ^ id >>> 32) * 0x9E3779B1 ^ x * 0x85EBCA6B ^ z * 0xC2B2AE35;
        int i = (h ^ (h >>> 15)) & MASK;
        Table t = TABLE.get();
        if (t.owner[i] == id && t.xs[i] == x && t.zs[i] == z) {
            return t.values[i];
        }
        double v = argument.compute(context);
        t.owner[i] = id;
        t.xs[i] = x;
        t.zs[i] = z;
        t.values[i] = v;
        return v;
    }

    @Override
    public void fillArray(double[] array, ContextProvider provider) {
        provider.fillAllDirectly(array, this);
    }

    @Override
    public DensityFunction mapAll(Visitor visitor) {
        return visitor.apply(new ColumnCache(argument.mapAll(visitor)));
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
