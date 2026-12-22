"""Resume E01 Fold 1 from its verified epoch-150 checkpoint and finish naturally."""
from __future__ import annotations
import hashlib,json,os,re,shutil,subprocess,sys,tarfile,time
from pathlib import Path
os.environ['CUDA_VISIBLE_DEVICES']='0'; os.environ['nnUNet_n_proc_DA']='2'
FOLD=1; TARGET=250; TRAINER='nnUNetTrainer_250epochs'
PREPROC_SHA='969a2ffd16a61e5232e348ff22a944b60c32d4114a09ff50cf64080e9c63803e'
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
 archive=next(inputs.rglob('Dataset501_Glioma_cv294_preproc.tar')); manifest=next(p for p in inputs.rglob('preproc_manifest.json') if p.parent==archive.parent)
 pm=json.loads(manifest.read_text()); archive_sha=sha(archive)
 assert archive_sha==pm['sha256']==PREPROC_SHA and pm['held_out_test74_excluded'] is True and pm['total_patients']==294
 audit_path=next(p for p in inputs.rglob('session_checkpoint_audit.json') if 'session1' in str(p).lower())
 audit=json.loads(audit_path.read_text()); source_dir=audit_path.parent
 assert audit['experiment']=='E01' and audit['fold']==1 and audit['session']==1 and audit['held_out_test74_excluded'] is True
 assert audit['preprocessed_archive_sha256']==archive_sha and audit['boundary_checkpoint_epoch']==150
 latest=source_dir/'checkpoint_latest.pth'; best=source_dir/'checkpoint_best.pth'
 assert best.is_file(), 'Fold 1 Session 1 best checkpoint is missing.'
 latest_sha,best_sha=sha(latest),sha(best)
 assert latest_sha==audit['checkpoints']['checkpoint_latest.pth']['sha256']
 assert best_sha==audit['checkpoints']['checkpoint_best.pth']['sha256']
 work=Path('/tmp/e01_fold1_session2'); shutil.rmtree(work,ignore_errors=True); raw=work/'nnUNet_raw'; pre=work/'nnUNet_preprocessed'; results=work/'nnUNet_results'
 for p in (raw,pre,results): p.mkdir(parents=True,exist_ok=True)
 with tarfile.open(archive) as tf: tf.extractall(pre,filter='data')
 ds=pre/'Dataset501_Glioma'; splits=json.loads((ds/'splits_final.json').read_text())
 train,val=splits[FOLD]['train'],splits[FOLD]['val']; assert len(train)==235 and len(val)==59 and not set(train)&set(val) and len(set(train)|set(val))==294
 parent=results/'Dataset501_Glioma'/f'{TRAINER}__nnUNetPlans__3d_fullres'; fold_dir=parent/'fold_1'; fold_dir.mkdir(parents=True)
 for n in ('plans.json','dataset.json','dataset_fingerprint.json'):
  shared=next(p for p in inputs.rglob(n) if 'ailats-e01-fold1-metadata' in str(p).lower())
  assert sha(shared)==sha(source_dir/n), f'Session 1 metadata differs: {n}'
  shutil.copy2(shared,parent/n)
 shutil.copy2(latest,fold_dir/'checkpoint_latest.pth'); shutil.copy2(best,fold_dir/'checkpoint_best.pth')
 latest_copy,best_copy=fold_dir/'checkpoint_latest.pth',fold_dir/'checkpoint_best.pth'
 assert sha(latest_copy)==latest_sha and sha(best_copy)==best_sha, 'Fold 1 checkpoint copy hash mismatch.'
 latest_state=torch.load(latest_copy,map_location='cpu',weights_only=False); latest_epoch=int(latest_state.get('current_epoch',-1)); del latest_state
 best_state=torch.load(best_copy,map_location='cpu',weights_only=False); best_epoch=int(best_state.get('current_epoch',-1)); del best_state
 assert 50<=latest_epoch<=150 and 0<=best_epoch<=150, f'Unexpected Fold 1 checkpoint epochs latest={latest_epoch}, best={best_epoch}'
 assert latest_epoch==audit['checkpoints']['checkpoint_latest.pth']['current_epoch'] and best_epoch==audit['checkpoints']['checkpoint_best.pth']['current_epoch']
 resume=max(latest_epoch,best_epoch)
 out=Path('/kaggle/working/e01_fold1_session2'); out.mkdir(parents=True,exist_ok=True)
 def sync():
  found={}
  for n in ('checkpoint_latest.pth','checkpoint_best.pth','checkpoint_final.pth','progress.png'):
   src=fold_dir/n
   if not src.is_file() or src.stat().st_size==0: continue
   tmp=out/(n+'.tmp'); shutil.copy2(src,tmp); dst=out/n; os.replace(tmp,dst)
   if n.endswith('.pth'):
    ck=torch.load(dst,map_location='cpu',weights_only=False); found[n]={'current_epoch':int(ck.get('current_epoch',-1)),'size_bytes':dst.stat().st_size,'sha256':sha(dst)}; del ck
  for n in ('plans.json','dataset.json','dataset_fingerprint.json'): shutil.copy2(parent/n,out/n)
  return found
 env=os.environ.copy(); env.update({'nnUNet_raw':str(raw),'nnUNet_preprocessed':str(pre),'nnUNet_results':str(results),'PYTHONUNBUFFERED':'1'})
 cmd=['nnUNetv2_train','501','3d_fullres','1','-tr',TRAINER,'--c']; print(f'[CHECKPOINTS] latest epoch={latest_epoch} sha256={latest_sha}; best epoch={best_epoch} sha256={best_sha}',flush=True); print(f'[RESUME VERIFIED] nnU-Net must resume from max({latest_epoch}, {best_epoch})={resume}; TEST74 excluded.',flush=True); print('[CMD] '+' '.join(cmd),flush=True)
 log=out/'training.log'; rx=re.compile(r':\s*Epoch\s+(\d+)\s*$'); first=None; last=None; saved={}
 with log.open('w',encoding='utf-8') as lf:
  proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1,env=env); assert proc.stdout is not None
  for line in proc.stdout:
   print(line,end='',flush=True); lf.write(line); lf.flush(); m=rx.search(line)
   if not m: continue
   ep=int(m.group(1)); last=ep
   if first is None: first=ep; assert first==resume, f'Expected resume epoch {resume}, got {first}'
   if ep>resume and ep%10==0: saved=sync(); print(f'[SYNC epoch={ep}] {json.dumps(saved)}',flush=True)
  code=proc.wait()
 assert code==0 and last==TARGET-1, f'Training did not complete naturally at target: exit={code} last={last}'
 saved=sync(); assert saved.get('checkpoint_final.pth',{}).get('current_epoch')==TARGET
 assert saved.get('checkpoint_best.pth',{}).get('current_epoch',-1)>=0
 result={'experiment':'E01','fold':1,'session':2,'trainer':TRAINER,'checkpoint_latest_epoch':latest_epoch,'checkpoint_latest_sha256':latest_sha,'checkpoint_best_epoch':best_epoch,'checkpoint_best_sha256':best_sha,'expected_resume_epoch':resume,'resumed_from_epoch':resume,'first_seen_epoch':first,'last_seen_epoch':last,'target_epoch':TARGET,'natural_completion':True,'final_checkpoint_current_epoch':saved['checkpoint_final.pth']['current_epoch'],'preprocessed_archive_sha256':archive_sha,'train_cases':235,'validation_cases':59,'held_out_test74_excluded':True,'gpu':gpu,'wall_seconds':round(time.time()-started,1),'artifacts':saved}
 (out/'session_checkpoint_audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8'); print('[FOLD 1 TRAINING COMPLETE AND AUDITED]',json.dumps(result),flush=True)
 shutil.rmtree(work,ignore_errors=True)
if __name__=='__main__': main()
