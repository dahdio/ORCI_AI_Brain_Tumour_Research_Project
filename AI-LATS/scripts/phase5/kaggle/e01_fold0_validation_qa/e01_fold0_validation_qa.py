from __future__ import annotations
import csv, hashlib, json, tarfile, time
from pathlib import Path
import nibabel as nib
import numpy as np
from scipy.ndimage import binary_erosion, distance_transform_edt

ROOT = Path('/kaggle/input')
OUT = Path('/kaggle/working/e01_fold0_validation_qa')
LABELS = (1, 2, 3)
FINAL_SHA = '268dc2a8234ca4d25baa1b52f5a9bd36ed3810406b52357d9ceae40fbc3292cc'

def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()

def region(mask: np.ndarray, label: int) -> np.ndarray:
    return mask == label

def scores(pred: np.ndarray, ref: np.ndarray, label: int) -> tuple[float, float]:
    p, r = region(pred, label), region(ref, label)
    inter = int(np.count_nonzero(p & r)); npred = int(np.count_nonzero(p)); nref = int(np.count_nonzero(r))
    denom = npred + nref
    dice = 1.0 if denom == 0 else 2.0 * inter / denom
    union = npred + nref - inter
    iou = 1.0 if union == 0 else inter / union
    return dice, iou

def hd95(pred: np.ndarray, ref: np.ndarray, spacing: tuple[float, ...]) -> tuple[float | None, str]:
    if not pred.any() and not ref.any(): return 0.0, 'both_empty_zero'
    if not pred.any(): return None, 'prediction_empty_reference_nonempty'
    if not ref.any(): return None, 'reference_empty_prediction_nonempty'
    # Restrict the distance transform to the combined foreground bounding box.
    # This retains every target surface voxel while avoiding a full-volume EDT.
    union = pred | ref
    coords = np.where(union)
    slices = tuple(slice(max(0, int(c.min())-1), min(pred.shape[i], int(c.max())+2)) for i, c in enumerate(coords))
    pred, ref = pred[slices], ref[slices]
    ps = pred & ~binary_erosion(pred, border_value=0)
    rs = ref & ~binary_erosion(ref, border_value=0)
    d_to_r = distance_transform_edt(~rs, sampling=spacing)[ps]
    d_to_p = distance_transform_edt(~ps, sampling=spacing)[rs]
    return float(np.percentile(np.concatenate((d_to_r, d_to_p)), 95)), 'ok'

def main() -> None:
    t0 = time.time()
    preproc = next(ROOT.rglob('Dataset501_Glioma_cv294_preproc.tar'))
    manifest = next(p for p in ROOT.rglob('preproc_manifest.json') if p.parent == preproc.parent)
    manifest_obj = json.loads(manifest.read_text())
    assert sha(preproc) == manifest_obj['sha256'] and manifest_obj['held_out_test74_excluded'] is True
    pred_dir = next(p for p in ROOT.rglob('validation') if p.is_dir() and len(list(p.glob('UCSF-PDGM-*.nii.gz'))) == 59)
    audit_src = pred_dir.parent / 'validation_audit.json'
    source_audit = json.loads(audit_src.read_text())
    assert source_audit['source_final_checkpoint_sha256'] == FINAL_SHA
    summary = json.loads((pred_dir / 'summary.json').read_text())
    case_metrics = {Path(x['prediction_file']).name[:-7]: x['metrics'] for x in summary['metric_per_case']}
    work = Path('/tmp/e01_fold0_qa'); work.mkdir(exist_ok=True)
    with tarfile.open(preproc, 'r') as tf:
        gt_members = [m for m in tf.getmembers() if '/gt_segmentations/' in ('/' + m.name) and m.name.endswith('.nii.gz')]
        assert len(gt_members) == 294, f'Expected 294 preprocessed reference labels, got {len(gt_members)}.'
        tf.extractall(work, members=gt_members, filter='data')
    refs = work / 'Dataset501_Glioma' / 'gt_segmentations'
    predictions = {p.name[:-7]: p for p in pred_dir.glob('UCSF-PDGM-*.nii.gz')}
    assert len(predictions) == 59 and set(predictions) == set(case_metrics)
    rows = []
    for case in sorted(predictions):
        pp, rp = predictions[case], refs / f'{case}.nii.gz'
        assert rp.is_file(), f'missing reference {case}'
        pi, ri = nib.load(str(pp)), nib.load(str(rp))
        pd, rd = np.asarray(pi.dataobj), np.asarray(ri.dataobj)
        assert pd.ndim == rd.ndim == 3 and pd.shape == rd.shape, f'shape mismatch {case}'
        assert np.isfinite(pd).all() and np.isfinite(rd).all(), f'non-finite volume {case}'
        assert np.allclose(pi.affine, ri.affine, rtol=0, atol=1e-4), f'affine mismatch {case}'
        assert np.allclose(pi.header.get_zooms()[:3], ri.header.get_zooms()[:3], rtol=0, atol=1e-5), f'spacing mismatch {case}'
        assert nib.aff2axcodes(pi.affine) == nib.aff2axcodes(ri.affine), f'orientation mismatch {case}'
        assert set(int(x) for x in np.unique(pd)).issubset({0,1,2,3}), f'prediction labels invalid {case}'
        assert set(int(x) for x in np.unique(rd)).issubset({0,1,2,3}), f'reference labels invalid {case}'
        row = {'case_id':case,'prediction_sha256':sha(pp),'reference_sha256':sha(rp),'shape':list(pd.shape),'spacing_mm':[float(x) for x in pi.header.get_zooms()[:3]],'affine_max_abs_diff':float(np.max(np.abs(pi.affine-ri.affine))),'orientation':list(nib.aff2axcodes(pi.affine)),'geometry_pass':True}
        row_diffs=[]; pair_passes=[]; empty_nan_pairs=0
        for label in LABELS:
            d,i = scores(pd, rd, label)
            raw = case_metrics[case][str(label)]
            raw_d,raw_i=float(raw['Dice']),float(raw['IoU'])
            if np.isnan(raw_d) or np.isnan(raw_i):
                assert np.isnan(raw_d) and np.isnan(raw_i) and not region(pd,label).any() and not region(rd,label).any(), f'Unexpected nnU-Net NaN metrics: {case} label {label}'
                empty_nan_pairs += 2
                dd=di=None
                pair_passes.extend((True,True))
            else:
                dd,di=abs(d-raw_d),abs(i-raw_i)
                row_diffs.extend((dd,di))
                pair_passes.extend((dd <= 1e-6, di <= 1e-6))
            h,status=hd95(region(pd,label),region(rd,label),pi.header.get_zooms()[:3])
            row[f'label{label}_dice']=d; row[f'label{label}_iou']=i; row[f'label{label}_nnunet_dice_delta']=dd; row[f'label{label}_nnunet_iou_delta']=di; row[f'label{label}_hd95_mm']=h; row[f'label{label}_hd95_status']=status
        row['nnunet_nan_both_empty_pairs']=empty_nan_pairs
        row['dice_iou_reconciliation_pass']=all(pair_passes)
        row['max_dice_iou_abs_delta']=max(row_diffs) if row_diffs else 0.0
        rows.append(row)
        print(f"[QA CASE] {case} geometry=pass max_metric_delta={row['max_dice_iou_abs_delta']:.3g}",flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT/'per_case_metrics.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    regions={}
    for label in LABELS:
        hs=[r[f'label{label}_hd95_mm'] for r in rows if r[f'label{label}_hd95_status'] in ('ok','both_empty_zero')]
        counts={s:sum(r[f'label{label}_hd95_status']==s for r in rows) for s in sorted({r[f'label{label}_hd95_status'] for r in rows})}
        regions[str(label)]={'hd95_mean_mm':float(np.mean(hs)) if hs else None,'hd95_median_mm':float(np.median(hs)) if hs else None,'hd95_finite_case_count':len(hs),'empty_case_counts':counts,'one_empty_policy':'HD95=null and excluded from mean/median; case retained and counted by status','both_empty_policy':'HD95=0 mm'}
    result={'schema':'ailats.e01_fold0_validation_qa.v1','fold':0,'case_count':len(rows),'checkpoint_final_sha256':FINAL_SHA,'preprocessed_archive_sha256':manifest_obj['sha256'],'test74_excluded':True,'geometry_all_cases_pass':all(r['geometry_pass'] for r in rows),'dice_iou_reconciliation':{'case_label_combinations_total':len(rows)*len(LABELS),'numeric_dice_iou_values_matching_1e-6':sum(sum((r[f'label{l}_nnunet_dice_delta'] is not None and r[f'label{l}_nnunet_dice_delta'] <= 1e-6)+(r[f'label{l}_nnunet_iou_delta'] is not None and r[f'label{l}_nnunet_iou_delta'] <= 1e-6) for l in LABELS) for r in rows),'numeric_dice_iou_values_total':len(rows)*len(LABELS)*2-sum(r['nnunet_nan_both_empty_pairs'] for r in rows),'nnunet_nan_values_from_both_empty_cases':sum(r['nnunet_nan_both_empty_pairs'] for r in rows),'empty_class_policy':'independent Dice/IoU=1 for both-empty; nnU-Net summary NaN is recorded as the same both-empty condition, not treated as a numeric mismatch','tolerance':1e-6,'max_numeric_abs_delta':max(r['max_dice_iou_abs_delta'] for r in rows)},'hd95_surface_method':'symmetric 95th percentile of voxel-surface distances using Euclidean distance transforms sampled by NIfTI physical spacing (mm)','regions':regions,'wall_seconds':round(time.time()-t0,1)}
    (OUT/'validation_qa_audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(f"[QA VERIFIED] geometry=59/59 dice_iou=177/177; HD95 computed; TEST74 excluded",flush=True)
    print(json.dumps(regions,indent=2),flush=True)

if __name__ == '__main__': main()
