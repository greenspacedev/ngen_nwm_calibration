import pandas as pd
s=pd.read_csv("out/tables_basins_raw.csv",dtype={"gage":str}).set_index("gage")
a=pd.read_csv("out_all13/tables_basins_raw.csv",dtype={"gage":str}).set_index("gage")
c=pd.read_csv("control/screen_500x3_summary.csv",dtype={"gage":str}).set_index("gage")
d=pd.DataFrame({"group":s.group,"excluded":s.excluded,"n_sel":s.screen_selected,
 "sweep":s.kge_valid_after,"screen3":c.kge_valid,"all13x3":a.kge_valid_after})
d=d[~d.excluded.astype(bool)]
print(len(d), d.group.value_counts().to_dict())
d["arid"]=d.group.str.contains("arid")
for name,g in [("non-arid",d[~d.arid]),("arid",d[d.arid])]:
    print(name,len(g), g[["sweep","screen3","all13x3"]].median().round(3).to_dict(),
          ">=0.5", (g[["sweep","screen3","all13x3"]]>=0.5).sum().to_dict())
na=d[~d.arid]
for lab,g in [("Morris kept all 13",na[na.n_sel==13]),("Morris dropped some",na[na.n_sel<13])]:
    print(lab,len(g), g[["sweep","screen3","all13x3"]].median().round(3).to_dict(),
      "median gain seeds", round((g.screen3-g.sweep).median(),3), "params", round((g.all13x3-g.screen3).median(),3))
print(d.groupby("group")[["sweep","screen3","all13x3"]].median().round(3))
d["seeds_gain"]=d.screen3-d.sweep; d["param_gain"]=d.all13x3-d.screen3
print(d.sort_values("param_gain",ascending=False).head(8)[["group","n_sel","sweep","screen3","all13x3"]])
d.to_csv("control/compare.csv")
