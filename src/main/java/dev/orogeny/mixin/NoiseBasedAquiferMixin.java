package dev.orogeny.mixin;

import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.Aquifer;
import net.minecraft.world.level.levelgen.DensityFunction;
import net.minecraft.world.level.levelgen.NoiseChunk;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * Skips the aquifer search for open air far above the ground. Vanilla runs a 12-cell aquifer search for every block
 * that is not solid, including all the sky above the terrain, so its cost grows with the world height (Orogeny worlds
 * are up to twice as tall as vanilla).
 * <p>
 * Why the answer there is always air: every fluid level an aquifer can have is either the global one (sea level, or
 * lava deep down) or at most the preliminary surface at the aquifer centre ({@code computeSurfaceLevel} and
 * {@code computeRandomizedFluidSurfaceLevel} are capped by it), and the centres searched for a block are within 21
 * blocks of it horizontally. Barrier stone only appears within about 5 blocks of the fluid levels involved. So above
 * max(sea level, highest preliminary surface within 32 blocks) + a margin, vanilla returns air too. The surface is
 * sampled every 16 blocks, and the 40-block margin covers what can rise between samples.
 */
@Mixin(Aquifer.NoiseBasedAquifer.class)
public abstract class NoiseBasedAquiferMixin {
    @Unique
    private static final int OROGENY$SPACING = 16;
    @Unique
    private static final int OROGENY$REACH = 32;
    @Unique
    private static final int OROGENY$MARGIN = 40;
    /** -Dorogeny.aquiferShortcut=false turns it off (used to check that it changes no block). */
    @Unique
    private static final boolean OROGENY$ENABLED = !"false".equals(System.getProperty("orogeny.aquiferShortcut"));

    @Shadow
    @Final
    private NoiseChunk noiseChunk;
    @Shadow
    @Final
    private Aquifer.FluidPicker globalFluidPicker;
    @Shadow
    @Final
    protected int minGridX;
    @Shadow
    @Final
    protected int minGridZ;
    @Shadow
    protected boolean shouldScheduleFluidUpdate;

    @Unique
    private int orogeny$openAirAbove = Integer.MIN_VALUE;

    @Inject(method = "computeSubstance", at = @At("HEAD"), cancellable = true)
    private void orogeny$skipOpenAir(DensityFunction.FunctionContext context, double substance,
                                     CallbackInfoReturnable<BlockState> cir) {
        if (substance > 0.0 || !OROGENY$ENABLED) return;
        if (orogeny$openAirAbove == Integer.MIN_VALUE) orogeny$openAirAbove = orogeny$computeOpenAir();
        if (context.blockY() > orogeny$openAirAbove) {
            shouldScheduleFluidUpdate = false;
            cir.setReturnValue(Blocks.AIR.defaultBlockState());
        }
    }

    @Unique
    private int orogeny$computeOpenAir() {
        // minGrid* is one aquifer cell (16 blocks) before the chunk
        int minX = (minGridX + 1) * 16;
        int minZ = (minGridZ + 1) * 16;
        int highest = globalFluidPicker.computeFluid(minX, 1 << 20, minZ).fluidLevel;
        for (int x = minX - OROGENY$REACH; x <= minX + 16 + OROGENY$REACH; x += OROGENY$SPACING) {
            for (int z = minZ - OROGENY$REACH; z <= minZ + 16 + OROGENY$REACH; z += OROGENY$SPACING) {
                highest = Math.max(highest, noiseChunk.preliminarySurfaceLevel(x, z));
            }
        }
        return highest + OROGENY$MARGIN;
    }
}
