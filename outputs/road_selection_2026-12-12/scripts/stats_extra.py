import math, collections, csv, json, numpy as np
from visual_labels import LABELS
def wilson(k,n,z=1.96):
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d; return c-h,c+h
NSEG={"ahsa_salwa":153,"ahsa_riyadh":328,"abqaiq_salasil":47,"batha_haradh":261}
def visual():
    out={}
    for c,N in NSEG.items():
        labs=[v for k,v in LABELS.items() if k.startswith(c)]; n=len(labs); cnt=collections.Counter(labs)
        d=cnt["D"]; lo,hi=wilson(d,n)
        # finite population correction for CI width (systematic sample treated as SRS: conservative)
        fpc=math.sqrt((N-n)/(N-1)); p=d/n; lo_f=max(0,p-(p-lo)*fpc); hi_f=min(1,p+(hi-p)*fpc)
        ds=cnt["D"]+cnt["S"]; desert=n-cnt["U"]-cnt["F"]
        out[c]=dict(n=n,counts=dict(cnt),dune_share=p,dune_ci=(lo_f,hi_f),sand_dom_share=ds/n,
                    dune_share_desert=d/desert if desert else None,desert_share=desert/n,
                    est_dune_segments=p*N,est_dune_ci=(lo_f*N,hi_f*N),est_desert_segments=desert/n*N)
    return out
if __name__=="__main__":
    for c,v in visual().items(): print(c,{k:(tuple(round(x,3) for x in val) if isinstance(val,tuple) else (round(val,3) if isinstance(val,float) else val)) for k,val in v.items()})
    a,b=17/32,13/32; se=math.sqrt(a*(1-a)/32+b*(1-b)/32); print("Batha-Salwa diff",a-b,"z",(a-b)/se)
