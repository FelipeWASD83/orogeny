package dev.orogeny.eval;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.serialization.JsonOps;
import dev.orogeny.Orogeny;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.core.QuartPos;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.RegistryOps;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerChunkCache;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.biome.BiomeSource;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.ChunkAccess;
import net.minecraft.world.level.chunk.ChunkGenerator;
import net.minecraft.world.level.chunk.status.ChunkStatus;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.levelgen.NoiseGeneratorSettings;
import net.minecraft.world.level.levelgen.RandomState;
import net.minecraft.world.level.levelgen.structure.Structure;
import net.minecraft.world.level.levelgen.structure.StructureStart;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Queue;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.stream.IntStream;

/**
 * Runs only on the eval servers (system property orogeny.eval). After the world is created it:
 * <ol>
 *   <li>samples the terrain height and surface biome of a large square on a coarse grid, straight from the generator
 *   (no chunks are made, so it is quick and the same for any noise based generator);</li>
 *   <li>generates a warm-up square and then the detail square to FULL status through the normal chunk system (C2ME
 *   included when it is in the mods folder) and times it;</li>
 *   <li>records heights, top blocks, biomes, structure starts and a few full block columns along profile lines;</li>
 *   <li>writes everything to {@code eval-out/} in the run folder and stops the server.</li>
 * </ol>
 * Sizes and positions come from system properties so tools/eval.py can change them without recompiling.
 */
@EventBusSubscriber(modid = Orogeny.ID)
public final class EvalHarness {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();

    private static Job job;

    private EvalHarness() {
    }

    /** Settings written by tools/eval.py into eval.properties in the run folder. */
    private static final java.util.Properties SETTINGS = new java.util.Properties();

    private static int intProp(String name, int def) {
        String v = SETTINGS.getProperty(name);
        return v == null ? def : Integer.parseInt(v.trim());
    }

    private static String prop(String name, String def) {
        return SETTINGS.getProperty(name, def).trim();
    }

    private static boolean boolProp(String name) {
        return Boolean.parseBoolean(SETTINGS.getProperty(name, "false").trim());
    }

    @SubscribeEvent
    public static void onStarted(ServerStartedEvent event) {
        if (!Boolean.getBoolean("orogeny.eval")) return;
        MinecraftServer server = event.getServer();
        try {
            Path settings = server.getServerDirectory().resolve("eval.properties");
            if (Files.exists(settings)) {
                try (var in = Files.newBufferedReader(settings)) {
                    SETTINGS.load(in);
                }
            }
            job = new Job(server);
            job.start();
        } catch (Exception e) {
            Orogeny.LOG.error("OROGENY-EVAL FAILED", e);
            server.halt(false);
        }
    }

    @SubscribeEvent
    public static void onTick(ServerTickEvent.Post event) {
        if (job == null) return;
        try {
            if (job.tick()) {
                job = null;
                event.getServer().halt(false);
            }
        } catch (Exception e) {
            Orogeny.LOG.error("OROGENY-EVAL FAILED", e);
            job = null;
            event.getServer().halt(false);
        }
    }

    private static final class Job {
        final MinecraftServer server;
        final ServerLevel level;
        final ServerChunkCache chunks;
        final ChunkGenerator generator;
        final RandomState randomState;
        final Path out;
        final JsonObject meta = new JsonObject();

        final Palette blocks = new Palette();
        final Palette biomes = new Palette();

        // detail square
        final int detailCx = intProp("detailCx", 0);
        final int detailCz = intProp("detailCz", 0);
        final int detailChunks = intProp("detailChunks", 96);
        final int detailMinCx;
        final int detailMinCz;
        final int detailSize;
        short[] surface;   // WORLD_SURFACE (water surface where there is water)
        short[] floor;     // OCEAN_FLOOR (solid ground)
        short[] topBlock;  // block at the surface, palette index
        short[] floorBlock;
        short[] detailBiome;
        final int[] profileZ;
        final int[] profileX;
        short[][] profilesZ; // [line][x * height + (y - minY)]
        short[][] profilesX;
        final JsonArray structures = new JsonArray();

        // generation queue
        final int inFlightMax = intProp("inFlight", 384);
        Queue<ChunkPos> pending;
        final Queue<ChunkAccess> done = new ConcurrentLinkedQueue<>();
        int inFlight;
        int completed;
        int total;
        long phaseStart;
        String phase;

        Job(MinecraftServer server) throws IOException {
            this.server = server;
            this.level = server.overworld();
            this.chunks = level.getChunkSource();
            this.generator = chunks.getGenerator();
            this.randomState = chunks.randomState();
            this.out = server.getServerDirectory().resolve("eval-out");
            Files.createDirectories(out);
            this.detailSize = detailChunks * 16;
            this.detailMinCx = detailCx - detailChunks / 2;
            this.detailMinCz = detailCz - detailChunks / 2;
            int originX = detailMinCx * 16;
            int originZ = detailMinCz * 16;
            this.profileZ = new int[]{originZ + detailSize / 4, originZ + detailSize / 2, originZ + 3 * detailSize / 4};
            this.profileX = new int[]{originX + detailSize / 4, originX + detailSize / 2, originX + 3 * detailSize / 4};
        }

        void start() throws IOException {
            meta.addProperty("seed", level.getSeed());
            meta.addProperty("generator", generator.getClass().getName());
            meta.addProperty("minY", level.getMinBuildHeight());
            meta.addProperty("height", level.getHeight());
            meta.addProperty("seaLevel", generator.getSeaLevel());
            meta.addProperty("noiseSettings", generator instanceof net.minecraft.world.level.levelgen.NoiseBasedChunkGenerator n
                    ? n.generatorSettings().unwrapKey().map(k -> k.location().toString()).orElse("inline") : "?");
            JsonArray mods = new JsonArray();
            net.neoforged.fml.ModList.get().getMods().forEach(m -> mods.add(m.getModId() + " " + m.getVersion()));
            meta.add("mods", mods);

            BlockPos spawn = level.getSharedSpawnPos();
            JsonObject sp = new JsonObject();
            sp.addProperty("x", spawn.getX());
            sp.addProperty("y", spawn.getY());
            sp.addProperty("z", spawn.getZ());
            sp.addProperty("biome", level.getBiome(spawn).unwrapKey().map(k -> k.location().toString()).orElse("?"));
            sp.addProperty("ground", name(level.getBlockState(spawn.below())));
            meta.add("spawn", sp);

            if (boolProp("dump")) dumpRegistries();
            if (!prop("fields", "").isEmpty()) dumpFields();
            overview();

            surface = new short[detailSize * detailSize];
            floor = new short[detailSize * detailSize];
            topBlock = new short[detailSize * detailSize];
            floorBlock = new short[detailSize * detailSize];
            detailBiome = new short[detailSize * detailSize];
            int h = level.getHeight();
            profilesZ = new short[profileZ.length][detailSize * h];
            profilesX = new short[profileX.length][detailSize * h];

            // warm-up far from the measured square so the JIT and the caches are hot before timing
            int warm = intProp("warmupChunks", 24);
            List<ChunkPos> warmup = new ArrayList<>();
            for (int z = 0; z < warm; z++) for (int x = 0; x < warm; x++) warmup.add(new ChunkPos(4000 + x, -4000 + z));
            beginPhase("warmup", warmup);
        }

        void beginPhase(String name, List<ChunkPos> positions) {
            phase = name;
            pending = new ArrayDeque<>(positions);
            total = positions.size();
            completed = 0;
            inFlight = 0;
            phaseStart = System.nanoTime();
            Orogeny.LOG.info("OROGENY-EVAL phase {}: {} chunks", name, total);
        }

        /** Returns true when everything is written. */
        boolean tick() throws IOException {
            ChunkAccess c;
            while ((c = done.poll()) != null) {
                inFlight--;
                completed++;
                if (phase.equals("detail")) record(c);
            }
            while (inFlight < inFlightMax && !pending.isEmpty()) {
                ChunkPos p = pending.poll();
                inFlight++;
                CompletableFuture<?> f = chunks.getChunkFuture(p.x, p.z, ChunkStatus.FULL, true)
                        .thenAccept(r -> done.add(r.orElseThrow(() -> new IllegalStateException("chunk failed " + p))));
                f.exceptionally(e -> {
                    Orogeny.LOG.error("chunk {} failed", p, e);
                    return null;
                });
            }
            if (completed % 2000 == 0 && completed > 0) {
                Orogeny.LOG.info("OROGENY-EVAL {} {}/{}", phase, completed, total);
            }
            if (pending.isEmpty() && inFlight == 0) {
                double seconds = (System.nanoTime() - phaseStart) / 1e9;
                JsonObject t = new JsonObject();
                t.addProperty("chunks", total);
                t.addProperty("seconds", seconds);
                t.addProperty("chunksPerSecond", total / seconds);
                t.addProperty("msPerChunk", seconds * 1000 / total);
                meta.add("timing_" + phase, t);
                Orogeny.LOG.info("OROGENY-EVAL phase {} done: {} chunks in {} s ({} chunks/s)", phase, total,
                        String.format("%.1f", seconds), String.format("%.1f", total / seconds));
                if (phase.equals("warmup")) {
                    List<ChunkPos> detail = new ArrayList<>();
                    for (int z = 0; z < detailChunks; z++)
                        for (int x = 0; x < detailChunks; x++) detail.add(new ChunkPos(detailMinCx + x, detailMinCz + z));
                    beginPhase("detail", detail);
                    return false;
                }
                writeDetail();
                Orogeny.LOG.info("OROGENY-EVAL DONE -> {}", out);
                return true;
            }
            return false;
        }

        /**
         * fields=id1,id2,... (density function ids), fieldCx/fieldCz/fieldSize in blocks: each field sampled at y = 0
         * on every block of the square, outside chunk generation, wired with this world's seed. Files
         * field_<n>.f32 in the order given. Used to find which stage of the height field makes an artifact.
         */
        void dumpFields() throws IOException {
            String[] ids = prop("fields", "").split(",");
            int size = intProp("fieldSize", 256);
            int x0 = intProp("fieldCx", 0) - size / 2;
            int z0 = intProp("fieldCz", 0) - size / 2;
            var dfs = server.registryAccess().registryOrThrow(Registries.DENSITY_FUNCTION);
            var noises = server.registryAccess().lookupOrThrow(Registries.NOISE);
            NoiseGeneratorSettings base = ((net.minecraft.world.level.levelgen.NoiseBasedChunkGenerator) generator)
                    .generatorSettings().value();
            JsonArray names = new JsonArray();
            for (int f = 0; f < ids.length; f++) {
                net.minecraft.world.level.levelgen.DensityFunction df = dfs.get(
                        net.minecraft.resources.ResourceLocation.parse(ids[f].trim()));
                if (df == null) throw new IllegalArgumentException("no density function " + ids[f]);
                var r = base.noiseRouter();
                var router = new net.minecraft.world.level.levelgen.NoiseRouter(r.barrierNoise(),
                        r.fluidLevelFloodednessNoise(), r.fluidLevelSpreadNoise(), r.lavaNoise(), df, r.vegetation(),
                        r.continents(), r.erosion(), r.depth(), r.ridges(), r.initialDensityWithoutJaggedness(),
                        r.finalDensity(), r.veinToggle(), r.veinRidged(), r.veinGap());
                NoiseGeneratorSettings settings = new NoiseGeneratorSettings(base.noiseSettings(), base.defaultBlock(),
                        base.defaultFluid(), router, base.surfaceRule(), base.spawnTarget(), base.seaLevel(),
                        base.disableMobGeneration(), base.aquifersEnabled(), base.oreVeinsEnabled(),
                        base.useLegacyRandomSource());
                RandomState rs = RandomState.create(settings, noises, level.getSeed());
                var wired = rs.router().temperature();
                float[] v = new float[size * size];
                IntStream.range(0, size).parallel().forEach(j -> {
                    for (int i = 0; i < size; i++) {
                        v[j * size + i] = (float) wired.compute(
                                new net.minecraft.world.level.levelgen.DensityFunction.SinglePointContext(x0 + i, 0, z0 + j));
                    }
                });
                ByteBuffer buf = ByteBuffer.allocate(v.length * 4).order(ByteOrder.LITTLE_ENDIAN);
                for (float x : v) buf.putFloat(x);
                Files.write(out.resolve("field_" + f + ".f32"), buf.array());
                names.add(ids[f].trim());
            }
            JsonObject o = new JsonObject();
            o.add("ids", names);
            o.addProperty("x0", x0);
            o.addProperty("z0", z0);
            o.addProperty("size", size);
            meta.add("fields", o);
            Orogeny.LOG.info("OROGENY-EVAL fields dumped: {}", names);
        }

        void overview() throws IOException {
            int size = intProp("overviewBlocks", 16384);
            int stride = intProp("overviewStride", 32);
            int n = size / stride;
            int x0 = intProp("overviewCx", 0) - size / 2;
            int z0 = intProp("overviewCz", 0) - size / 2;
            short[] heights = new short[n * n];
            short[] biomeIdx = new short[n * n];
            BiomeSource source = generator.getBiomeSource();
            long start = System.nanoTime();
            IntStream.range(0, n).parallel().forEach(j -> {
                int z = z0 + j * stride;
                for (int i = 0; i < n; i++) {
                    int x = x0 + i * stride;
                    int h = generator.getBaseHeight(x, z, Heightmap.Types.OCEAN_FLOOR_WG, level, randomState);
                    heights[j * n + i] = (short) h;
                    int by = Math.max(h, generator.getSeaLevel());
                    Holder<Biome> b = source.getNoiseBiome(QuartPos.fromBlock(x), QuartPos.fromBlock(by), QuartPos.fromBlock(z),
                            randomState.sampler());
                    biomeIdx[j * n + i] = (short) biomes.index(b.unwrapKey().map(k -> k.location().toString()).orElse("?"));
                }
            });
            double seconds = (System.nanoTime() - start) / 1e9;
            JsonObject o = new JsonObject();
            o.addProperty("x0", x0);
            o.addProperty("z0", z0);
            o.addProperty("stride", stride);
            o.addProperty("n", n);
            o.addProperty("seconds", seconds);
            meta.add("overview", o);
            writeShorts(out.resolve("overview_height.i16"), heights);
            writeShorts(out.resolve("overview_biome.u16"), biomeIdx);
            Orogeny.LOG.info("OROGENY-EVAL overview {}x{} in {} s", n, n, String.format("%.1f", seconds));
        }

        void record(ChunkAccess chunk) {
            ChunkPos cp = chunk.getPos();
            int minY = level.getMinBuildHeight();
            int height = level.getHeight();
            BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
            for (int lz = 0; lz < 16; lz++) {
                for (int lx = 0; lx < 16; lx++) {
                    int x = cp.getMinBlockX() + lx;
                    int z = cp.getMinBlockZ() + lz;
                    int i = (z - detailMinCz * 16) * detailSize + (x - detailMinCx * 16);
                    int top = chunk.getHeight(Heightmap.Types.WORLD_SURFACE, lx, lz);
                    int ground = chunk.getHeight(Heightmap.Types.OCEAN_FLOOR, lx, lz);
                    surface[i] = (short) top;
                    floor[i] = (short) ground;
                    topBlock[i] = (short) blocks.index(name(chunk.getBlockState(pos.set(x, top, z))));
                    floorBlock[i] = (short) blocks.index(name(chunk.getBlockState(pos.set(x, ground, z))));
                    Holder<Biome> b = chunk.getNoiseBiome(QuartPos.fromBlock(x), QuartPos.fromBlock(Math.max(ground, minY)), QuartPos.fromBlock(z));
                    detailBiome[i] = (short) biomes.index(b.unwrapKey().map(k -> k.location().toString()).orElse("?"));
                }
            }
            for (int l = 0; l < profileZ.length; l++) {
                int z = profileZ[l];
                if (z >> 4 != cp.z) continue;
                for (int lx = 0; lx < 16; lx++) {
                    int x = cp.getMinBlockX() + lx;
                    int col = x - detailMinCx * 16;
                    for (int y = 0; y < height; y++)
                        profilesZ[l][col * height + y] = (short) blocks.index(name(chunk.getBlockState(pos.set(x, minY + y, z))));
                }
            }
            for (int l = 0; l < profileX.length; l++) {
                int x = profileX[l];
                if (x >> 4 != cp.x) continue;
                for (int lz = 0; lz < 16; lz++) {
                    int z = cp.getMinBlockZ() + lz;
                    int col = z - detailMinCz * 16;
                    for (int y = 0; y < height; y++)
                        profilesX[l][col * height + y] = (short) blocks.index(name(chunk.getBlockState(pos.set(x, minY + y, z))));
                }
            }
            Registry<Structure> registry = level.registryAccess().registryOrThrow(Registries.STRUCTURE);
            for (Map.Entry<Structure, StructureStart> e : chunk.getAllStarts().entrySet()) {
                if (!e.getValue().isValid()) continue;
                JsonObject s = new JsonObject();
                s.addProperty("id", String.valueOf(registry.getKey(e.getKey())));
                var box = e.getValue().getBoundingBox();
                s.addProperty("x", box.getCenter().getX());
                s.addProperty("y", box.minY());
                s.addProperty("z", box.getCenter().getZ());
                structures.add(s);
            }
        }

        void writeDetail() throws IOException {
            JsonObject d = new JsonObject();
            d.addProperty("x0", detailMinCx * 16);
            d.addProperty("z0", detailMinCz * 16);
            d.addProperty("size", detailSize);
            JsonArray pz = new JsonArray();
            for (int z : profileZ) pz.add(z);
            JsonArray px = new JsonArray();
            for (int x : profileX) px.add(x);
            d.add("profileZ", pz);
            d.add("profileX", px);
            meta.add("detail", d);
            meta.add("structures", structures);
            writeShorts(out.resolve("detail_surface.i16"), surface);
            writeShorts(out.resolve("detail_floor.i16"), floor);
            writeShorts(out.resolve("detail_top.u16"), topBlock);
            writeShorts(out.resolve("detail_floorblock.u16"), floorBlock);
            writeShorts(out.resolve("detail_biome.u16"), detailBiome);
            for (int l = 0; l < profileZ.length; l++) writeShorts(out.resolve("profile_z" + l + ".u16"), profilesZ[l]);
            for (int l = 0; l < profileX.length; l++) writeShorts(out.resolve("profile_x" + l + ".u16"), profilesX[l]);
            meta.add("blocks", blocks.json());
            meta.add("biomes", biomes.json());
            Files.writeString(out.resolve("meta.json"), GSON.toJson(meta));
        }

        /** Vanilla (or whatever is loaded) worldgen registries as JSON, as reference for writing the data. */
        void dumpRegistries() throws IOException {
            RegistryOps<JsonElement> ops = RegistryOps.create(JsonOps.INSTANCE, level.registryAccess());
            Path dir = out.resolve("registries");
            dumpRegistry(dir.resolve("biome"), level.registryAccess().registryOrThrow(Registries.BIOME), Biome.DIRECT_CODEC, ops);
            dumpRegistry(dir.resolve("noise_settings"), level.registryAccess().registryOrThrow(Registries.NOISE_SETTINGS),
                    NoiseGeneratorSettings.DIRECT_CODEC, ops);
            dumpRegistry(dir.resolve("configured_feature"), level.registryAccess().registryOrThrow(Registries.CONFIGURED_FEATURE),
                    net.minecraft.world.level.levelgen.feature.ConfiguredFeature.DIRECT_CODEC, ops);
            dumpRegistry(dir.resolve("placed_feature"), level.registryAccess().registryOrThrow(Registries.PLACED_FEATURE),
                    net.minecraft.world.level.levelgen.placement.PlacedFeature.DIRECT_CODEC, ops);
            dumpRegistry(dir.resolve("dimension_type"), level.registryAccess().registryOrThrow(Registries.DIMENSION_TYPE),
                    net.minecraft.world.level.dimension.DimensionType.DIRECT_CODEC, ops);
            dumpRegistry(dir.resolve("noise"), level.registryAccess().registryOrThrow(Registries.NOISE),
                    net.minecraft.world.level.levelgen.synth.NormalNoise.NoiseParameters.DIRECT_CODEC, ops);
            dumpRegistry(dir.resolve("density_function"), level.registryAccess().registryOrThrow(Registries.DENSITY_FUNCTION),
                    net.minecraft.world.level.levelgen.DensityFunction.DIRECT_CODEC, ops);
            JsonObject tags = new JsonObject();
            level.registryAccess().registryOrThrow(Registries.BIOME).getTags().forEach(pair -> {
                JsonArray a = new JsonArray();
                pair.getSecond().forEach(h -> a.add(h.unwrapKey().map(k -> k.location().toString()).orElse("?")));
                tags.add(pair.getFirst().location().toString(), a);
            });
            Files.createDirectories(dir);
            Files.writeString(dir.resolve("biome_tags.json"), GSON.toJson(tags));
            Orogeny.LOG.info("OROGENY-EVAL registries dumped to {}", dir);
        }

        static <T> void dumpRegistry(Path dir, Registry<T> registry, com.mojang.serialization.Codec<T> codec,
                                     RegistryOps<JsonElement> ops) throws IOException {
            for (Map.Entry<ResourceKey<T>, T> e : registry.entrySet()) {
                var id = e.getKey().location();
                Path file = dir.resolve(id.getNamespace()).resolve(id.getPath() + ".json");
                Files.createDirectories(file.getParent());
                var result = codec.encodeStart(ops, e.getValue());
                if (result.isSuccess()) Files.writeString(file, GSON.toJson(result.getOrThrow()));
                else Files.writeString(file, "{\"error\": " + GSON.toJson(result.error().get().message()) + "}");
            }
        }

        static String name(BlockState state) {
            return BuiltInRegistries.BLOCK.getKey(state.getBlock()).toString();
        }

        static void writeShorts(Path file, short[] data) throws IOException {
            ByteBuffer buf = ByteBuffer.allocate(data.length * 2).order(ByteOrder.LITTLE_ENDIAN);
            buf.asShortBuffer().put(data);
            Files.write(file, buf.array());
        }
    }

    /** String to small index, thread safe (the overview fills it from several threads). */
    private static final class Palette {
        private final Map<String, Integer> index = new HashMap<>();
        private final List<String> names = new ArrayList<>();

        synchronized int index(String name) {
            return index.computeIfAbsent(name, k -> {
                names.add(k);
                return names.size() - 1;
            });
        }

        synchronized JsonArray json() {
            JsonArray a = new JsonArray();
            names.forEach(a::add);
            return a;
        }
    }
}
