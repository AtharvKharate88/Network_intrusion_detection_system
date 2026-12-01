"""Bounded same-machine acceptance; explicitly NOT physical two-laptop testing."""
import os,sys,json,time,threading,subprocess,urllib.request,csv
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[2]
folder=ROOT/"runtime"/("repair-loopback-"+uuid4().hex[:8]);folder.mkdir(parents=True)
os.environ['DATABASE_URL']='sqlite:///'+(folder/'acceptance.db').as_posix()
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'tools')]
from app.db.database import Base,engine,SessionLocal,initialize_database
from app.api.lab import Lab
from app.services.predictor import FEATURES,MODEL_VERSION
from app.api.predict import predict_batch
from app.schemas.prediction import BatchPredictionRequest
from flow_adapter import adapt_flow,flow_rows
initialize_database(Base)
lab=Lab('127.0.0.1','http://127.0.0.1:9001');run=lab.create('Normal','127.0.0.1')
port=run.services[0].server_port;pcap=folder/'benign.pcap'
command=[r'C:/Program Files/Wireshark/tshark.exe','-i',r'\Device\NPF_Loopback','-a','duration:10','-f',f'tcp port {port}','-F','pcap','-w',str(pcap)]
# Stable device name; interface numbers depend on privilege and execution context.
command[2]=r'\Device\NPF_Loopback'
process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
try:
    deadline=time.monotonic()+15
    while not pcap.exists() and process.poll() is None and time.monotonic()<deadline:
        time.sleep(.1)
    time.sleep(.5)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for path in ['/','/search?q=lab','/','/search?q=test','/']:
        request=urllib.request.Request(f'http://127.0.0.1:{port}'+path,headers={'Authorization':'Bearer '+run.token})
        with opener.open(request,timeout=3) as response:
            assert response.status==200
        time.sleep(.15)
    _,capture_log=process.communicate(timeout=20)
    print(capture_log.decode(errors="replace"))
    if process.returncode:raise RuntimeError('Loopback capture failed')
    run.finish()
    started=time.perf_counter()
    subprocess.run([str(ROOT/'.venv-flow/Scripts/python.exe'),str(ROOT/'tools/capture_to_api.py'),'--pcap',str(pcap),'--output-dir',str(folder),'--no-send'],check=True,timeout=60)
    extraction=time.perf_counter()-started
    flow_csv=next(folder.glob('*_Flow.csv'));payloads=[]
    with flow_csv.open(encoding='utf-8-sig',newline='') as stream:
        for i,row in enumerate(flow_rows(stream)):
            payload=adapt_flow(row,FEATURES,time_unit='microseconds')
            payload.update(flow_id=f'capture-live-{run.id}-{i}',source_ip=row['Src IP'],destination_ip=row['Dst IP'],
                source_port=int(row['Src Port']),destination_port=int(row['Dst Port']),provenance='live',
                capture_session_id=folder.name,capture_window_id=pcap.stem,protocol=int(row['Protocol']))
            payloads.append(payload)
    started=time.perf_counter()
    with SessionLocal() as db:
        results=predict_batch(BatchPredictionRequest(flows=payloads),db)
        predict_batch(BatchPredictionRequest(flows=payloads),db)
    persistence=time.perf_counter()-started
    run.last_query=0;run.refresh_predictions()
    from collections import Counter
    report={'physical_two_laptop':'NOT RUN','database':'isolated SQLite; Neon NOT verified','model':MODEL_VERSION,
        'application_requests':run.requests,'flows':len(payloads),'feature_count':len(FEATURES),
        'predictions':dict(Counter(r.predicted_class for r in results)),
        'matched_run_predictions':len(run.predictions),'run_state':run.state,
        'extraction_seconds':extraction,'inference_persist_and_retry_seconds':persistence,
        'evidence_folder':str(folder),'ground_truth':'Five authorized benign HTTP requests on loopback; not physical LAN traffic'}
    (folder/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))
finally:
    if process.poll() is None:process.kill();process.communicate()
    lab.close();engine.dispose()
