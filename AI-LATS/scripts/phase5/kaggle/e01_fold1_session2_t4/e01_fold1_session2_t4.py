"""Resume E01 Fold 1 from its verified epoch-150 checkpoint and finish naturally."""
from __future__ import annotations
import hashlib,json,os,re,shutil,subprocess,sys,tarfile,time
from pathlib import Path
os.environ['CUDA_VISIBLE_DEVICES']='0'; os.environ['nnUNet_n_proc_DA']='2'
FOLD=1; TARGET=250; TRAINER='nnUNetTrainer_250epochs'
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
 pm=json.loads(manifest.read_text()); archive_sha=sha(archive); assert archive_sha==pm['sha256'] and pm['held_out_test74_excluded'] is True
 latest=next(p for p in inputs.rglob('checkpoint_latest.pth') if 'session1' in str(p).lower())
 source_dir=latest.parent; best=source_dir/'checkpoint_best.pth'
 assert best.is_file(), 'Fold 1 Session 1 best checkpoint is missing.'
 work=Path('/tmp/e01_fold1_session2'); shutil.rmtree(work,ignore_errors=True); raw=work/'nnUNet_raw'; pre=work/'nnUNet_preprocessed'; results=work/'nnUNet_results'
 for p in (raw,pre,results): p.mkdir(parents=True,exist_ok=True)
 with tarfile.open(archive) as tf: tf.extractall(pre,filter='data')
 ds=pre/'Dataset501_Glioma'; splits=json.loads((ds/'splits_final.json').read_text()); assert len(splits[1]['train'])==235 and len(splits[1]['val'])==59
 parent=results/'Dataset501_Glioma'/f'{TRAINER}__nnUNetPlans__3d_fullres'; fold_dir=parent/'fold_1'; fold_dir.mkdir(parents=True)
 for n in ('plans.json','dataset.json','dataset_fingerprint.json'): shutil.copy2(next(inputs.rglob(n)),parent/n)
 shutil.copy2(latest,fold_dir/'checkpoint_latest.pth'); shutil.copy2(best,fold_dir/'checkpoint_best.pth')
 ck=torch.load(fold_dir/'checkpoint_latest.pth',map_location='cpu',weights_only=False); resume=int(ck.get('current_epoch',-1)); del ck
 assert 50<=resume<=150, f'Expected a verified Fold 1 checkpoint between epoch 50 and 150, got {resume}'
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
 cmd=['nnUNetv2_train','501','3d_fullres','1','-tr',TRAINER,'--c']; print(f'[RESUME VERIFIED] Fold 1 checkpoint epoch={resume} sha256={sha(latest)}; TEST74 excluded.',flush=True); print('[CMD] '+' '.join(cmd),flush=True)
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
 result={'experiment':'E01','fold':1,'session':2,'trainer':TRAINER,'resumed_from_epoch':resume,'resume_checkpoint_sha256':sha(latest),'first_seen_epoch':first,'last_seen_epoch':last,'target_epoch':TARGET,'natural_completion':True,'final_checkpoint_current_epoch':saved['checkpoint_final.pth']['current_epoch'],'preprocessed_archive_sha256':archive_sha,'train_cases':235,'validation_cases':59,'held_out_test74_excluded':True,'gpu':gpu,'wall_seconds':round(time.time()-started,1),'artifacts':saved}
 (out/'session_checkpoint_audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8'); print('[FOLD 1 TRAINING COMPLETE AND AUDITED]',json.dumps(result),flush=True)
 shutil.rmtree(work,ignore_errors=True)
if __name__=='__main__': main()
