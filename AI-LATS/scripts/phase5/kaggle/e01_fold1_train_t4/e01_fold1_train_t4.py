"""Fresh-initialization E01 Fold 1 training on the frozen CV294 split."""
from __future__ import annotations
import hashlib, json, os, re, shutil, subprocess, sys, tarfile, time
from pathlib import Path

os.environ['CUDA_VISIBLE_DEVICES'] = '0'
os.environ['nnUNet_n_proc_DA'] = '2'
FOLD, TARGET, TRAINER = 1, 250, 'nnUNetTrainer_250epochs'

def sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''): h.update(b)
    return h.hexdigest()

def main() -> None:
    start=time.time()
    subprocess.run(['nvidia-smi'],check=True)
    subprocess.run([sys.executable,'-m','pip','install','-q','nnunetv2==2.8.1','nibabel>=5.3.0,<6','SimpleITK>=2.4.0'],check=True)
    import torch
    assert torch.cuda.is_available(), 'Fold 1 requires the Kaggle GPU.'
    gpu=torch.cuda.get_device_name(0)
    inputs=Path('/kaggle/input')
    tar_candidates=list(inputs.rglob('Dataset501_Glioma_cv294_preproc.tar'))
    assert tar_candidates, 'CV294 preprocessed archive is not attached.'
    archive=tar_candidates[0]
    manifests=[p for p in inputs.rglob('preproc_manifest.json') if p.parent==archive.parent]
    assert manifests, 'Preprocessing manifest is missing.'
    pm=json.loads(manifests[0].read_text())
    archive_sha=sha(archive)
    assert archive_sha==pm['sha256'] and pm['total_patients']==294 and pm['held_out_test74_excluded'] is True
    work=Path('/tmp/e01_fold1'); shutil.rmtree(work,ignore_errors=True)
    pre=work/'nnUNet_preprocessed'; raw=work/'nnUNet_raw'; results=work/'nnUNet_results'
    for p in (pre,raw,results): p.mkdir(parents=True,exist_ok=True)
    with tarfile.open(archive,'r') as tf: tf.extractall(pre,filter='data')
    ds=pre/'Dataset501_Glioma'; splits=json.loads((ds/'splits_final.json').read_text())
    train,val=splits[FOLD]['train'],splits[FOLD]['val']
    assert len(train)==235 and len(val)==59 and len(set(train)&set(val))==0
    print(f'[VERIFIED] Fresh Fold 1 initialization; frozen split train={len(train)} val={len(val)}; TEST74 excluded.',flush=True)
    model_parent=results/'Dataset501_Glioma'/f'{TRAINER}__nnUNetPlans__3d_fullres'
    fold_dir=model_parent/f'fold_{FOLD}'; fold_dir.mkdir(parents=True)
    for name in ('plans.json','dataset.json','dataset_fingerprint.json'):
        candidates=list(inputs.rglob(name))
        if not candidates:
            candidates=list(ds.rglob(name))
        assert candidates, f'Missing staged nnU-Net metadata: {name}'
        shutil.copy2(candidates[0],model_parent/name)
    out=Path('/kaggle/working/e01_fold1'); out.mkdir(parents=True,exist_ok=True)
    env=os.environ.copy(); env.update({'nnUNet_raw':str(raw),'nnUNet_preprocessed':str(pre),'nnUNet_results':str(results),'PYTHONUNBUFFERED':'1'})
    cmd=['nnUNetv2_train','501','3d_fullres',str(FOLD),'-tr',TRAINER]
    print('[CMD] '+' '.join(cmd),flush=True)
    log=out/'training.log'; epoch_re=re.compile(r':\s*Epoch\s+(\d+)\s*$'); first=None; last=None
    with log.open('w',encoding='utf-8') as lf:
        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1,env=env)
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line,end='',flush=True); lf.write(line); lf.flush()
            m=epoch_re.search(line)
            if m:
                e=int(m.group(1)); last=e
                if first is None:
                    first=e
                    assert first==0, f'Fresh Fold 1 must start at Epoch 0, observed Epoch {first}.'
                    print('[VERIFIED] Fresh Fold 1 first epoch is 0.',flush=True)
        code=proc.wait()
    assert code==0, f'nnU-Net exited {code}.'
    assert last==249, f'Expected last printed epoch 249, got {last}.'
    files={}
    for name in ('checkpoint_final.pth','checkpoint_best.pth','progress.png'):
        src=fold_dir/name; assert src.is_file() and src.stat().st_size>0, f'Missing {name}'
        dst=out/name; shutil.copy2(src,dst)
        if name.endswith('.pth'):
            state=torch.load(dst,map_location='cpu',weights_only=False)
            epoch=int(state.get('current_epoch',-1)); del state
            assert epoch==250 if name=='checkpoint_final.pth' else epoch>=0
        else: epoch=None
        files[name]={'size_bytes':dst.stat().st_size,'sha256':sha(dst),'current_epoch':epoch}
    audit={'experiment':'E01','fold':1,'trainer':TRAINER,'target_epoch':250,'first_seen_epoch':first,'last_seen_epoch':last,'final_checkpoint_current_epoch':250,'fresh_initialization':True,'resumed_from_checkpoint':False,'preprocessed_archive_sha256':archive_sha,'train_cases':235,'validation_cases':59,'held_out_test74_excluded':True,'gpu':gpu,'wall_seconds':round(time.time()-start,1),'artifacts':files}
    (out/'session_checkpoint_audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    print('[AUDIT PASS] E01 Fold 1 training naturally completed at checkpoint epoch 250.',flush=True)

if __name__=='__main__': main()
