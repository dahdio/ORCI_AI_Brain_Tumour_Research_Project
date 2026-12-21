"""Fresh E01 Fold 1 training, Epoch 0 through checkpoint epoch 150."""
from __future__ import annotations
import hashlib,json,os,re,shutil,signal,subprocess,sys,tarfile,time
from pathlib import Path
os.environ['CUDA_VISIBLE_DEVICES']='0'; os.environ['nnUNet_n_proc_DA']='2'
FOLD=1; BOUNDARY=150; TRAINER='nnUNetTrainer_250epochs'
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(4*1024*1024),b''): h.update(b)
 return h.hexdigest()
def main():
 started=time.time(); subprocess.run(['nvidia-smi'],check=True)
 subprocess.run([sys.executable,'-m','pip','install','-q','nnunetv2==2.8.1','nibabel>=5.3.0,<6','SimpleITK>=2.4.0'],check=True)
 import torch
 assert torch.cuda.is_available(); gpu=torch.cuda.get_device_name(0); inputs=Path('/kaggle/input')
 archive=next(inputs.rglob('Dataset501_Glioma_cv294_preproc.tar'))
 manifest=next(p for p in inputs.rglob('preproc_manifest.json') if p.parent==archive.parent)
 pm=json.loads(manifest.read_text()); archive_sha=sha(archive)
 assert archive_sha==pm['sha256'] and pm['held_out_test74_excluded'] is True and pm['total_patients']==294
 work=Path('/tmp/e01_fold1_session1'); shutil.rmtree(work,ignore_errors=True)
 raw=work/'nnUNet_raw'; pre=work/'nnUNet_preprocessed'; results=work/'nnUNet_results'
 for p in (raw,pre,results): p.mkdir(parents=True,exist_ok=True)
 with tarfile.open(archive) as tf: tf.extractall(pre,filter='data')
 ds=pre/'Dataset501_Glioma'; splits=json.loads((ds/'splits_final.json').read_text())
 assert len(splits[1]['train'])==235 and len(splits[1]['val'])==59
 parent=results/'Dataset501_Glioma'/f'{TRAINER}__nnUNetPlans__3d_fullres'; fold_dir=parent/'fold_1'; fold_dir.mkdir(parents=True)
 for n in ('plans.json','dataset.json','dataset_fingerprint.json'):
  p=next(inputs.rglob(n)); shutil.copy2(p,parent/n)
 out=Path('/kaggle/working/e01_fold1_session1'); out.mkdir(parents=True,exist_ok=True)
 def sync():
  items={}
  for n in ('checkpoint_latest.pth','checkpoint_best.pth','progress.png'):
   src=fold_dir/n
   if not src.is_file() or src.stat().st_size==0: continue
   before=(src.stat().st_size,src.stat().st_mtime_ns); tmp=out/(n+'.tmp'); shutil.copy2(src,tmp)
   after=(src.stat().st_size,src.stat().st_mtime_ns)
   if before!=after: tmp.unlink(missing_ok=True); continue
   dst=out/n; os.replace(tmp,dst)
   if n.endswith('.pth'):
    state=torch.load(dst,map_location='cpu',weights_only=False); ep=int(state.get('current_epoch',-1)); del state
    items[n]={'current_epoch':ep,'size_bytes':dst.stat().st_size,'sha256':sha(dst)}
  for n in ('plans.json','dataset.json','dataset_fingerprint.json'): shutil.copy2(parent/n,out/n)
  return items
 env=os.environ.copy(); env.update({'nnUNet_raw':str(raw),'nnUNet_preprocessed':str(pre),'nnUNet_results':str(results),'PYTHONUNBUFFERED':'1'})
 cmd=['nnUNetv2_train','501','3d_fullres','1','-tr',TRAINER]; print('[FRESH] Fold 1; no checkpoint input; split=235/59; TEST74 excluded.',flush=True); print('[CMD] '+' '.join(cmd),flush=True)
 log=out/'training.log'; rx=re.compile(r':\s*Epoch\s+(\d+)\s*$'); first=None; last=None; stopped=False; snapshots={}
 with log.open('w',encoding='utf-8') as lf:
  proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1,env=env)
  assert proc.stdout is not None
  for line in proc.stdout:
   print(line,end='',flush=True); lf.write(line); lf.flush(); m=rx.search(line)
   if not m: continue
   ep=int(m.group(1)); last=ep
   if first is None: first=ep; assert ep==0, f'Expected fresh epoch 0, got {ep}'
   if ep>0 and ep%10==0: snapshots=sync(); print(f'[SYNC epoch={ep}] {json.dumps(snapshots)}',flush=True)
   if ep>=BOUNDARY:
    snapshots=sync(); latest=snapshots.get('checkpoint_latest.pth',{})
    assert latest.get('current_epoch')==BOUNDARY, f'Expected boundary checkpoint {BOUNDARY}, got {latest}'
    print(f'[BOUNDARY] completed Epoch 149; latest checkpoint current_epoch=150 sha256={latest["sha256"]}',flush=True)
    stopped=True; proc.send_signal(signal.SIGTERM); break
  proc.wait(timeout=60)
 if not stopped: raise RuntimeError(f'Unexpected trainer termination before planned boundary; exit={proc.returncode}, last_epoch={last}')
 snapshots=sync(); assert snapshots['checkpoint_latest.pth']['current_epoch']==BOUNDARY
 audit={'experiment':'E01','fold':FOLD,'session':1,'trainer':TRAINER,'fresh_initialization':True,'resumed_from_checkpoint':False,'first_seen_epoch':first,'boundary_checkpoint_epoch':BOUNDARY,'last_seen_epoch':last,'preprocessed_archive_sha256':archive_sha,'train_cases':235,'validation_cases':59,'held_out_test74_excluded':True,'gpu':gpu,'wall_seconds':round(time.time()-started,1),'checkpoints':snapshots}
 (out/'session_checkpoint_audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8'); print('[SESSION 1 CHECKPOINT VERIFIED]',json.dumps(audit),flush=True)
 shutil.rmtree(work,ignore_errors=True)
if __name__=='__main__': main()
