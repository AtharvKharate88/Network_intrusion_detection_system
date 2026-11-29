from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Literal
from app.api.events import get_db
from app.db.models import ContextAssessment

router = APIRouter(prefix="/api/context-assessments", tags=["Context"])

class Assessment(BaseModel):
    assessment_id: str = Field(min_length=1, max_length=100)
    assessment: Literal["PortScan"]
    status: Literal["suspected"]
    detection_method: Literal["behavioral"]
    behavioral_evidence: dict
    same_batch_ai_candidates: list[dict]
    association_scope: str
    ai_agrees_on_attack: bool
    ai_agrees_on_type: bool

@router.post("")
def store(body: Assessment, db: Session = Depends(get_db)):
    data = body.model_dump(mode="json")
    db.add(ContextAssessment(assessment_id=body.assessment_id, data=data))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.get(ContextAssessment, body.assessment_id)
        if existing is None or existing.data != data:
            raise HTTPException(409, "Conflicting assessment identity")
    return {"assessment_id": body.assessment_id}

@router.get("")
def recent(limit: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)):
    return [r.data for r in db.scalars(select(ContextAssessment).order_by(ContextAssessment.created_at.desc()).limit(limit))]
