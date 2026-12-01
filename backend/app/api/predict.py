
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.events import get_db
from app.db.models import NetworkEvent
from app.schemas.prediction import (
    PredictionRequest,
    PredictionResponse,
)
from app.services.predictor import FEATURES, MODEL_VERSION, predict_flow
import hashlib
import json

def evidence(row):
    return {"model_version": MODEL_VERSION,
            "feature_contract": hashlib.sha256(json.dumps(FEATURES).encode()).hexdigest(),
            "features": {name: row[name] for name in FEATURES},
            **{key: row.get(key) for key in ("provenance", "capture_session_id", "capture_window_id", "protocol", "packet_count")}}

router = APIRouter(prefix="/api/predict", tags=["Prediction"])


@router.post("", response_model=PredictionResponse)
def predict(
    request: PredictionRequest,
    db: Session = Depends(get_db),
):
    request_data = request.model_dump()

    features = {
        name: request_data[name]
        for name in FEATURES
    }

    try:
        result = predict_flow(features)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    db_event = NetworkEvent(
        flow_id=request.flow_id,
        predicted_class=result["predicted_class"],
        confidence=result["confidence"],
        source_ip=(
            str(request_data["source_ip"])
            if request_data.get("source_ip") is not None
            else None
        ),
        destination_ip=(
            str(request_data["destination_ip"])
            if request_data.get("destination_ip") is not None
            else None
        ),
        source_port=request_data.get("source_port"),
        destination_port=request_data.get("destination_port"),
        alert=result["alert"],
        **evidence(request_data),
    )


    db.add(db_event)

    try:
        db.commit()
        # The response uses the already computed values; no refresh query.
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(select(NetworkEvent).where(
            NetworkEvent.flow_id == request.flow_id
        ))
        if existing is None or any(
            getattr(existing, field) != getattr(db_event, field)
            for field in ("source_ip", "destination_ip", "source_port",
                          "destination_port", "predicted_class", "alert", "features", "model_version", "provenance", "capture_window_id", "capture_session_id", "protocol", "packet_count", "feature_contract")
        ) or abs(existing.confidence - result["confidence"]) > 1e-6:
            raise HTTPException(status_code=409, detail="Conflicting flow_id") from exc
        # An identical stored result can acknowledge a retried request.

    return PredictionResponse(
        flow_id=request.flow_id,
        predicted_class=result["predicted_class"],
        alert=result["alert"],
        model_status=result["model_status"],
        confidence=result["confidence"],
    )


from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from app.schemas.prediction import BatchPredictionRequest
from app.services.predictor import predict_flows


@router.post("/batch", response_model=list[PredictionResponse])
def predict_batch(request: BatchPredictionRequest, db: Session = Depends(get_db)):
    rows = [row.model_dump() for row in request.flows]
    try:
        results = predict_flows(rows)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    events = []
    for row, result in zip(rows, results):
        event = {k: row[k] for k in ("flow_id", "source_ip", "destination_ip", "source_port", "destination_port")}
        for key in ("source_ip", "destination_ip"):
            if event[key] is not None:
                event[key] = str(event[key])
        event.update({k: result[k] for k in ("predicted_class", "confidence", "alert")})
        event.update(evidence(row))
        events.append(event)
    try:
        db.execute(sqlite_insert(NetworkEvent).values(events).on_conflict_do_nothing(index_elements=["flow_id"]))
        stored = {e.flow_id: e for e in db.scalars(select(NetworkEvent).where(NetworkEvent.flow_id.in_([e["flow_id"] for e in events])))}
        for event in events:
            existing = stored.get(event["flow_id"])
            if existing is None or any(getattr(existing, k) != v for k, v in event.items() if k != "confidence") or abs(existing.confidence - event["confidence"]) > 1e-6:
                raise HTTPException(status_code=409, detail="Conflicting flow_id")
        db.commit()
    except Exception:
        db.rollback()
        raise
    except HTTPException:
        db.rollback()
        raise
    return [PredictionResponse(flow_id=row["flow_id"], **{k: result[k] for k in ("predicted_class", "confidence", "alert", "model_status")}) for row, result in zip(rows, results)]
