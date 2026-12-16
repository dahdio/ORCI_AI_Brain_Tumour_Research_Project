/**
 * Cornerstone3D (@cornerstonejs/core) initialization and strict WebGL/cache disposal guard.
 *
 * Memory policy for 16 GB Windows laptops (Intel UHD integrated graphics):
 * - Caps Cornerstone cache strictly at 256 MB (never lets multiple 3D MRI volumes accumulate).
 * - Purges Cornerstone volume/image cache immediately on viewer unmount so WebGL textures
 *   and typed arrays are reclaimed deterministically.
 */

import * as cornerstone from "@cornerstonejs/core";

export interface CornerstoneRuntimeStatus {
  initialized: boolean;
  cacheMaxMb: number;
  gpuTierMode: string;
  error?: string;
}

let initPromise: Promise<CornerstoneRuntimeStatus> | null = null;
let cachedStatus: CornerstoneRuntimeStatus = {
  initialized: false,
  cacheMaxMb: 256,
  gpuTierMode: "initializing",
};

export function ensureCornerstoneInitialized(): Promise<CornerstoneRuntimeStatus> {
  if (initPromise) return initPromise;
  initPromise = (async () => {
    try {
      await cornerstone.init();
      // Hard 256 MB cap to protect 16 GB Windows laptops
      cornerstone.cache.setMaxCacheSize(256 * 1024 * 1024);
      cachedStatus = {
        initialized: true,
        cacheMaxMb: 256,
        gpuTierMode: cornerstone.getShouldUseCPURendering() ? "CPU-safe" : "WebGL-accelerated",
      };
    } catch (err) {
      cachedStatus = {
        initialized: false,
        cacheMaxMb: 256,
        gpuTierMode: "Canvas2D-fallback",
        error: err instanceof Error ? err.message : String(err),
      };
    }
    return cachedStatus;
  })();
  return initPromise;
}

export function getCornerstoneStatus(): CornerstoneRuntimeStatus {
  return cachedStatus;
}

/** Purge all Cornerstone3D cached volumes and textures on unmount to prevent RAM/VRAM leaks. */
export function disposeCornerstoneResources(): void {
  try {
    cornerstone.cache.purgeCache();
  } catch {
    // Safe no-op if Cornerstone was not initialized in this session
  }
}
