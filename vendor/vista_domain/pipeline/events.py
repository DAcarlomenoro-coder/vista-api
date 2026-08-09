"""Immutable, GUI-independent pipeline events and safe in-memory delivery."""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from types import MappingProxyType, TracebackType
from uuid import uuid4
from collections.abc import Callable, Mapping

class PipelineEventType(StrEnum):
 READINESS_EVALUATED="READINESS_EVALUATED"; PIPELINE_BLOCKED="PIPELINE_BLOCKED"; PIPELINE_CREATED="PIPELINE_CREATED"; PIPELINE_STARTED="PIPELINE_STARTED"; STAGE_STARTED="STAGE_STARTED"; STAGE_COMPLETED="STAGE_COMPLETED"; STAGE_COMPLETED_WITH_WARNINGS="STAGE_COMPLETED_WITH_WARNINGS"; STAGE_FAILED="STAGE_FAILED"; STAGE_SKIPPED="STAGE_SKIPPED"; PIPELINE_COMPLETED="PIPELINE_COMPLETED"; PIPELINE_COMPLETED_WITH_WARNINGS="PIPELINE_COMPLETED_WITH_WARNINGS"; PIPELINE_FAILED="PIPELINE_FAILED"; PIPELINE_CANCELLED="PIPELINE_CANCELLED"; PIPELINE_INVALIDATED="PIPELINE_INVALIDATED"
class EventSeverity(StrEnum): INFO="info"; WARNING="warning"; ERROR="error"
class UnsafeEventMetadataError(ValueError): pass

def safe_metadata(value: object, depth:int=0) -> object:
 """Return a bounded immutable-safe metadata value or reject unsafe payloads."""
 if depth>3: raise UnsafeEventMetadataError("Metadata nesting exceeds limit")
 if value is None or isinstance(value,(str,bool,int,float)): return value
 if isinstance(value,datetime): return value.astimezone(timezone.utc).isoformat()
 if isinstance(value,(BaseException,TracebackType)) or callable(value): raise UnsafeEventMetadataError("Unsafe metadata value")
 try:
  import pandas as pd
  if isinstance(value,(pd.DataFrame,pd.Series)): raise UnsafeEventMetadataError("Tabular data is not event metadata")
 except ImportError: pass
 if isinstance(value,(tuple,list)):
  if len(value)>20: raise UnsafeEventMetadataError("Metadata collection exceeds limit")
  return tuple(safe_metadata(x,depth+1) for x in value)
 if isinstance(value,Mapping):
  if len(value)>20: raise UnsafeEventMetadataError("Metadata mapping exceeds limit")
  if any(str(k).lower() in {"row","rows","record","records","dataframe","data"} for k in value): raise UnsafeEventMetadataError("Source-record metadata is not allowed")
  return MappingProxyType({str(k):safe_metadata(v,depth+1) for k,v in value.items()})
 raise UnsafeEventMetadataError("Unsupported metadata value")

@dataclass(frozen=True,slots=True)
class PipelineEvent:
 event_type:PipelineEventType; severity:EventSeverity; pipeline_run_id:str|None; job_id:str|None; job_revision:str|None; safe_message:str; stage_id:str|None=None; metadata:Mapping[str,object]=field(default_factory=dict); pipeline_version:str="0.7.0-alpha.2-dev"; event_id:str=field(default_factory=lambda:str(uuid4())); timestamp:datetime=field(default_factory=lambda:datetime.now(timezone.utc))
 def __post_init__(self)->None:
  if not self.safe_message or "Traceback" in self.safe_message: raise ValueError("Invalid safe event message")
  object.__setattr__(self,"metadata",safe_metadata(self.metadata))
  object.__setattr__(self,"timestamp",self.timestamp.astimezone(timezone.utc))

class PipelineEventFactory:
 @staticmethod
 def create(event_type:PipelineEventType,message:str,*,run_id:str|None=None,job_id:str|None=None,revision:str|None=None,stage_id:str|None=None,severity:EventSeverity=EventSeverity.INFO,metadata:Mapping[str,object]|None=None)->PipelineEvent:
  return PipelineEvent(event_type,severity,run_id,job_id,revision,message,stage_id,metadata or {})

class PipelineEventCollector:
 def __init__(self)->None: self._events:list[PipelineEvent]=[];self._subscribers:list[Callable[[PipelineEvent],None]]=[];self._logger=logging.getLogger(__name__)
 def publish(self,event:PipelineEvent)->None:
  self._events.append(event)
  for callback in tuple(self._subscribers):
   try: callback(event)
   except Exception: self._logger.exception("Pipeline event subscriber failed")
 def subscribe(self,callback:Callable[[PipelineEvent],None])->bool:
  if callback in self._subscribers:return False
  self._subscribers.append(callback);return True
 def unsubscribe(self,callback:Callable[[PipelineEvent],None])->bool:
  if callback not in self._subscribers:return False
  self._subscribers.remove(callback);return True
 def list_events(self)->tuple[PipelineEvent,...]:return tuple(self._events)
 def list_events_for_run(self,run_id:str)->tuple[PipelineEvent,...]:return tuple(e for e in self._events if e.pipeline_run_id==run_id)
 def latest_event(self)->PipelineEvent|None:return self._events[-1] if self._events else None
 def clear(self)->None:self._events.clear()
 def enforce_retention(self,limit:int)->None:
  if limit<0:raise ValueError("Retention limit must be non-negative")
  if limit == 0: self._events.clear()
  else: del self._events[:-limit]
