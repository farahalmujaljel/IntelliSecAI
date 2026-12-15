"""Checkpointed sequential OData byte-range downloader for one native asset."""
from pathlib import Path
import argparse, hashlib, json, requests, time
from mheel.cdse_odata import OData, credentials

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--scene',required=True); ap.add_argument('--uuid',required=True); ap.add_argument('--asset',required=True); ap.add_argument('--href',required=True); ap.add_argument('--out',required=True); ap.add_argument('--chunk-kb',type=int,default=256); ap.add_argument('--connect-timeout',type=int,default=15); ap.add_argument('--read-timeout',type=int,default=30); ap.add_argument('--deadline',type=int,default=45); ap.add_argument('--retries',type=int,default=2); a=ap.parse_args()
    name=a.scene+'.SAFE'; c=OData(credentials()); c.authenticate(); url=c.url(a.uuid,name,a.href)
    out=Path(a.out); part=out.with_suffix(out.suffix+'.part'); state=part.with_suffix(part.suffix+'.json'); out.parent.mkdir(parents=True,exist_ok=True)
    total=None; done=part.stat().st_size if part.exists() else 0
    if state.exists(): done=int(json.loads(state.read_text()).get('bytes',done))
    with requests.Session() as sess:
      while total is None or done < total:
        end=done+a.chunk_kb*1024-1
        for attempt in range(a.retries+1):
          started=time.monotonic(); r=c.open(url,f'bytes={done}-{end}',timeout=(a.connect_timeout,a.read_timeout)); cr=r.headers.get('Content-Range','')
          if not cr.startswith(f'bytes {done}-') or r.status_code!=206: r.close(); raise RuntimeError(f'invalid range response {r.status_code} {cr}')
          total=int(cr.rsplit('/',1)[1]); expected=min(end+1,total)-done; data=r.content; r.close()
          if len(data)!=expected: raise RuntimeError(f'short range {len(data)} != {expected}')
          if time.monotonic()-started > a.deadline: raise RuntimeError('chunk deadline exceeded')
          with part.open('ab') as f:f.write(data)
          done+=len(data); state.write_text(json.dumps({'url':url,'bytes':done,'total':total,'sha256':hashlib.sha256(part.read_bytes()).hexdigest()}))
          print(f'{done}/{total}',flush=True); break
        else: raise RuntimeError('range retries exhausted')
    if done!=total: raise RuntimeError('size mismatch')
    part.replace(out); state.unlink(missing_ok=True); print(json.dumps({'path':str(out),'bytes':done,'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
if __name__=='__main__': main()
