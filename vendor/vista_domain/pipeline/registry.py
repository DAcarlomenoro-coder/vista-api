"""Controlled deterministic pipeline-stage registry."""
from pipeline.stages import PipelineStage
class StageRegistryError(ValueError): pass
class DuplicateStageError(StageRegistryError): pass
class UnknownStageError(StageRegistryError): pass
class PipelineStageRegistry:
 def __init__(self, stages:tuple[PipelineStage,...]=()): self._stages={}; [self.register(s) for s in stages]
 def register(self,stage:PipelineStage)->None:
  try: stage.validate_definition()
  except ValueError as e: raise StageRegistryError(str(e)) from e
  if stage.stage_id in self._stages: raise DuplicateStageError(stage.stage_id)
  self._stages[stage.stage_id]=stage
 def get(self,stage_id:str)->PipelineStage:
  if stage_id not in self._stages: raise UnknownStageError(stage_id)
  return self._stages[stage_id]
 def unregister(self,stage_id:str)->None: self.get(stage_id);del self._stages[stage_id]
 def ordered_stages(self)->tuple[PipelineStage,...]: return tuple(sorted(self._stages.values(),key=lambda s:(s.stage_order,s.stage_id)))
 def list_stages(self)->tuple[PipelineStage,...]: return self.ordered_stages()
