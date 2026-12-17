% AI-LATS Phase 7 — Validate Python-generated matRad v3.2.3 (.mat) structure bundle in GNU Octave
% Usage:
%   octave --no-gui --eval "addpath('/path/to/octave'); validate_ailats_mat('/path/to/input.mat');"

function ok = validate_ailats_mat(mat_file_path)
  fprintf('[AI-LATS] Validating matRad input bundle: %s\n', mat_file_path);
  data = load(mat_file_path);

  assert(isfield(data, 'ct'), 'Missing required struct: ct');
  assert(isfield(data, 'cst'), 'Missing required cell array: cst');
  assert(isfield(data, 'ailats_pln_cfg'), 'Missing required struct: ailats_pln_cfg');

  ct = data.ct;
  cst = data.cst;

  assert(isfield(ct, 'cubeHU') && iscell(ct.cubeHU), 'ct.cubeHU must be a cell array');
  cube = ct.cubeHU{1};
  assert(ndims(cube) == 3, 'ct.cubeHU{1} must be 3D [Y, X, Z]');
  assert(all(isfinite(cube(:))), 'ct.cubeHU{1} contains NaN or Inf');
  assert(isequal(size(cube), double(ct.cubeDim)), 'ct.cubeDim does not match size(ct.cubeHU{1})');

  n_vox = numel(cube);
  assert(n_vox < 2147483647, 'CT voxel count exceeds 32-bit GNU Octave indexing limit');

  assert(iscell(cst) && size(cst, 2) == 6, 'cst must be an N x 6 cell array');
  n_struct = size(cst, 1);
  assert(n_struct >= 2, 'cst must contain at least BODY and one target structure');

  has_target = false;
  for i = 1:n_struct
    s_name = cst{i, 2};
    s_type = cst{i, 3};
    idx_vec = cst{i, 4}{1};
    if strcmpi(s_type, 'TARGET')
      has_target = true;
    end
    if ~isempty(idx_vec)
      assert(min(idx_vec) >= 1 && max(idx_vec) <= n_vox, ...
             sprintf('Structure %s has out-of-bounds 1-based linear indices', s_name));
    end
    fprintf('  [CST %02d] %-16s | %-8s | voxels=%d\n', i, s_name, s_type, numel(idx_vec));
  end
  assert(has_target, 'cst contains no TARGET structure');

  fprintf('[AI-LATS] VALIDATION PASSED: cubeDim=[%d %d %d], totalVoxels=%d, structures=%d\n', ...
          size(cube, 1), size(cube, 2), size(cube, 3), n_vox, n_struct);
  ok = true;
end
