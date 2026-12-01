"""Compare independently supplied feature CSVs; labels never enter inference."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
from app.services.predictor import FEATURES
from tools.flow_adapter import adapt_flow, flow_rows

def describe(path, unit, limit):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows=[]
        for row in flow_rows(stream):
            rows.append(adapt_flow(row, FEATURES, time_unit=unit))
            if len(rows)>=limit: break
    frame=pd.DataFrame(rows,columns=FEATURES)
    result={}
    for name in FEATURES:
        v=frame[name]
        result[name]={"min":v.min(),"max":v.max(),"median":v.median(),"mean":v.mean(),
                      "std":v.std(ddof=0),"p05":v.quantile(.05),"p95":v.quantile(.95),
                      "missing_rate":v.isna().mean(),"zero_rate":v.eq(0).mean()}
    return frame,result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True);p.add_argument("--live",type=Path,required=True)
    p.add_argument("--time-unit",choices=["seconds","microseconds"],required=True)
    p.add_argument("--limit",type=int,default=10000);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();reference,r=describe(a.reference,a.time_unit,a.limit);live,l=describe(a.live,a.time_unit,a.limit)
    output={"reference_rows":len(reference),"live_rows":len(live),"reference":r,"live":l,
            "outside_reference_range":{n:float(((live[n]<reference[n].min())|(live[n]>reference[n].max())).mean()) for n in FEATURES},
            "limitations":"Descriptive drift only. Separate Normal and Reconnaissance input files using verified labels; no causal or attack claims."}
    a.output.write_text(json.dumps(output,indent=2,allow_nan=False),encoding="utf-8")
if __name__=="__main__":main()
