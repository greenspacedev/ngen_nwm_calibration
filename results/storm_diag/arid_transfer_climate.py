import os
import json, ast, numpy as np, pandas as pd
X=os.environ.get("CAL_WORKSPACE", "<workspace>") + "/ngen_nwm_calibration/runs/x04_t2"
pc=pd.read_csv("/tmp/claude-1000/s/631384370508/scratchpad/arid/x28_pc.csv",dtype={"gage":str})
rows=[]
for g in pc.gage.unique():
    m=json.load(open(f"{X}/t2m4-{g}/bundle/meta.json")); n=m["n_steps"]
    cats=m["catchments"]; cats=ast.literal_eval(cats) if isinstance(cats,str) else cats
    s=np.fromfile(f"{X}/t2m4-{g}/bundle/series.f64",np.float64).reshape(len(cats),3,n)
    for i,c in enumerate(cats):
        q,et,p=s[i]; a=float(c["area_km2"])*1e6
        def W(k0,k1):
            qq=np.nansum(q[k0:k1+1])*3600/a*1000; pp=np.nansum(p[k0:k1+1]); ee=np.nansum(et[k0:k1+1])
            return qq,pp,ee
        qc,pcal,ec=W(8760,26279); qv,pv,ev=W(26280,43823)
        rows.append(dict(gage=g,cat_id=c["id"],q_c=qc,p_c=pcal,q_v=qv,p_v=pv,rr_c=qc/pcal,rr_v=qv/pv))
d=pd.DataFrame(rows).merge(pc,on=["gage","cat_id"])
d["p_ratio"]=d.p_v/d.p_c; d["rr_ratio"]=d.rr_v/np.maximum(d.rr_c,1e-6); d["arid"]=d.group.str.startswith("arid")
d["lrr"]=np.log(d.rr_ratio.clip(1e-3,1e3))
print(d.groupby("group")[["p_ratio","rr_ratio","rr_c","rr_v","nmae_transfer"]].median().round(3).to_string())
for grp,v in d.groupby("arid"):
    print("arid" if grp else "non-arid","n",len(v),"spearman(|log rr ratio|, transfer) %.2f"%v.lrr.abs().corr(v.nmae_transfer,method="spearman"),
          " spearman(log rr ratio, transfer) %.2f"%v.lrr.corr(v.nmae_transfer,method="spearman"))
b=d.groupby(["gage","group"]).agg(p_ratio=("p_ratio","median"),rr_ratio=("rr_ratio","median"),transfer=("nmae_transfer","median"),rr_c=("rr_c","median")).reset_index()
print(b[b.group.str.startswith("arid")].round(3).to_string())
d.to_csv("/tmp/claude-1000/s/631384370508/scratchpad/arid/clim.csv",index=False)
