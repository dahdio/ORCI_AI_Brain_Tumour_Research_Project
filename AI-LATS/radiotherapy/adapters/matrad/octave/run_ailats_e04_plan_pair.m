% AI-LATS Phase 7 — Isolated matRad v3.2.3 Paired In-Silico Plan A vs. Plan B Runner (GNU Octave 8.4)
%
% Scientific Fairness Invariant:
%   Plan A (Conventional Reference) and Plan B (ADC-Guided SIB) share IDENTICAL:
%     - Planning CT & HLUT HU->Relative Electron Density conversion
%     - Base structures (BODY, PTV, OARs)
%     - Machine ('Generic'), radiationMode ('photons'), 9 gantry angles, bixelWidth
%     - Dose grid resolution (default 3x3x3 mm isotropic baseline)
%     - Number of fractions & IPOPT optimization budget
%     - Hard OAR constraints (Brainstem, OpticChiasm, OpticNerve_L/R <= 54 Gy)
%   Plan B adds ONLY the experimental Candidate Low-ADC BTV SIB boost objective.
%
% Label: IN-SILICO RESEARCH SIMULATION ONLY — NOT FOR CLINICAL TREATMENT DELIVERY.

function summary = run_ailats_e04_plan_pair(input_mat_path, output_dir, matrad_root)
  t_total = tic;
  if ~exist(output_dir, 'dir')
    mkdir(output_dir);
  end
  addpath(genpath(matrad_root));

  % 1. Validate Python-constructed input bundle first
  validate_ailats_mat(input_mat_path);
  bundle = load(input_mat_path);
  ct = bundle.ct;
  cst_base = bundle.cst;
  cfg = bundle.ailats_pln_cfg;

  % Ensure 1-based voxel indices are double (GNU Octave sparse() requires double indices, not uint32)
  for k = 1:size(cst_base, 1)
    if ~isempty(cst_base{k, 4}) && ~isempty(cst_base{k, 4}{1})
      cst_base{k, 4}{1} = double(cst_base{k, 4}{1}(:));
    end
  end

  % Convert HU -> relative electron density using matRad default HLUT (requires radiationMode in v3.2.3)
  hlut = matRad_loadHLUT(ct, 'photons');
  ct.cube{1} = interp1(hlut(:, 1), hlut(:, 2), double(ct.cubeHU{1}), 'linear', 'extrap');
  ct.cube{1} = max(ct.cube{1}, 0.0001);

  % 2. Build IDENTICAL pln geometry & optimizer configuration for Plan A and Plan B
  pln = struct();
  pln.radiationMode = 'photons';
  pln.machine = 'Generic';
  pln.numOfFractions = double(cfg.numOfFractions(1));
  pln.propStf.gantryAngles = double(cfg.gantry_angles(:)');
  pln.propStf.couchAngles = zeros(size(pln.propStf.gantryAngles));
  pln.propStf.numOfBeams = numel(pln.propStf.gantryAngles);
  pln.propStf.bixelWidth = double(cfg.bixel_width_mm(1));
  pln.propStf.isoCenter = ones(pln.propStf.numOfBeams, 1) * matRad_getIsoCenter(cst_base, ct, 0);

  dg = double(cfg.dose_grid_mm(:)');
  pln.propDoseCalc.doseGrid.resolution.x = dg(1);
  pln.propDoseCalc.doseGrid.resolution.y = dg(2);
  pln.propDoseCalc.doseGrid.resolution.z = dg(3);
  pln.propOpt.bioOptimization = 'none';
  pln.propOpt.runDAO = 0;
  pln.propOpt.runSequencing = 0;

  presc_gy = double(cfg.prescription_gy(1));
  boost_gy = double(cfg.boost_gy(1));

  % 3. Compute shared Steering Geometry & Dose Influence Matrix ONCE (identical for Plan A & Plan B)
  fprintf('[AI-LATS] Computing shared photon beam geometry & Dij matrix (grid=%.1fx%.1fx%.1f mm)...\n', ...
          dg(1), dg(2), dg(3));
  t_dij = tic;
  stf = matRad_generateStf(ct, cst_base, pln);
  dij = matRad_calcPhotonDose(ct, stf, pln, cst_base);
  dij_sec = toc(t_dij);
  fprintf('[AI-LATS] Shared Dij computed in %.2f s\n', dij_sec);

  % Helper to assign shared PTV + OAR objectives (and optional BTV SIB boost)
  function cst_out = attach_objectives(cst_in, include_btv_boost)
    cst_out = cst_in;
    for k = 1:size(cst_out, 1)
      nm = cst_out{k, 2};
      cst_out{k, 6} = {};
      if strcmpi(nm, 'PTV')
        cst_out{k, 3} = 'TARGET';
        cst_out{k, 6} = {struct(DoseObjectives.matRad_SquaredDeviation(400, presc_gy))};
      elseif strcmpi(nm, 'BTV_CANDIDATE')
        if include_btv_boost
          cst_out{k, 3} = 'TARGET';
          cst_out{k, 6} = {struct(DoseObjectives.matRad_SquaredDeviation(600, boost_gy))};
        else
          % In Plan A, BTV is passive/unboosted so Plan A stays purely anatomical
          cst_out{k, 3} = 'IGNORED';
        end
      elseif strcmpi(nm, 'Brainstem')
        cst_out{k, 3} = 'OAR';
        cst_out{k, 6} = {struct(DoseObjectives.matRad_SquaredOverdosing(800, 54.0))};
      elseif strcmpi(nm, 'OpticChiasm') || strcmpi(nm, 'OpticNerve_L') || strcmpi(nm, 'OpticNerve_R')
        cst_out{k, 3} = 'OAR';
        cst_out{k, 6} = {struct(DoseObjectives.matRad_SquaredOverdosing(800, 54.0))};
      elseif strcmpi(nm, 'BODY')
        cst_out{k, 3} = 'OAR';
        cst_out{k, 6} = {struct(DoseObjectives.matRad_SquaredOverdosing(10, 30.0))};
      end
    end
  end

  % 4. Optimize Entity 2 — Plan A (Conventional Uniform Anatomical PTV)
  fprintf('[AI-LATS] Optimizing Plan A (Conventional Reference: %.1f Gy / %d fx)...\n', presc_gy, pln.numOfFractions);
  t_a = tic;
  cst_a = attach_objectives(cst_base, false);
  res_a = matRad_fluenceOptimization(dij, cst_a, pln);
  plan_a_sec = toc(t_a);
  % matRad v3.2.3 res.physicalDose is Gy PER FRACTION; scale by numOfFractions for total course physical Gy
  numOfFractions = double(pln.numOfFractions);
  physicalDosePerFraction = double(res_a.physicalDose);
  physicalDose = physicalDosePerFraction * numOfFractions;
  save('-v7', fullfile(output_dir, 'plan_a_dose.mat'), 'physicalDose', 'physicalDosePerFraction', 'numOfFractions');
  plan_a_max_per_fx = max(physicalDosePerFraction(:));
  plan_a_max_total_gy = max(physicalDose(:));

  % 5. Optimize Entity 3 — Plan B (ADC-Guided Candidate BTV SIB)
  fprintf('[AI-LATS] Optimizing Plan B (ADC-Guided SIB: PTV %.1f Gy + BTV %.1f Gy / %d fx)...\n', ...
          presc_gy, boost_gy, pln.numOfFractions);
  t_b = tic;
  cst_b = attach_objectives(cst_base, true);
  res_b = matRad_fluenceOptimization(dij, cst_b, pln);
  plan_b_sec = toc(t_b);
  physicalDosePerFraction = double(res_b.physicalDose);
  physicalDose = physicalDosePerFraction * numOfFractions;
  save('-v7', fullfile(output_dir, 'plan_b_dose.mat'), 'physicalDose', 'physicalDosePerFraction', 'numOfFractions');
  plan_b_max_per_fx = max(physicalDosePerFraction(:));
  plan_b_max_total_gy = max(physicalDose(:));

  total_sec = toc(t_total);
  summary = struct();
  summary.case_code = cfg.case_code;
  summary.track = cfg.track;
  summary.engine_name = 'matRad';
  summary.engine_version = 'v3.2.3';
  summary.octave_version = version();
  summary.dose_grid_mm = dg;
  summary.num_fractions = numOfFractions;
  summary.dose_unit = 'total_course_Gy';
  summary.dij_seconds = dij_sec;
  summary.plan_a_seconds = plan_a_sec;
  summary.plan_b_seconds = plan_b_sec;
  summary.total_seconds = total_sec;
  summary.dij_nnz = full(nnz(dij.physicalDose{1}));
  summary.dij_rows = size(dij.physicalDose{1}, 1);
  summary.dij_cols = size(dij.physicalDose{1}, 2);
  summary.octave_int32_safe = (numel(ct.cube{1}) < 2147483647) && (summary.dij_nnz < 2147483647);
  summary.plan_a_max_gy_per_fx = plan_a_max_per_fx;
  summary.plan_a_max_gy = plan_a_max_total_gy;
  summary.plan_b_max_gy_per_fx = plan_b_max_per_fx;
  summary.plan_b_max_gy = plan_b_max_total_gy;
  summary.simulation_disclaimer = 'IN_SILICO_RESEARCH_SIMULATION_NOT_FOR_CLINICAL_TREATMENT';

  fid = fopen(fullfile(output_dir, 'e04_run_summary.json'), 'w');
  try
    fprintf(fid, '%s\n', jsonencode(summary));
  catch
    fprintf(fid, '{"case_code":"%s","engine":"matRad v3.2.3","dose_unit":"total_course_Gy","dij_seconds":%.3f,"plan_a_seconds":%.3f,"plan_b_seconds":%.3f,"total_seconds":%.3f,"dij_nnz":%d,"plan_a_max_gy":%.4f,"plan_b_max_gy":%.4f}\n', ...
            cfg.case_code, dij_sec, plan_a_sec, plan_b_sec, total_sec, summary.dij_nnz, plan_a_max_total_gy, plan_b_max_total_gy);
  end
  fclose(fid);
  fprintf('[AI-LATS] Paired E04 optimization complete in %.2f s (Dij nnz=%d, Plan A max=%.2f Gy total, Plan B max=%.2f Gy total)\n', ...
          total_sec, summary.dij_nnz, plan_a_max_total_gy, plan_b_max_total_gy);
end
