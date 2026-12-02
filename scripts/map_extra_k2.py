"""Per-catchment map extras: qc_components output + k2 (NWM map-area factor) + bucket_ratio / k2.
Usage: python scripts/map_extra_k2.py <components.csv> <land_weights.csv> <out.csv>"""
import sys
import pandas as pd
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from k2_targets import k2_per_catchment

c = pd.read_csv(sys.argv[1])
key = "cat_id" if "cat_id" in c else "divide_id"
c = c.rename(columns={key: "cat_id"}).set_index("cat_id")
k = k2_per_catchment(sys.argv[2])
c["k2"] = k.k2
c["bucket_ratio_k2"] = c.bucket_ratio / c.k2
c[[x for x in ("sfc_mm", "bkt_mm", "ugdrnoff_mm_yr", "bucket_ratio", "bucket_ratio_k2") if x in c]].to_csv(sys.argv[3])
