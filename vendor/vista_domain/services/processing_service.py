"""Permanent application-orchestration boundary between the GUI and processing engines."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from governance.engine import GovernanceEngine
from governance.readiness import is_etl_ready
from governance.scoring import calculate_score
from ingestion.file_loader import DatasetLoadResult
from ingestion.reference_data_repository import ReferenceDataRepository
from metadata.metadata_loader import MetadataError, MetadataLoader
from metadata.metadata_model import MetadataSchema
from metadata.schema_registry import MetadataSchemaRegistry
from models.processing_job import ProcessingJob
from models.session_state import SessionState
from models.validation_processing_result import ValidationProcessingResult
from models.validation_result import ValidationRun
from pipeline.events import EventSeverity, PipelineEventCollector, PipelineEventFactory, PipelineEventType
from pipeline.models import PipelineContext, PipelineRun, PipelineStatus, StageResult, StageStatus
from pipeline.registry import PipelineStageRegistry
from pipeline.repository import PipelineRepository, PipelineRunSummary
from pipeline.stages import ValidationStage
from profiles.profile_exporter import to_json as profile_to_json
from profiles.profile_generator import generate_profile_draft
from profiles.profile_loader import ProfileError, ProfileLoader
from profiles.profile_model import BusinessProfile
from profiles.profile_registry import ProfileRegistry
from reporting.csv_exporter import to_csv
from reporting.etl_workbook_exporter import ETLReadyExportNotAllowedError, build_etl_ready_workbook
from reporting.json_exporter import to_json
from reporting.report_builder import NoValidationOutcomeToExportError, build_validation_report
from validation.engine import ValidationEngine

_SUPPORTED_EXPORT_FORMATS = ("json", "csv")
_SUPPORTED_PROFILE_EXPORT_SUFFIXES = (".json",)


class UnsupportedExportFormatError(ValueError):
    """Raised when an export format other than 'json'/'csv' is requested."""


class ReportExportError(OSError):
    """Raised when a validation report cannot be written to disk."""


class UnsupportedProfileExportDestinationError(ValueError):
    """Raised when a profile export destination does not have a supported suffix."""


class ProfileExportError(OSError):
    """Raised when a business profile cannot be written to disk."""


_MAX_IMPORTED_PROFILE_BYTES = 1 * 1024 * 1024


class ProfileImportTooLargeError(ProfileError):
    """Raised when an imported business profile file exceeds the size limit."""


class ProfileImportInvalidError(ProfileError):
    """Raised when an imported business profile file is invalid JSON or malformed."""


class ProfileImportNameCollisionError(ProfileError):
    """Raised when an imported profile's name matches a built-in Business Profile."""


_MAX_IMPORTED_TEMPLATE_BYTES = 1 * 1024 * 1024
_MAX_IMPORTED_TEMPLATE_COLUMNS = 500


class MetadataTemplateTooLargeError(MetadataError):
    """Raised when an imported metadata template exceeds the size limit."""


class MetadataTemplateTooManyColumnsError(MetadataError):
    """Raised when an imported metadata template exceeds the column limit."""


class MetadataTemplateNameCollisionError(MetadataError):
    """Raised when an imported template's name matches a built-in schema."""


class ProcessingService:
    """The only object the GUI communicates with to run processing work.

    Real pipeline-stage execution (via ``PipelineOrchestrator``) is added as
    additional capability in a later implementation package. This class
    records observational pipeline run/event history around validation and
    governance execution — it does not invoke ``PipelineOrchestrator``. The
    GUI must never import a processing engine (``ValidationEngine``,
    ``GovernanceEngine``, or any future engine) directly.
    """

    def __init__(
        self,
        session: SessionState,
        governance_policy: Mapping[str, object],
        validation_engine: ValidationEngine | None = None,
        pipeline_repository: PipelineRepository | None = None,
        pipeline_events: PipelineEventCollector | None = None,
        reference_data_repository: ReferenceDataRepository | None = None,
        metadata_loader: MetadataLoader | None = None,
        profile_loader: ProfileLoader | None = None,
    ) -> None:
        """Accept injected collaborators; require ``session`` and ``governance_policy``.

        ``session`` is required: it must be the one ``SessionState`` instance
        the rest of the application shares, injected by whoever constructs
        this service (see ``ESIPApplication``). ``governance_policy`` is
        required for the same reason: it is the one governance configuration
        (sourced from ``config/app_settings.json`` by the composition root)
        that every governance evaluation in this service must use — there is
        no safe fallback value to invent. ``pipeline_repository`` and
        ``pipeline_events`` default to fresh instances because, unlike
        ``session``, they are this service's own internal instrumentation.
        ``reference_data_repository`` defaults to ``None``: most profiles
        never configure referential-integrity rules, so most callers pay no
        cost; a profile that does configure one against an unconfigured
        repository fails clearly the moment it is actually used (see
        ``NullReferenceDataRepository``). ``metadata_loader`` defaults to
        ``None``: if unconfigured, ``get_metadata_schema`` raises clearly
        the moment it is actually called, rather than fabricating a folder.
        ``profile_loader`` defaults to ``None`` for the same reason: this
        service is the single façade for both built-in and session-generated
        profiles (see ``list_available_profiles``/``get_profile``) -- an
        unconfigured loader simply means no built-in profiles are available
        this session, while session-generated profiles still work normally.
        """
        self._session = session
        self._governance_policy = governance_policy
        self._validation_engine = validation_engine or ValidationEngine(reference_data=reference_data_repository)
        self._pipeline_repository = pipeline_repository or PipelineRepository()
        self._pipeline_events = pipeline_events or PipelineEventCollector()
        self._pipeline_stage_registry = PipelineStageRegistry()
        self._pipeline_stage_registry.register(ValidationStage(validation_engine=self._validation_engine))
        self._metadata_loader = metadata_loader
        self._imported_schema_registry = MetadataSchemaRegistry()
        self._imported_schema_preview_name: str | None = None
        self._profile_registry = ProfileRegistry()
        self._profile_loader = profile_loader

    def run_validation(self, job: ProcessingJob) -> ValidationProcessingResult:
        """Run validation, then score and govern the result, as one pipeline request.

        Returns the validation run together with the ``DataQualityScore`` and
        ``ApprovalDecision`` it produced. Exactly one ``PipelineRun`` (with a
        validation stage and a governance stage) and one event sequence are
        recorded per call. A rejected/review-required/approved-with-warnings
        decision is a successful governance execution, never a failed stage —
        see Architectural Invariant 007: pipeline execution status must never
        represent business approval status. Only an exception during
        validation or governance produces a failed stage/run, and it is then
        re-raised unchanged.
        """
        run_id = str(uuid4())
        pipeline_started_at = datetime.now(timezone.utc)
        self._publish(PipelineEventType.PIPELINE_CREATED, "Pipeline run created for validation.", run_id, job.job_id)
        self._publish(PipelineEventType.PIPELINE_STARTED, "Validation pipeline started.", run_id, job.job_id)
        stage_started_at = datetime.now(timezone.utc)
        self._publish(PipelineEventType.STAGE_STARTED, "Validation stage started.", run_id, job.job_id, stage_id="validation")

        context = PipelineContext(session=self._session, run_id=run_id, job=job)
        stage = self._pipeline_stage_registry.get("validation")

        try:
            stage_result = stage.execute(context)
        except Exception:
            stage_completed_at = datetime.now(timezone.utc)
            failed_stage = StageResult(
                stage_id="validation", stage_name="Validation", status=StageStatus.FAILED,
                message="Validation raised an exception.", started_at=stage_started_at, completed_at=stage_completed_at,
            )
            pipeline_run = PipelineRun(
                run_id=run_id, job_id=job.job_id, status=PipelineStatus.FAILED,
                started_at=pipeline_started_at, completed_at=stage_completed_at,
                stages=(failed_stage,), warning_count=0, error_count=1,
            )
            self._pipeline_repository.save_run(pipeline_run)
            self._publish(PipelineEventType.STAGE_FAILED, "Validation stage failed.", run_id, job.job_id, stage_id="validation", severity=EventSeverity.ERROR)
            self._publish(PipelineEventType.PIPELINE_FAILED, "Validation pipeline failed.", run_id, job.job_id, severity=EventSeverity.ERROR)
            raise

        validation_run = stage_result.validation_run
        stage_completed_at = datetime.now(timezone.utc)
        has_warnings = validation_run.warning_count > 0
        stage_event = PipelineEventType.STAGE_COMPLETED_WITH_WARNINGS if has_warnings else PipelineEventType.STAGE_COMPLETED
        self._publish(stage_event, "Validation stage completed.", run_id, job.job_id, stage_id="validation")

        governance_started_at = datetime.now(timezone.utc)
        self._publish(PipelineEventType.STAGE_STARTED, "Governance stage started.", run_id, job.job_id, stage_id="governance")

        try:
            quality_score = calculate_score(validation_run, self._governance_policy)
            approval_decision = GovernanceEngine().evaluate(job, validation_run, quality_score, self._governance_policy)
        except Exception:
            governance_completed_at = datetime.now(timezone.utc)
            failed_governance_stage = StageResult(
                stage_id="governance", stage_name="Governance", status=StageStatus.FAILED,
                message="Governance evaluation raised an exception.", started_at=governance_started_at, completed_at=governance_completed_at,
            )
            pipeline_run = PipelineRun(
                run_id=run_id, job_id=job.job_id, status=PipelineStatus.FAILED,
                started_at=pipeline_started_at, completed_at=governance_completed_at,
                stages=(stage_result, failed_governance_stage), warning_count=0, error_count=1,
            )
            self._pipeline_repository.save_run(pipeline_run)
            self._publish(PipelineEventType.STAGE_FAILED, "Governance stage failed.", run_id, job.job_id, stage_id="governance", severity=EventSeverity.ERROR)
            self._publish(PipelineEventType.PIPELINE_FAILED, "Governance pipeline failed.", run_id, job.job_id, severity=EventSeverity.ERROR)
            raise

        governance_completed_at = datetime.now(timezone.utc)
        # Architectural Invariant 007: pipeline execution status must never
        # represent business approval status. The governance stage succeeded
        # (it executed without error), so it is COMPLETED regardless of
        # whether approval_decision is APPROVED, REVIEW_REQUIRED, or REJECTED.
        governance_stage = StageResult(
            stage_id="governance", stage_name="Governance", status=StageStatus.COMPLETED,
            message="Governance evaluation completed.", started_at=governance_started_at, completed_at=governance_completed_at,
        )
        pipeline_status = PipelineStatus.COMPLETED_WITH_WARNINGS if has_warnings else PipelineStatus.COMPLETED
        pipeline_run = PipelineRun(
            run_id=run_id, job_id=job.job_id, status=pipeline_status,
            started_at=pipeline_started_at, completed_at=governance_completed_at,
            stages=(stage_result, governance_stage),
            warning_count=validation_run.warning_count, error_count=validation_run.error_count,
        )
        self._pipeline_repository.save_run(pipeline_run)
        self._publish(PipelineEventType.STAGE_COMPLETED, "Governance stage completed.", run_id, job.job_id, stage_id="governance")
        pipeline_event = PipelineEventType.PIPELINE_COMPLETED_WITH_WARNINGS if has_warnings else PipelineEventType.PIPELINE_COMPLETED
        self._publish(pipeline_event, "Validation pipeline completed.", run_id, job.job_id)
        return ValidationProcessingResult(validation_run, quality_score, approval_decision)

    def _publish(
        self, event_type: PipelineEventType, message: str, run_id: str, job_id: str,
        *, stage_id: str | None = None, severity: EventSeverity = EventSeverity.INFO,
    ) -> None:
        """Publish one observational pipeline event via the shared collector."""
        self._pipeline_events.publish(
            PipelineEventFactory.create(event_type, message, run_id=run_id, job_id=job_id, stage_id=stage_id, severity=severity)
        )

    def create_job(self, loaded: DatasetLoadResult, profile: BusinessProfile) -> ProcessingJob:
        """Create a new job revision and update history, as one orchestrated step.

        Behavior is identical to calling ``SessionState.create_job`` followed
        by ``SessionState.update_history`` directly.
        """
        job = self._session.create_job(loaded, profile)
        self._session.update_history()
        return job

    def store_validation_outcome(self, result: ValidationProcessingResult) -> None:
        """Store a validation run and its governance evaluation, then sync history.

        One orchestrated transition: SessionState.store_validation_outcome
        followed by SessionState.update_history, so the active job's history
        row reflects the outcome just stored -- mirroring create_job's
        existing create-then-update-history composition.
        """
        self._session.store_validation_outcome(result.validation_run, result.quality_score, result.approval_decision)
        self._session.update_history()

    def store_validation_result(self, run: ValidationRun) -> None:
        """Deprecated: use ``store_validation_outcome`` instead.

        Stores only the validation run; does not populate governance state.
        Kept for this package and forwards to ``SessionState.store_run``,
        which already clears ``quality_score``/``approval_decision`` to
        ``None`` -- the correct state for a run with no governance evaluation
        attached. Removal is deferred to a later API-cleanup package.
        """
        self._session.store_run(run)

    def get_metadata_schema(self, name: str) -> MetadataSchema:
        """Return the named MetadataSchema. Read-only passthrough to MetadataLoader.

        Raises MetadataError if unconfigured, missing, or invalid -- never
        swallowed, so callers can distinguish "no schema configured" (a
        BusinessProfile with metadata_schema_name=None, checked by the
        caller before calling this) from "a named schema failed to load."
        """
        if self._metadata_loader is None:
            raise MetadataError("No metadata loader is configured.")
        return self._metadata_loader.load(name)

    def import_metadata_template(self, path: Path) -> MetadataSchema:
        """Import a user-selected MetadataSchema JSON file as a session-scoped preview.

        Never touches metadata/definitions/: the file is only read, never
        copied, moved, or persisted. File-size is checked before any JSON
        parsing. Structural validation is delegated entirely to
        MetadataLoader (unchanged) -- this method only adds the
        session-specific size/column/collision checks the architecture
        requires to live in the import workflow, not in MetadataLoader.
        """
        size = path.stat().st_size
        if size > _MAX_IMPORTED_TEMPLATE_BYTES:
            raise MetadataTemplateTooLargeError(f"'{path.name}' exceeds the maximum import size of {_MAX_IMPORTED_TEMPLATE_BYTES} bytes.")

        schema = MetadataLoader.load_definition(path)
        self._validate_imported_schema(schema)
        self._imported_schema_registry.register(schema, replace=True)
        self._imported_schema_preview_name = schema.name
        return schema

    def register_designed_schema(self, schema: MetadataSchema) -> MetadataSchema:
        """Register a Designer-built schema as the session-scoped imported preview.

        Reuses the exact built-in-collision and column-count checks used by
        import_metadata_template() -- there is no file-size check here since
        no file is involved. Same registry, same replace-by-name semantics,
        same "becomes the current preview" behavior as an imported template.
        """
        self._validate_imported_schema(schema)
        self._imported_schema_registry.register(schema, replace=True)
        self._imported_schema_preview_name = schema.name
        return schema

    def _validate_imported_schema(self, schema: MetadataSchema) -> None:
        """Shared session-import checks: column-count limit and built-in-name collision."""
        if len(schema.columns) > _MAX_IMPORTED_TEMPLATE_COLUMNS:
            raise MetadataTemplateTooManyColumnsError(f"'{schema.name}' exceeds the maximum of {_MAX_IMPORTED_TEMPLATE_COLUMNS} columns.")

        if self._metadata_loader is not None:
            try:
                built_in_names = self._metadata_loader.list()
            except MetadataError:
                built_in_names = ()
            if schema.name in built_in_names:
                raise MetadataTemplateNameCollisionError(f"'{schema.name}' matches a built-in metadata schema name.")

    def get_imported_schema_preview(self) -> MetadataSchema | None:
        """Return the current session-imported schema preview, if any."""
        if self._imported_schema_preview_name is None:
            return None
        return self._imported_schema_registry.get(self._imported_schema_preview_name)

    def clear_imported_schema_preview(self) -> None:
        """Clear the current imported-schema preview without deregistering it."""
        self._imported_schema_preview_name = None

    def generate_and_register_profile(self, schema: MetadataSchema) -> BusinessProfile:
        """Generate a structural-only BusinessProfile draft from a MetadataSchema
        and register it in the session ProfileRegistry.

        Only expected_headers/required_columns/duplicate_columns/
        missing_value_columns/expected_data_types are populated -- business
        rules, cross-column rules, referential-integrity rules, and any
        downstream configuration are never generated. Never persisted:
        the resulting BusinessProfile exists only for this session, and
        the source MetadataSchema is never mutated.
        """
        draft = generate_profile_draft(schema)
        profile = draft.build()
        self._profile_registry.register(profile, replace=True)
        return profile

    def register_profile(self, profile: BusinessProfile) -> BusinessProfile:
        """Register an already-built BusinessProfile (e.g. from ProfileDesignerView)
        into the session ProfileRegistry. Never persisted; never touches disk.
        """
        self._profile_registry.register(profile, replace=True)
        return profile

    def get_session_profile(self, name: str) -> BusinessProfile:
        """Return a named session-registered BusinessProfile. Read-only passthrough."""
        return self._profile_registry.get(name)

    def import_profile(self, path: Path) -> BusinessProfile:
        """Import a user-selected BusinessProfile JSON file as a session-scoped profile.

        Never touches profiles/definitions/: the file is only read, never
        copied, moved, or persisted. File size is checked before any JSON
        parsing. Structural validation is delegated entirely to
        ProfileLoader (unchanged) -- this method only adds the
        session-specific size/collision checks the architecture requires to
        live in the import workflow, not in ProfileLoader. A name collision
        with an existing *session* profile is allowed and simply replaces
        it (ProfileRegistry.register(replace=True)); only built-in names are
        protected.
        """
        size = path.stat().st_size
        if size > _MAX_IMPORTED_PROFILE_BYTES:
            raise ProfileImportTooLargeError("The selected profile exceeds the 1 MB limit.")

        try:
            profile = ProfileLoader.load_definition(path)
        except ProfileError as error:
            raise ProfileImportInvalidError("The selected file is not a valid VISTA Business Profile.") from error

        if self._profile_loader is not None:
            try:
                built_in_names = self._profile_loader.list_profiles()
            except ProfileError:
                built_in_names = ()
            if profile.name in built_in_names:
                raise ProfileImportNameCollisionError("An imported profile cannot use the name of a built-in Business Profile.")

        self._profile_registry.register(profile, replace=True)
        return profile

    def export_profile(self, profile_name: str, destination: Path) -> Path:
        """Export a session-registered BusinessProfile to a JSON file.

        Always resolves the named profile from the session ProfileRegistry
        (never a ProfileDraft directly) and serializes it with
        profiles.profile_exporter. Only a .json destination is supported;
        nothing is exported automatically or from any other source.
        """
        if destination.suffix not in _SUPPORTED_PROFILE_EXPORT_SUFFIXES:
            raise UnsupportedProfileExportDestinationError(f"Unsupported profile export destination: {destination!r}")

        profile = self.get_session_profile(profile_name)
        content = profile_to_json(profile)
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content, encoding="utf-8")
        except OSError as error:
            raise ProfileExportError(f"Unable to write business profile to '{destination}'.") from error
        return destination

    def list_session_profiles(self) -> tuple[str, ...]:
        """Return the names of all session-registered BusinessProfiles."""
        return self._profile_registry.list()

    def list_available_profiles(self) -> tuple[str, ...]:
        """Return built-in + session profile names, merged and deduplicated.

        A session-generated name that matches a built-in name appears only
        once in this list -- disk is never touched, read again, or modified
        to produce this merge.
        """
        built_in_names: tuple[str, ...] = ()
        if self._profile_loader is not None:
            try:
                built_in_names = self._profile_loader.list_profiles()
            except ProfileError:
                built_in_names = ()
        return tuple(sorted(set(built_in_names) | set(self._profile_registry.list())))

    def get_profile(self, name: str) -> BusinessProfile:
        """Return a named profile: a session-generated one first, else the built-in one.

        Session profiles take precedence purely within this lookup, never by
        modifying disk. Raises the existing ProfileError if neither a
        session-registered nor a built-in profile matches.
        """
        try:
            return self._profile_registry.get(name)
        except ProfileError:
            pass
        if self._profile_loader is None:
            raise ProfileError(f"Business profile '{name}' was not found.")
        return self._profile_loader.load_profile(name)

    def clear_validation_state(self) -> None:
        """Undo the active job's validation run, then sync history.

        One orchestrated transition: SessionState.clear_validation_state
        followed by SessionState.update_history, so the active job's history
        row reverts to the unvalidated state along with the rest of SessionState.
        """
        self._session.clear_validation_state()
        self._session.update_history()

    def get_latest_pipeline_summary(self, job_id: str) -> PipelineRunSummary | None:
        """Return the most recent recorded PipelineRunSummary for a job, if any.

        Read-only passthrough to the internally-owned PipelineRepository --
        the GUI must never hold a reference to the repository itself.
        """
        return self._pipeline_repository.get_latest_summary(job_id)

    def export_validation_report(self, format: str, output_directory: Path) -> Path:
        """Export the active job's completed validation/governance outcome to a file.

        Supported formats: "json" (canonical -- metadata, validation,
        governance, pipeline, and findings) and "csv" (findings only, no
        metadata). Raises NoValidationOutcomeToExportError if the active job
        has not yet been validated. Only the active job is exportable --
        historical jobs are not, since SessionState.history retains only a
        reduced JobSummary, not the full outcome. The active job's dataset
        is never read; only DatasetMetadata and existing safe result models
        are used.
        """
        if format not in _SUPPORTED_EXPORT_FORMATS:
            raise UnsupportedExportFormatError(f"Unsupported export format: {format!r}")

        job = self._session.active_job
        if job is None or self._session.validation_run is None or self._session.quality_score is None or self._session.approval_decision is None:
            raise NoValidationOutcomeToExportError("No completed validation outcome is available to export.")

        pipeline_summary = self.get_latest_pipeline_summary(job.job_id)
        report = build_validation_report(
            job_id=job.job_id, metadata=job.metadata, profile_name=job.profile.name, created_at=job.created_at,
            validation_run=self._session.validation_run, quality_score=self._session.quality_score,
            approval_decision=self._session.approval_decision, pipeline_summary=pipeline_summary,
        )

        content = to_json(report) if format == "json" else to_csv(report)
        path = output_directory / f"validation_report_{job.job_id}_{report.generated_at:%Y%m%dT%H%M%SZ}.{format}"
        try:
            output_directory.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        except OSError as error:
            raise ReportExportError(f"Unable to write validation report to '{path}'.") from error
        return path

    def export_etl_ready_dataset(self, output_directory: Path) -> Path:
        """Export the active job's exact validated dataset, packaged with its
        governance/validation summary and (where available) metadata
        context, as an XLSX workbook for downstream ETL handoff.

        Raises NoValidationOutcomeToExportError if the active job has not
        yet been validated (same condition export_validation_report checks).
        Raises ETLReadyExportNotAllowedError if the current outcome is not
        ETL Ready per governance.readiness.is_etl_ready -- a rejected,
        review-required, or stale outcome must never produce this export.
        Only the active job's own dataset is used; it is read, never
        mutated (see build_etl_ready_workbook).
        """
        job = self._session.active_job
        if job is None or self._session.validation_run is None or self._session.quality_score is None or self._session.approval_decision is None:
            raise NoValidationOutcomeToExportError("No completed validation outcome is available to export.")

        if not is_etl_ready(self._session.approval_decision, self._session.validation_stale):
            raise ETLReadyExportNotAllowedError("This dataset is not currently approved for ETL handoff.")

        pipeline_summary = self.get_latest_pipeline_summary(job.job_id)
        report = build_validation_report(
            job_id=job.job_id, metadata=job.metadata, profile_name=job.profile.name, created_at=job.created_at,
            validation_run=self._session.validation_run, quality_score=self._session.quality_score,
            approval_decision=self._session.approval_decision, pipeline_summary=pipeline_summary,
        )

        metadata_schema: MetadataSchema | None = None
        if job.profile.metadata_schema_name:
            try:
                metadata_schema = self.get_metadata_schema(job.profile.metadata_schema_name)
            except MetadataError:
                metadata_schema = None

        workbook = build_etl_ready_workbook(report, job.dataset, metadata_schema, job.profile.metadata_schema_name)

        path = output_directory / f"etl_ready_{job.job_id}_{report.generated_at:%Y%m%dT%H%M%SZ}.xlsx"
        try:
            output_directory.mkdir(parents=True, exist_ok=True)
            workbook.save(path)
        except OSError as error:
            raise ReportExportError(f"Unable to write ETL-ready workbook to '{path}'.") from error
        return path
