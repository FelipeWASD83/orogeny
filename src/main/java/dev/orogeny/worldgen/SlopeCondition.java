package dev.orogeny.worldgen;

import com.mojang.serialization.Codec;
import com.mojang.serialization.MapCodec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.util.KeyDispatchDataCodec;
import net.minecraft.util.StringRepresentable;
import net.minecraft.world.level.levelgen.DensityFunction;
import net.minecraft.world.level.levelgen.RandomState;
import net.minecraft.world.level.levelgen.SurfaceRules;

/**
 * Surface rule condition that looks at the shape of the terrain around the column, in every direction and across chunk
 * borders (vanilla {@code steep} only sees one direction inside the chunk, which leaves seams and bare north faces).
 * <ul>
 *   <li>{@code steep}: the terrain rises or falls at least {@code min_rise} blocks within {@code radius} blocks in some
 *   direction (a cliff or a steep slope).</li>
 *   <li>{@code below}: some point within {@code radius} blocks is at least {@code min_rise} blocks higher (the foot of a
 *   slope, where scree collects; combine with "not steep").</li>
 *   <li>{@code above}: some point within {@code radius} blocks is at least {@code min_rise} blocks lower (edges and crests).</li>
 * </ul>
 * The height comes from the noise router's {@code initial_density_without_jaggedness}, which in Orogeny is
 * {@code 0.390625 + (H - y) / 12}, so one sample at y = 0 gives the terrain height H. It is sampled every 4 blocks
 * around the chunk once and interpolated, so a chunk costs 81 column samples whatever the rules ask.
 */
public record SlopeCondition(Mode mode, int radius, int minRise) implements SurfaceRules.ConditionSource {
    public enum Mode implements StringRepresentable {
        STEEP("steep"), BELOW("below"), ABOVE("above");

        public static final Codec<Mode> CODEC = StringRepresentable.fromEnum(Mode::values);
        private final String name;

        Mode(String name) {
            this.name = name;
        }

        @Override
        public String getSerializedName() {
            return name;
        }
    }

    public static final MapCodec<SlopeCondition> MAP_CODEC = RecordCodecBuilder.mapCodec(i -> i.group(
            Mode.CODEC.fieldOf("mode").forGetter(SlopeCondition::mode),
            Codec.intRange(1, HeightGrid.MARGIN).fieldOf("radius").forGetter(SlopeCondition::radius),
            Codec.intRange(1, 512).fieldOf("min_rise").forGetter(SlopeCondition::minRise)
    ).apply(i, SlopeCondition::new));
    public static final KeyDispatchDataCodec<SlopeCondition> CODEC = KeyDispatchDataCodec.of(MAP_CODEC);

    @Override
    public KeyDispatchDataCodec<? extends SurfaceRules.ConditionSource> codec() {
        return CODEC;
    }

    @Override
    public SurfaceRules.Condition apply(SurfaceRules.Context context) {
        return new SurfaceRules.Condition() {
            private long lastColumn = Long.MIN_VALUE;
            private boolean last;

            @Override
            public boolean test() {
                int x = context.blockX;
                int z = context.blockZ;
                long column = ((long) x << 32) ^ (z & 0xffffffffL);
                if (column != lastColumn) {
                    lastColumn = column;
                    last = evaluate(HeightGrid.forColumn(context.randomState, x, z), x, z);
                }
                return last;
            }
        };
    }

    private boolean evaluate(HeightGrid grid, int x, int z) {
        double h = grid.height(x, z);
        double r = radius;
        double[] around = {
                grid.height(x + r, z), grid.height(x - r, z), grid.height(x, z + r), grid.height(x, z - r),
                grid.height(x + r * 0.7071, z + r * 0.7071), grid.height(x - r * 0.7071, z - r * 0.7071),
                grid.height(x + r * 0.7071, z - r * 0.7071), grid.height(x - r * 0.7071, z + r * 0.7071)
        };
        for (double a : around) {
            double d = a - h;
            switch (mode) {
                case STEEP -> {
                    if (Math.abs(d) >= minRise) return true;
                }
                case BELOW -> {
                    if (d >= minRise) return true;
                }
                case ABOVE -> {
                    if (-d >= minRise) return true;
                }
            }
        }
        return false;
    }

    /** Smooth terrain height around one chunk, sampled every 4 blocks, kept per thread for the chunk being built. */
    static final class HeightGrid {
        static final int MARGIN = 8;
        /** Blocks per unit of initial density; must match K in tools/worldgen/terrain.py. */
        private static final double K = 12.0;
        private static final int STEP = 4;
        private static final int SIZE = (16 + 2 * MARGIN) / STEP + 1;
        private static final ThreadLocal<HeightGrid> CURRENT = new ThreadLocal<>();

        private final RandomState randomState;
        private final int chunkX;
        private final int chunkZ;
        private final int originX;
        private final int originZ;
        private final double[] heights = new double[SIZE * SIZE];
        private final boolean[] known = new boolean[SIZE * SIZE];

        private HeightGrid(RandomState randomState, int chunkX, int chunkZ) {
            this.randomState = randomState;
            this.chunkX = chunkX;
            this.chunkZ = chunkZ;
            this.originX = (chunkX << 4) - MARGIN;
            this.originZ = (chunkZ << 4) - MARGIN;
        }

        static HeightGrid forColumn(RandomState randomState, int x, int z) {
            int cx = x >> 4;
            int cz = z >> 4;
            HeightGrid grid = CURRENT.get();
            if (grid == null || grid.randomState != randomState || grid.chunkX != cx || grid.chunkZ != cz) {
                grid = new HeightGrid(randomState, cx, cz);
                CURRENT.set(grid);
            }
            return grid;
        }

        double height(double x, double z) {
            double gx = Math.clamp((x - originX) / STEP, 0, SIZE - 1.0001);
            double gz = Math.clamp((z - originZ) / STEP, 0, SIZE - 1.0001);
            int ix = (int) gx;
            int iz = (int) gz;
            double fx = gx - ix;
            double fz = gz - iz;
            double h00 = sample(ix, iz);
            double h10 = sample(ix + 1, iz);
            double h01 = sample(ix, iz + 1);
            double h11 = sample(ix + 1, iz + 1);
            return (h00 * (1 - fx) + h10 * fx) * (1 - fz) + (h01 * (1 - fx) + h11 * fx) * fz;
        }

        private double sample(int ix, int iz) {
            int i = iz * SIZE + ix;
            if (!known[i]) {
                heights[i] = solveHeight(randomState, originX + ix * STEP, originZ + iz * STEP);
                known[i] = true;
            }
            return heights[i];
        }

        static double solveHeight(RandomState randomState, int x, int z) {
            DensityFunction f = randomState.router().initialDensityWithoutJaggedness();
            return (f.compute(new DensityFunction.SinglePointContext(x, 0, z)) - 0.390625) * K;
        }
    }
}
