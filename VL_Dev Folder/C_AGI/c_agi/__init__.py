"""Autonomous Virtual Layer operator package."""

from .agent_surface import AGENT_SURFACE_MANIFEST, AgentInvocation, AgentRole, AgentSurfaceArtifact, AgentSurfaceEngine
from .code_synthesis import CodeSynthesisEngine, PatchProposal, ProofReceipt
from .codonic_quine import CODONIC_QUINE_MANIFEST, CodonicQuineEngine, CodonicQuineSeed, GroundState, TransformCoordinate
from .daemon import AutonomousDaemon, DaemonConfig
from .dataset_acquisition import DATASET_ACQUISITION_MANIFEST, AcquiredDatasetFile, DatasetAcquisitionArtifact, DatasetAcquisitionEngine, DatasetPassiveBlock, DatasetSchemaColumn
from .dynamic_synthesis import DynamicCodeSynthesizer, SynthesisResult
from .dataset_shape_compression import DATASET_SHAPE_COMPRESSION_MANIFEST, DatasetShapeAtom, DatasetShapeCompressionArtifact, DatasetShapeCompressionEngine, DatasetTransformCoordinate, InformationSplat, load_dataset_shape_compression_artifact
from .external_research import ExternalPaperNode, ExternalResearchArtifact, ExternalResearchStructurer
from .frontier import dedupe_tasks, filter_new_tasks, task_fingerprint
from .frontier_seed import idle_seed_basis, seed_idle_frontier
from .gap_planner import tasks_from_self_model_gaps, tasks_from_weak_actions
from .memory import LedgerStore
from .metadata_channel import METADATA_CHANNEL_MANIFEST, MetadataChannelCapsule, MetadataChannelPersister, MetadataHeader
from .model_acquisition import MODEL_ACQUISITION_MANIFEST, AcquiredModelFile, ModelAcquisitionArtifact, ModelAcquisitionEngine
from .model_vl_compression import MODEL_VL_COMPRESSION_MANIFEST, ModelVLCompressionArtifact, ModelVLCompressionEngine, PredictiveKernelProjection
from .operator import AutonomousOperator
from .operation_planner import CAPABILITY_MANIFEST_PATH, OperationPlanner, PlannedOperationSet
from .passive_memory import PASSIVE_REHYDRATION_MANIFEST, PassiveMemoryRehydrator, PassiveMemorySource, PassiveRehydrationArtifact
from .patch_application import ImplementationReceipt, PatchApplicationEngine, PatchOperation, PatchPlan
from .pretrained_model_ingestion import PRETRAINED_MODEL_INGESTION_MANIFEST, PretrainedModelIngestionArtifact, PretrainedModelIngestionEngine
from .present_attention_index import PresentAttentionArtifact, PresentAttentionIndex, PresentRoute
from .scheduler import Scheduler
from .self_model import CapabilityNode, SelfModelArtifact, SelfModelEngine
from .shape_reducer import SHAPE_LAW_MANIFEST, ShapeLaw, ShapeLawArtifact, ShapePressureReducer
from .types import ActionRecord, CycleRecord, ObservationRecord, TaskNode, observation_fingerprint

__all__ = [
    "ActionRecord",
    "AcquiredDatasetFile",
    "AGENT_SURFACE_MANIFEST",
    "AgentInvocation",
    "AgentRole",
    "AgentSurfaceArtifact",
    "AgentSurfaceEngine",
    "AutonomousDaemon",
    "AutonomousOperator",
    "CodeSynthesisEngine",
    "CODONIC_QUINE_MANIFEST",
    "CodonicQuineEngine",
    "CodonicQuineSeed",
    "CycleRecord",
    "DATASET_ACQUISITION_MANIFEST",
    "DatasetAcquisitionArtifact",
    "DatasetAcquisitionEngine",
    "DatasetPassiveBlock",
    "DatasetSchemaColumn",
    "DynamicCodeSynthesizer",
    "DATASET_SHAPE_COMPRESSION_MANIFEST",
    "DatasetShapeAtom",
    "DatasetShapeCompressionArtifact",
    "DatasetShapeCompressionEngine",
    "DatasetTransformCoordinate",
    "ExternalPaperNode",
    "ExternalResearchArtifact",
    "ExternalResearchStructurer",
    "CAPABILITY_MANIFEST_PATH",
    "LedgerStore",
    "load_dataset_shape_compression_artifact",
    "METADATA_CHANNEL_MANIFEST",
    "MetadataChannelCapsule",
    "MetadataChannelPersister",
    "MetadataHeader",
    "MODEL_VL_COMPRESSION_MANIFEST",
    "MODEL_ACQUISITION_MANIFEST",
    "AcquiredModelFile",
    "ModelAcquisitionArtifact",
    "ModelAcquisitionEngine",
    "ModelVLCompressionArtifact",
    "ModelVLCompressionEngine",
    "ObservationRecord",
    "observation_fingerprint",
    "PatchProposal",
    "PASSIVE_REHYDRATION_MANIFEST",
    "PassiveMemoryRehydrator",
    "PassiveMemorySource",
    "PassiveRehydrationArtifact",
    "PatchApplicationEngine",
    "PatchOperation",
    "PatchPlan",
    "PRETRAINED_MODEL_INGESTION_MANIFEST",
    "PretrainedModelIngestionArtifact",
    "PretrainedModelIngestionEngine",
    "PresentAttentionArtifact",
    "PresentAttentionIndex",
    "PresentRoute",
    "PredictiveKernelProjection",
    "OperationPlanner",
    "PlannedOperationSet",
    "ProofReceipt",
    "ImplementationReceipt",
    "InformationSplat",
    "GroundState",
    "Scheduler",
    "CapabilityNode",
    "SelfModelArtifact",
    "SelfModelEngine",
    "SHAPE_LAW_MANIFEST",
    "ShapeLaw",
    "ShapeLawArtifact",
    "ShapePressureReducer",
    "TaskNode",
    "TransformCoordinate",
    "dedupe_tasks",
    "filter_new_tasks",
    "idle_seed_basis",
    "seed_idle_frontier",
    "task_fingerprint",
    "tasks_from_self_model_gaps",
    "tasks_from_weak_actions",
]
