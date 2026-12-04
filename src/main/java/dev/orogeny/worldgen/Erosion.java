package dev.orogeny.worldgen;

import com.mojang.serialization.Codec;
import com.mojang.serialization.MapCodec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.util.KeyDispatchDataCodec;
import net.minecraft.world.level.levelgen.DensityFunction;

/**
 * Gully erosion filter for a 2D height field ({@code input}, in blocks). Around every point it lays stripes that run
 * down the local slope, blended from a jittered grid of cells, over several octaves; each octave bends with the slope
 * of the octaves above it, so small gullies branch off big ones. The result is 0 on flat ground and on crests and
 * negative inside gullies (down to {@code -2 * sum of octave weights}); the data pack multiplies it by the carving
 * depth it wants. The slope comes from central differences of {@code input}, {@code gradient_step} blocks apart, so
 * this belongs inside a {@code flat_cache} like the rest of the height field.
 *
 * The technique follows the public "eroded terrain noise" idea (stripes aligned with the gradient, branched by the
 * accumulated derivative); the code is written from scratch for density functions.
 */
public record Erosion(DensityFunction input, double cell, int octaves, double gain, double lacunarity,
                      double slopeStrength, double slopeCap, double branchStrength, int step)
        implements DensityFunction {
    public static final MapCodec<Erosion> MAP_CODEC = RecordCodecBuilder.mapCodec(i -> i.group(
            DensityFunction.HOLDER_HELPER_CODEC.fieldOf("input").forGetter(Erosion::input),
            Codec.doubleRange(1.0, 8192.0).fieldOf("cell").forGetter(Erosion::cell),
            Codec.intRange(1, 8).optionalFieldOf("octaves", 5).forGetter(Erosion::octaves),
            Codec.doubleRange(0.0, 1.0).optionalFieldOf("gain", 0.5).forGetter(Erosion::gain),
            Codec.doubleRange(1.0, 4.0).optionalFieldOf("lacunarity", 2.0).forGetter(Erosion::lacunarity),
            Codec.DOUBLE.optionalFieldOf("slope_strength", 1.0).forGetter(Erosion::slopeStrength),
            Codec.DOUBLE.optionalFieldOf("slope_cap", 1.0).forGetter(Erosion::slopeCap),
            Codec.DOUBLE.optionalFieldOf("branch_strength", 0.6).forGetter(Erosion::branchStrength),
            Codec.intRange(1, 64).optionalFieldOf("gradient_step", 4).forGetter(Erosion::step)
    ).apply(i, Erosion::new));
    public static final KeyDispatchDataCodec<Erosion> CODEC = KeyDispatchDataCodec.of(MAP_CODEC);

    private static final double TAU = Math.PI * 2.0;
    // tables for the inner loop (80 weights and 80 sine/cosine pairs per call); linear interpolation keeps the error
    // below 1e-6, far under anything the terrain can show
    private static final int TABLE = 4096;
    private static final double[] SIN = new double[TABLE + 1];
    private static final double[] COS = new double[TABLE + 1];
    // The 4x4 window holds every cell point closer than 1.5 cells (the jitter is half a cell), so the weight has to
    // reach 0 at that radius: a Gaussian cut off there made a step of a block or two along every cell border, straight
    // lines in x and z across the mountains. exp(-2 d2) minus its value at d = 1.5, clamped at 0.
    private static final double GAUSS_MAX = 2.25;
    private static final int GAUSS_N = 8192;
    private static final double[] GAUSS = new double[GAUSS_N + 2];

    static {
        for (int i = 0; i <= TABLE; i++) {
            SIN[i] = Math.sin(i * TAU / TABLE);
            COS[i] = Math.cos(i * TAU / TABLE);
        }
        for (int i = 0; i < GAUSS.length; i++) {
            GAUSS[i] = Math.max(0.0, Math.exp(-2.0 * i * GAUSS_MAX / GAUSS_N) - Math.exp(-2.0 * GAUSS_MAX));
        }
    }

    /** max(0, exp(-2 d2) - exp(-4.5)), d2 >= 0. */
    private static double gauss(double d2) {
        double p = d2 * (GAUSS_N / GAUSS_MAX);
        if (p >= GAUSS_N) return 0.0;
        int i = (int) p;
        return GAUSS[i] + (GAUSS[i + 1] - GAUSS[i]) * (p - i);
    }

    @Override
    public double compute(FunctionContext context) {
        int x = context.blockX(), y = context.blockY(), z = context.blockZ();
        double gx = (input.compute(new SinglePointContext(x + step, y, z))
                - input.compute(new SinglePointContext(x - step, y, z))) / (2.0 * step);
        double gz = (input.compute(new SinglePointContext(x, y, z + step))
                - input.compute(new SinglePointContext(x, y, z - step))) / (2.0 * step);
        return erode(x, z, gx, gz);
    }

    /** The filter itself, given the input's slope at the point. */
    double erode(double x, double z, double gx, double gz) {
        double g = Math.sqrt(gx * gx + gz * gz) + 1e-9;
        double k = Math.min(g * slopeStrength, slopeCap) / g;
        // stripes vary across the slope, so they run along it (down the mountain)
        double dirX = gz * k, dirZ = -gx * k;
        double h = 0, hdx = 0, hdz = 0, a = 0.5, f = 1.0, total = 0;
        for (int o = 0; o < octaves; o++) {
            double px = x / cell * f, pz = z / cell * f;
            double dx = dirX + hdz * branchStrength, dz = dirZ - hdx * branchStrength;
            double ix = Math.floor(px), iz = Math.floor(pz);
            double fx = px - ix, fz = pz - iz;
            double va = 0, vdx = 0, vdz = 0, wt = 0;
            for (int i = -2; i <= 1; i++) {
                for (int j = -2; j <= 1; j++) {
                    int h1 = hash((int) ix - i, (int) iz - j);
                    int h2 = mix(h1);
                    double ppx = fx + i - (h1 & 0xFFFF) / 65535.0 * 0.5;
                    double ppz = fz + j - (h2 & 0xFFFF) / 65535.0 * 0.5;
                    double w = gauss(ppx * ppx + ppz * ppz);
                    double mag = (ppx * dx + ppz * dz) * TAU;
                    double turn = mag * (TABLE / TAU);
                    double tf = Math.floor(turn);
                    int ti = (int) tf & (TABLE - 1);
                    double tt = turn - tf;
                    double c = COS[ti] + (COS[ti + 1] - COS[ti]) * tt;
                    double s = SIN[ti] + (SIN[ti + 1] - SIN[ti]) * tt;
                    va += c * w;
                    vdx -= s * dx * w;
                    vdz -= s * dz * w;
                    wt += w;
                }
            }
            h += va / wt * a;
            hdx += vdx / wt * a * f;
            hdz += vdz / wt * a * f;
            total += a;
            a *= gain;
            f *= lacunarity;
        }
        return h - total;
    }

    private static int hash(int ix, int iz) {
        int h = ix * 374761393 + iz * 668265263;
        return (h ^ (h >>> 13)) * 1274126177;
    }

    private static int mix(int h) {
        return (h ^ (h >>> 16)) * (int) 2246822519L;
    }

    private double total() {
        double t = 0, a = 0.5;
        for (int o = 0; o < octaves; o++) {
            t += a;
            a *= gain;
        }
        return t;
    }

    @Override
    public void fillArray(double[] array, ContextProvider provider) {
        provider.fillAllDirectly(array, this);
    }

    @Override
    public DensityFunction mapAll(Visitor visitor) {
        return visitor.apply(new Erosion(input.mapAll(visitor), cell, octaves, gain, lacunarity, slopeStrength, slopeCap,
                branchStrength, step));
    }

    @Override
    public double minValue() {
        return -2.0 * total();
    }

    @Override
    public double maxValue() {
        return 0.0;
    }

    @Override
    public KeyDispatchDataCodec<? extends DensityFunction> codec() {
        return CODEC;
    }
}
