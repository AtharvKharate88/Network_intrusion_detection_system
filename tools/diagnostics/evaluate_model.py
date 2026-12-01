"""Read-only labeled CSV evaluation. Never trains or changes predictions."""
import argparse,csv,json,sys,time
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"backend")]
from app.services.predictor import FEATURES, CLASS_NAMES, MODEL_VERSION, predict_flows
from tools.flow_adapter import adapt_flow

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--csv",type=Path,required=True)
    p.add_argument("--limit",type=int,default=2000);p.add_argument("--label-column",default="Label")
    p.add_argument("--output",type=Path,required=True);p.add_argument("--provenance",required=True)
    a=p.parse_args();counts=Counter();truth=Counter();confusion=Counter();scores=[];errors=0;batch=[];labels=[];elapsed=0
    def flush():
        nonlocal elapsed
        start=time.perf_counter();out=predict_flows(batch);elapsed+=time.perf_counter()-start
        for label,result in zip(labels,out):
            truth[label]+=1;counts[result['predicted_class']]+=1;confusion[(label,result['predicted_class'])]+=1;scores.append(result['confidence'])
        batch.clear();labels.clear()
    with a.csv.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.reader(f);headers=[x.strip() for x in next(reader)]
        for i,values in enumerate(reader):
            row={}
            for key,value in zip(headers,values):
                if key in row and row[key] != value:
                    raise ValueError('Conflicting duplicate CSV header: '+key)
                row[key]=value
            if i>=a.limit:break
            label=row.get(a.label_column,'').strip();label='Normal' if label=='BENIGN' else label
            if not label:raise ValueError('Missing label; do not infer ground truth from file name')
            try:batch.append(adapt_flow(row,FEATURES,time_unit='microseconds'));labels.append(label)
            except ValueError:errors+=1;continue
            if len(batch)==128:flush()
        if batch:flush()
    normal=truth['Normal'];false=sum(v for (t,p),v in confusion.items() if t=='Normal' and p!='Normal')
    result={"model":MODEL_VERSION,"input":str(a.csv),"provenance":a.provenance,"rows":sum(counts.values()),"errors":errors,
            "truth":dict(truth),"predictions":dict(counts),"confusion":[{"expected":t,"predicted":p,"count":n} for (t,p),n in confusion.items()],
            "normal_attack_fpr":false/normal if normal else None,"normal_reconnaissance_fpr":confusion[('Normal','Reconnaissance')]/normal if normal else None,
            "score_min":min(scores) if scores else None,"score_max":max(scores) if scores else None,"inference_seconds":elapsed,
            "limitations":"CSV labels are supplied evidence. Training overlap and independent capture provenance must be checked separately. No persistence or capture implied."}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
