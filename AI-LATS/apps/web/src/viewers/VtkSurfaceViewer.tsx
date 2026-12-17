import React, { useEffect, useRef, useState } from "react";
import "@kitware/vtk.js/Rendering/Profiles/Geometry";
import vtkGenericRenderWindow from "@kitware/vtk.js/Rendering/Misc/GenericRenderWindow";
import vtkActor from "@kitware/vtk.js/Rendering/Core/Actor";
import vtkMapper from "@kitware/vtk.js/Rendering/Core/Mapper";
import vtkPolyData from "@kitware/vtk.js/Common/DataModel/PolyData";
import { Box, Eye, EyeOff, RotateCcw } from "lucide-react";

export interface SurfaceMeshPayload {
  name: string;
  vertex_count: number;
  triangle_count: number;
  points: number[];
  polys: number[];
  bounds_world_mm?: number[];
}

interface VtkSurfaceViewerProps {
  tumourMesh: SurfaceMeshPayload | null;
  btvMesh: SurfaceMeshPayload | null;
}

function buildActorFromMesh(
  mesh: SurfaceMeshPayload,
  colorRgb: [number, number, number],
  opacity: number
) {
  const polydata = vtkPolyData.newInstance();
  polydata.getPoints().setData(Float32Array.from(mesh.points), 3);
  polydata.getPolys().setData(Uint32Array.from(mesh.polys));

  const mapper = vtkMapper.newInstance();
  mapper.setInputData(polydata);

  const actor = vtkActor.newInstance();
  actor.setMapper(mapper);
  actor.getProperty().setColor(colorRgb[0], colorRgb[1], colorRgb[2]);
  actor.getProperty().setOpacity(opacity);
  actor.getProperty().setSpecular(0.25);
  actor.getProperty().setSpecularPower(20);
  return { polydata, mapper, actor };
}

/**
 * Interactive VTK.js 3D Surface Viewer for Tumour Domain & Candidate Imaging-Derived BTV.
 * Strictly disposes WebGL resources on unmount to protect 16 GB Windows laptops.
 */
export const VtkSurfaceViewer: React.FC<VtkSurfaceViewerProps> = ({ tumourMesh, btvMesh }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const grwRef = useRef<ReturnType<typeof vtkGenericRenderWindow.newInstance> | null>(null);
  const tumourActorRef = useRef<ReturnType<typeof vtkActor.newInstance> | null>(null);
  const btvActorRef = useRef<ReturnType<typeof vtkActor.newInstance> | null>(null);

  const [showTumour, setShowTumour] = useState(true);
  const [showBtv, setShowBtv] = useState(true);
  const [tumourOpacity, setTumourOpacity] = useState(0.26);
  const [webglError, setWebglError] = useState<string | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || (!tumourMesh?.points.length && !btvMesh?.points.length)) return;

    setWebglError(null);
    let grw: ReturnType<typeof vtkGenericRenderWindow.newInstance> | null = null;
    const disposables: Array<{ delete: () => void }> = [];

    try {
      grw = vtkGenericRenderWindow.newInstance({
        background: [0.027, 0.051, 0.078], // #070D14 dark imaging canvas
      });
      grw.setContainer(container);
      grw.resize();
      grwRef.current = grw;

      const renderer = grw.getRenderer();
      const renderWindow = grw.getRenderWindow();

      if (tumourMesh && tumourMesh.points.length > 0) {
        const built = buildActorFromMesh(tumourMesh, [0.22, 0.74, 0.97], tumourOpacity);
        renderer.addActor(built.actor);
        tumourActorRef.current = built.actor;
        disposables.push(built.actor, built.mapper, built.polydata);
      }

      if (btvMesh && btvMesh.points.length > 0) {
        const built = buildActorFromMesh(btvMesh, [0.96, 0.45, 0.09], 0.92);
        renderer.addActor(built.actor);
        btvActorRef.current = built.actor;
        disposables.push(built.actor, built.mapper, built.polydata);
      }

      renderer.resetCamera();
      renderer.getActiveCamera().azimuth(28);
      renderer.getActiveCamera().elevation(18);
      renderer.resetCameraClippingRange();
      renderWindow.render();
    } catch (err) {
      setWebglError(err instanceof Error ? err.message : "WebGL 3D context unavailable");
    }

    const onResize = () => grwRef.current?.resize();
    window.addEventListener("resize", onResize);

    return () => {
      window.removeEventListener("resize", onResize);
      tumourActorRef.current = null;
      btvActorRef.current = null;
      disposables.forEach((d) => {
        try {
          d.delete();
        } catch {
          // ignore
        }
      });
      try {
        grw?.setContainer(null as unknown as HTMLElement);
        grw?.delete();
      } catch {
        // ignore
      }
      grwRef.current = null;
    };
  }, [tumourMesh, btvMesh]);

  // Live visibility & opacity toggles without re-uploading meshes
  useEffect(() => {
    if (tumourActorRef.current) {
      tumourActorRef.current.setVisibility(showTumour);
      tumourActorRef.current.getProperty().setOpacity(tumourOpacity);
    }
    if (btvActorRef.current) {
      btvActorRef.current.setVisibility(showBtv);
    }
    grwRef.current?.getRenderWindow().render();
  }, [showTumour, showBtv, tumourOpacity]);

  const handleResetCamera = () => {
    const grw = grwRef.current;
    if (!grw) return;
    grw.getRenderer().resetCamera();
    grw.getRenderWindow().render();
  };

  return (
    <div className="flex flex-col rounded-2xl overflow-hidden border border-[#223447] bg-[#070D14] text-[#E2ECF5] shadow-lg">
      {/* Dark 3D Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-[#131F2B] border-b border-[#223447] px-3 py-2 text-xs">
        <div className="flex items-center gap-2">
          <Box className="h-4 w-4 text-[#4FD1C5]" />
          <span className="font-semibold">VTK.js 3D Surface Reconstruction</span>
          <span className="rounded-md bg-[#0E1722] px-2 py-0.5 text-[10px] font-mono-tech text-[#A7BAC8] border border-[#223447]">
            Display Mesh Derivative · Not Voxel Truth
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowTumour((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium cursor-pointer ${
              showTumour ? "bg-[#1F3A4D] text-[#38BDF8]" : "bg-[#1C2C3C] text-[#A7BAC8]"
            }`}
          >
            {showTumour ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
            <span>Tumour Shell</span>
          </button>
          <button
            type="button"
            onClick={() => setShowBtv((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium cursor-pointer ${
              showBtv ? "bg-[#3B2618] text-[#FB923C]" : "bg-[#1C2C3C] text-[#A7BAC8]"
            }`}
          >
            {showBtv ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
            <span>Candidate BTV</span>
          </button>
          <label className="flex items-center gap-1 text-[11px] text-[#A7BAC8]">
            <span>Shell α:</span>
            <input
              type="range"
              min={0.08}
              max={0.75}
              step={0.02}
              value={tumourOpacity}
              onChange={(e) => setTumourOpacity(Number(e.target.value))}
              className="w-16 accent-[#167D83]"
            />
          </label>
          <button
            type="button"
            onClick={handleResetCamera}
            className="inline-flex items-center gap-1 rounded-lg bg-[#1C2C3C] px-2 py-1 text-[11px] text-[#A7BAC8] hover:text-white cursor-pointer"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Reset</span>
          </button>
        </div>
      </div>

      {/* 3D WebGL Canvas */}
      <div className="relative h-[370px] w-full">
        {webglError ? (
          <div className="flex h-full items-center justify-center p-6 text-center text-xs text-[#FECACA]">
            VTK.js WebGL context could not initialize: {webglError}
          </div>
        ) : (
          <div data-testid="vtk-3d-canvas" ref={containerRef} className="h-full w-full" />
        )}
      </div>

      {/* Footer Geometry Stats */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-[#131F2B] border-t border-[#223447] px-3 py-1.5 text-[11px] font-mono-tech text-[#A7BAC8]">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-[#38BDF8]" />
            Tumour: {tumourMesh?.triangle_count ?? 0} tris
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-[#F97316]" />
            Candidate Low-ADC BTV: {btvMesh?.triangle_count ?? 0} tris
          </span>
        </div>
        <span>Drag: Orbit · Wheel: Zoom · Physical RAS mm</span>
      </div>
    </div>
  );
};
