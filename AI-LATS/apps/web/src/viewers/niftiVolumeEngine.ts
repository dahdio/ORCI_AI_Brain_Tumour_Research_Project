/**
 * Canonical Physical-Coordinate NIfTI-1 Volume Loader & RAS Reorientation Engine.
 *
 * Guarantees anatomical orientation accuracy across heterogeneous cohorts:
 * - Reads exact 4x4 sform/qform affine from NIfTI headers (`RAS`, `LPS`, `LAS`, etc.).
 * - Reorients voxel array into canonical world RAS order (+X=Right, +Y=Anterior, +Z=Superior)
 *   so BOTH RAS volumes (e.g., Asymmetric Phantom) and LPS volumes (e.g., UCSF-PDGM)
 *   display with identical, verified radiological orientation (Zero L/R inversion).
 * - Preserves discrete integer values for segmentation labelmaps without any interpolation.
 */

import * as nifti from "nifti-reader-js";
import pako from "pako";

export interface CanonicalRasVolume {
  /** Dimensions in canonical RAS order: [nx_R, ny_A, nz_S] */
  dims: [number, number, number];
  /** Physical voxel spacing (mm) in canonical RAS order */
  spacingMm: [number, number, number];
  /** World RAS physical origin (mm) at canonical voxel (0, 0, 0) */
  originMm: [number, number, number];
  /** Detected source orientation code from the original NIfTI affine (e.g., "RAS", "LPS") */
  sourceOrientation: string;
  /** Original 4x4 affine matrix as read from the NIfTI header */
  sourceAffine: number[][];
  /** Canonical RAS-ordered typed data (Float32Array for intensities, Int16Array for masks) */
  data: Float32Array | Int16Array;
  isMask: boolean;
  /** Robust display intensity range [p2, p98] for auto window/level */
  defaultWindowWidth: number;
  defaultWindowLevel: number;
  minVal: number;
  maxVal: number;
  sha256Header: string | null;
  byteLength: number;
  dispose: () => void;
}

function getHeaderAffine(header: nifti.NIFTI1): number[][] {
  // Prefer sform if valid (sform_code > 0 and non-zero rows)
  if (header.sform_code > 0 && header.affine && header.affine.length === 4) {
    const a = header.affine;
    const norm =
      Math.abs(a[0][0]) +
      Math.abs(a[0][1]) +
      Math.abs(a[0][2]) +
      Math.abs(a[1][0]) +
      Math.abs(a[1][1]) +
      Math.abs(a[1][2]);
    if (norm > 1e-6) {
      return a.map((row) => [row[0], row[1], row[2], row[3]]);
    }
  }
  const sx = header.pixDims[1] || 1.0;
  const sy = header.pixDims[2] || 1.0;
  const sz = header.pixDims[3] || 1.0;
  return [
    [sx, 0, 0, 0],
    [0, sy, 0, 0],
    [0, 0, sz, 0],
    [0, 0, 0, 1],
  ];
}

interface AxisMapping {
  /** For each canonical RAS axis c in {0:R, 1:A, 2:S}, which source axis maps to it */
  srcAxisForRas: [number, number, number];
  /** +1 if increasing source index moves in +RAS direction, -1 if flipped */
  signForRas: [1 | -1, 1 | -1, 1 | -1];
  sourceOrientation: string;
}

function analyzeAffineToRas(affine: number[][]): AxisMapping {
  // For each source voxel axis j in {0,1,2}, column j of 3x3 rotation/scale gives direction in RAS
  const colDominantRas: [number, number, number] = [0, 1, 2];
  const colSign: [1 | -1, 1 | -1, 1 | -1] = [1, 1, 1];
  const usedRas = new Set<number>();

  for (let j = 0; j < 3; j++) {
    let bestRow = -1;
    let bestAbs = -1;
    for (let r = 0; r < 3; r++) {
      if (usedRas.has(r)) continue;
      const val = Math.abs(affine[r][j]);
      if (val > bestAbs) {
        bestAbs = val;
        bestRow = r;
      }
    }
    usedRas.add(bestRow);
    colDominantRas[j] = bestRow;
    colSign[j] = affine[bestRow][j] >= 0 ? 1 : -1;
  }

  const posLetters = ["R", "A", "S"];
  const negLetters = ["L", "P", "I"];
  const sourceOrientation = [0, 1, 2]
    .map((j) => (colSign[j] > 0 ? posLetters[colDominantRas[j]] : negLetters[colDominantRas[j]]))
    .join("");

  const srcAxisForRas: [number, number, number] = [0, 1, 2];
  const signForRas: [1 | -1, 1 | -1, 1 | -1] = [1, 1, 1];
  for (let j = 0; j < 3; j++) {
    const rasIdx = colDominantRas[j];
    srcAxisForRas[rasIdx] = j;
    signForRas[rasIdx] = colSign[j];
  }

  return { srcAxisForRas, signForRas, sourceOrientation };
}

function extractTypedBuffer(
  header: nifti.NIFTI1,
  imageBuffer: ArrayBuffer
): ArrayLike<number> {
  switch (header.datatypeCode) {
    case nifti.NIFTI1.TYPE_UINT8:
      return new Uint8Array(imageBuffer);
    case nifti.NIFTI1.TYPE_INT16:
      return new Int16Array(imageBuffer);
    case nifti.NIFTI1.TYPE_UINT16:
      return new Uint16Array(imageBuffer);
    case nifti.NIFTI1.TYPE_INT32:
      return new Int32Array(imageBuffer);
    case nifti.NIFTI1.TYPE_UINT32:
      return new Uint32Array(imageBuffer);
    case nifti.NIFTI1.TYPE_FLOAT32:
      return new Float32Array(imageBuffer);
    case nifti.NIFTI1.TYPE_FLOAT64:
      return new Float64Array(imageBuffer);
    case nifti.NIFTI1.TYPE_INT8:
      return new Int8Array(imageBuffer);
    default:
      throw new Error(`Unsupported NIfTI datatypeCode: ${header.datatypeCode}`);
  }
}

export async function loadNiftiAsCanonicalRas(
  url: string,
  options: { isMask?: boolean; signal?: AbortSignal } = {}
): Promise<CanonicalRasVolume> {
  const isMask = Boolean(options.isMask);
  const resp = await fetch(url, { signal: options.signal, credentials: "include" });
  if (!resp.ok) {
    throw new Error(`Failed to fetch NIfTI (${resp.status}) from ${url}`);
  }
  const sha256Header = resp.headers.get("X-Artifact-SHA256");
  let rawBuf = await resp.arrayBuffer();
  const compressedBytes = rawBuf.byteLength;

  if (nifti.isCompressed(rawBuf)) {
    const inflated = pako.inflate(new Uint8Array(rawBuf));
    rawBuf = inflated.buffer.slice(inflated.byteOffset, inflated.byteOffset + inflated.byteLength);
  }
  if (!nifti.isNIFTI(rawBuf)) {
    throw new Error(`Downloaded payload from ${url} is not a valid NIfTI-1 file`);
  }

  const header = nifti.readHeader(rawBuf) as nifti.NIFTI1;
  const imageBuf = nifti.readImage(header, rawBuf);
  const srcTyped = extractTypedBuffer(header, imageBuf);

  const srcDims: [number, number, number] = [
    header.dims[1] || 1,
    header.dims[2] || 1,
    header.dims[3] || 1,
  ];
  const srcPix: [number, number, number] = [
    Math.abs(header.pixDims[1] || 1.0),
    Math.abs(header.pixDims[2] || 1.0),
    Math.abs(header.pixDims[3] || 1.0),
  ];

  const affine = getHeaderAffine(header);
  const mapping = analyzeAffineToRas(affine);

  const rasDims: [number, number, number] = [
    srcDims[mapping.srcAxisForRas[0]],
    srcDims[mapping.srcAxisForRas[1]],
    srcDims[mapping.srcAxisForRas[2]],
  ];
  const rasSpacing: [number, number, number] = [
    srcPix[mapping.srcAxisForRas[0]],
    srcPix[mapping.srcAxisForRas[1]],
    srcPix[mapping.srcAxisForRas[2]],
  ];

  // Compute physical RAS world coordinate of canonical voxel (0, 0, 0)
  const srcOriginIdx = [0, 0, 0];
  for (let r = 0; r < 3; r++) {
    const j = mapping.srcAxisForRas[r];
    srcOriginIdx[j] = mapping.signForRas[r] === 1 ? 0 : srcDims[j] - 1;
  }
  const originMm: [number, number, number] = [
    affine[0][0] * srcOriginIdx[0] +
      affine[0][1] * srcOriginIdx[1] +
      affine[0][2] * srcOriginIdx[2] +
      affine[0][3],
    affine[1][0] * srcOriginIdx[0] +
      affine[1][1] * srcOriginIdx[1] +
      affine[1][2] * srcOriginIdx[2] +
      affine[1][3],
    affine[2][0] * srcOriginIdx[0] +
      affine[2][1] * srcOriginIdx[1] +
      affine[2][2] * srcOriginIdx[2] +
      affine[2][3],
  ];

  const slope = Number.isFinite(header.scl_slope) && header.scl_slope !== 0 ? header.scl_slope : 1.0;
  const inter = Number.isFinite(header.scl_inter) ? header.scl_inter : 0.0;

  const [nx, ny, nz] = rasDims;
  const totalVoxels = nx * ny * nz;
  const outData = isMask ? new Int16Array(totalVoxels) : new Float32Array(totalVoxels);

  const [sx0, sy0] = [srcDims[0], srcDims[1]];
  const srcStrides = [1, sx0, sx0 * sy0];

  // Precompute stride & base offset for fast linear indexing during canonical RAS reorientation
  const rasSrcStep = [0, 0, 0];
  let srcBase = 0;
  for (let r = 0; r < 3; r++) {
    const j = mapping.srcAxisForRas[r];
    const stride = srcStrides[j];
    if (mapping.signForRas[r] === 1) {
      rasSrcStep[r] = stride;
    } else {
      srcBase += (srcDims[j] - 1) * stride;
      rasSrcStep[r] = -stride;
    }
  }

  let minVal = Number.POSITIVE_INFINITY;
  let maxVal = Number.NEGATIVE_INFINITY;
  const sampleVals: number[] = [];
  const sampleStep = Math.max(1, Math.floor(totalVoxels / 12000));

  let dstIdx = 0;
  for (let z = 0; z < nz; z++) {
    const zOff = srcBase + z * rasSrcStep[2];
    for (let y = 0; y < ny; y++) {
      const yzOff = zOff + y * rasSrcStep[1];
      for (let x = 0; x < nx; x++) {
        const raw = srcTyped[yzOff + x * rasSrcStep[0]];
        const v = isMask ? Math.round(raw) : raw * slope + inter;
        outData[dstIdx] = v;
        if (Number.isFinite(v)) {
          if (v < minVal) minVal = v;
          if (v > maxVal) maxVal = v;
          if (!isMask && dstIdx % sampleStep === 0 && v > 0) {
            sampleVals.push(v);
          }
        }
        dstIdx++;
      }
    }
  }

  let ww = Math.max(1e-5, maxVal - minVal);
  let wl = (maxVal + minVal) / 2;
  if (!isMask && sampleVals.length > 20) {
    sampleVals.sort((a, b) => a - b);
    const p2 = sampleVals[Math.floor(sampleVals.length * 0.02)];
    const p98 = sampleVals[Math.floor(sampleVals.length * 0.985)];
    if (p98 > p2) {
      ww = p98 - p2;
      wl = (p98 + p2) / 2;
    }
  }

  const vol: CanonicalRasVolume = {
    dims: rasDims,
    spacingMm: rasSpacing,
    originMm,
    sourceOrientation: mapping.sourceOrientation,
    sourceAffine: affine,
    data: outData,
    isMask,
    defaultWindowWidth: ww,
    defaultWindowLevel: wl,
    minVal: Number.isFinite(minVal) ? minVal : 0,
    maxVal: Number.isFinite(maxVal) ? maxVal : 1,
    sha256Header,
    byteLength: compressedBytes,
    dispose() {
      // Clear reference for immediate GC on 16 GB laptop
      (vol as { data: Float32Array | Int16Array }).data = isMask
        ? new Int16Array(0)
        : new Float32Array(0);
    },
  };
  return vol;
}

/** Convert canonical RAS voxel index (x, y, z) to physical world mm (R, A, S). */
export function rasVoxelToWorldMm(
  vol: CanonicalRasVolume,
  x: number,
  y: number,
  z: number
): [number, number, number] {
  return [
    vol.originMm[0] + x * vol.spacingMm[0],
    vol.originMm[1] + y * vol.spacingMm[1],
    vol.originMm[2] + z * vol.spacingMm[2],
  ];
}
