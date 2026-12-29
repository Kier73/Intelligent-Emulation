"""Intelligent Emulation v2: bounded, evidence-bearing system emulation."""

from .kernel import (
    EmulatedState,
    EmulationFault,
    ExecutionReceipt,
    Invariant,
    Operation,
    StepResult,
    SystemDefinition,
    execute_step,
    run_program,
)
from .byte_language import ByteTraceModel, infer_byte_trace
from .bit_prediction import BitTraceModel, infer_bit_trace
from .boolean_flow import (
    BooleanFlowRefused, BooleanObservableFlow, BooleanStatePrediction,
    BooleanStateFlow, infer_boolean_observable_flow, infer_boolean_state_flow,
)
from .cross_lane import (
    CrossLaneError, CrossLaneRelation, CrossLaneDiscoveryReport,
    CrossLaneProbePlan, MultiLaneRelation, MultiLaneDiscoveryReport, MultiLaneProbePlan,
    discover_cross_lane_relations, plan_cross_lane_probe, discover_multi_lane_relations,
    plan_multi_lane_probe,
)
from .discovery_memory import DiscoveryMemoryError, record_cross_lane_discoveries
from .adapters import compile_finite_ground
from .correspondence import (
    CorrespondenceReport, CorrespondenceWitness, GroundCorrespondence,
    verify_correspondence,
)
from .relational import (
    FiniteGroundRuntime, GroundRuntimeState, GroundStepReceipt, GroundStepResult,
)
from .model import (
    CongruenceReport, CongruenceWitness, Evidence, EvidenceStatus,
    FiniteSystemGround, ModelError, TransitionEvidence,
)
from .genome import EmulationGenome, compile_genome
from .polynomial_model_adapter import (
    PolynomialModelAdapterError, VerifiedPolynomialModelImport,
    import_verified_polynomial_model,
)
from .trace_ground import ground_from_traces
from .trace import TraceBundle, TraceComparison, compare_trace_bundles, load_trace_jsonl, trace_to_jsonl
from .cpu6502_adapter import (
    build_cpu6502_system, predict_cpu6502_semantic_transition,
    run_cpu6502_program,
)
from .microvm import (
    Instruction, VMRun, build_microvm_system, reference_run_microvm, run_microvm,
    encode_instruction, encode_program, decode_instruction,
    run_bytecode_microvm, reference_run_bytecode_microvm, run_genome_microvm,
)
from .microvm_correspondence import MicroVMRealizerComparison, compare_microvm_realizers
from .microvm_6502_correspondence import (
    MicroVM6502Comparison, compare_microvm_to_6502,
    compile_microvm_subset_to_6502,
)
from .observer_quotient import (
    ObserverGroundQuotient, ObserverGroundQuotientRefused,
    minimize_observer_ground,
)
from .active_ground import ActiveGroundSession, GroundHypothesis, HypothesisError, plan_distinguishing_probe
from .measurement import (
    ObserverComposition, TaskSufficiencyWitness, TaskSufficiencyReport,
    MeasurementCandidate, ObserverMeasurementPlan, TaskObserverAssessment,
    compose_observer, check_task_sufficiency, plan_observer_acquisition,
    assess_composed_observer,
)
from .interchange import (
    InterchangeError, ModelEnvelope, ObservationEnvelope,
    VerificationOutcome, VerificationRecord,
)
from .transition_evidence import TransitionEvidenceBundle
from .composition import CompositionError, ComposedTransitionBundle, compose_transition_bundles
from .external_ground_adapters import (
    ExternalGroundAdapterError, GroundImportResult,
    import_vgi_signal8_ground, import_vl64_affine_ground,
)
from .structural_vision_adapter import (
    StructuralVisionAdapterError, import_structural_vision_report,
)
from .recovery_adapter import (
    RecoveryAdapterError, RecoveryCheckpointEnvelope,
    import_filevisor_recovery_envelope,
)
from .ecpu_checkpoint_adapter import (
    ECPUCheckpointAdapterError, ECPUNavigableCheckpointEnvelope,
    import_ecpu_navigable_checkpoint,
)
from .recovery_continuity import (
    RecoveryContinuityError, RecoveryContinuityAssessment, RecoveryContinuityGate,
)
from .vlk_k1_adapter import (
    VLKK1AdapterError, VLKK1Import, VLKK1Request, VLKK1Result,
    VLKK1ResourceLimit, affine_ground_cost, evaluate_vlk_k1_reference,
    import_vlk_k1_request, verify_vlk_k1_result,
)
from .vdna_adapter import (
    VDNAStrandAdapterError, VDNAStrandHeader, VDNAStrandImport,
    decode_vdnat, encode_vdnat, import_vdna_strand, import_vdna_text,
    parse_vdna_strand,
)
from .gtn_adapter import (
    GTNAdapterError, GTNHeader, GTNLocus, GTNImport,
    import_gtn_container, parse_gtn_container,
)
from .vdna2_adapter import (
    VDNA2AdapterError, VDNA2Header, VDNA2Locus, VDNA2Adapter,
    VDNA2KoopmanSkip, VDNA2PipelineOp, VDNA2Import,
    decode_vdna2_acgt, encode_vdna2_acgt, parse_vdna2_bytecode,
    import_vdna2_acgt, verify_vdna2_native_result,
)
from .vdna_orf_adapter import (
    VDNAORFAdapterError, VDNAORFResult, execute_vdna_orf,
)
from .gtns_adapter import (
    GTNSAdapterError, GTNSManifest, GTNSImport,
    parse_gtns_container, import_gtns_container,
    verify_gtns_native_result,
)
from .vl_capsule_adapter import (
    VLCapsuleAdapterError, VLCapsuleImport, import_vl_key_state_capsule,
)
from .istar8_adapter import (
    IStar8AdapterError, IStar8Import, import_istar8_descriptor,
    bind_istar8_descriptor_to_capsule,
)
from .structural_memory import (
    WAL256_RECORD_BYTES, StructuralMemoryError, MemoryStatus, MemoryFact,
    StructuralMemoryRevision, StructuralMemoryDecision, WAL256Entry,
    encode_wal256_record, verify_wal256_bytes, StructuralMemoryStore,
)
from .range_first_sensing import (
    RangePlanningError, RangeStreamLayout, TileRect, TilePoint,
    RangeRequest, RangeFirstPlan, RangeFirstSensingPlanner,
)
from .observer_quorum import (
    ObserverQuorumError, PreconditionWitness, ObserverReceipt,
    VGIMorphismWitness, InquiryPolicy, InquirySelection, QuorumPolicy,
    QuorumDecision, evaluate_multi_observer_quorum, verify_cross_isa_quorum,
)
from .adaptive_interpreter import (
    CAPABILITY_ENVELOPE_SCHEMA, INTERPRETER_SCHEMA, REQUIRED_CAPABILITY_FIELDS,
    SYNTHESIS_REPORT_SCHEMA, AdaptiveInterpreterGenerator, AdaptiveSynthesisError,
    BlackBoxOracle, BoundaryProfile, DiscrepancyWitness, OracleInterfaceSpec,
    RefinementStep, SynthesisReport, SynthesizedInterpreter,
    build_capability_envelope, compute_capability_envelope_sha256,
    solve_linear_mod, validate_capability_envelope,
)

__all__ = [
    "EmulatedState", "EmulationFault", "ExecutionReceipt", "Invariant",
    "Operation", "StepResult", "SystemDefinition", "execute_step",
    "run_program", "ByteTraceModel", "infer_byte_trace", "BitTraceModel", "infer_bit_trace",
    "BooleanFlowRefused", "BooleanObservableFlow", "BooleanStatePrediction",
    "BooleanStateFlow", "infer_boolean_observable_flow", "infer_boolean_state_flow",
    "run_program", "ByteTraceModel", "infer_byte_trace",
    "CrossLaneError", "CrossLaneRelation", "CrossLaneDiscoveryReport",
    "CrossLaneProbePlan", "MultiLaneRelation", "MultiLaneDiscoveryReport", "MultiLaneProbePlan",
    "discover_cross_lane_relations", "plan_cross_lane_probe", "discover_multi_lane_relations",
    "plan_multi_lane_probe",
    "DiscoveryMemoryError", "record_cross_lane_discoveries",
    "Evidence", "EvidenceStatus", "TransitionEvidence", "FiniteSystemGround",
    "CongruenceWitness", "CongruenceReport", "ModelError", "compile_finite_ground",
    "FiniteGroundRuntime", "GroundRuntimeState", "GroundStepReceipt", "GroundStepResult",
    "GroundCorrespondence", "CorrespondenceWitness", "CorrespondenceReport", "verify_correspondence",
    "Instruction", "VMRun",
    "build_microvm_system", "reference_run_microvm", "run_microvm",
    "encode_instruction", "encode_program", "decode_instruction",
    "run_bytecode_microvm", "reference_run_bytecode_microvm", "run_genome_microvm",
    "EmulationGenome", "compile_genome", "PolynomialModelAdapterError",
    "VerifiedPolynomialModelImport", "import_verified_polynomial_model", "TraceBundle", "TraceComparison", "compare_trace_bundles", "load_trace_jsonl", "trace_to_jsonl",
    "build_cpu6502_system", "predict_cpu6502_semantic_transition",
    "run_cpu6502_program", "ground_from_traces",
    "MicroVMRealizerComparison", "compare_microvm_realizers",
    "MicroVM6502Comparison", "compare_microvm_to_6502",
    "compile_microvm_subset_to_6502",
    "ObserverGroundQuotient", "ObserverGroundQuotientRefused",
    "minimize_observer_ground",
    "ObserverComposition", "TaskSufficiencyWitness", "TaskSufficiencyReport",
    "MeasurementCandidate", "ObserverMeasurementPlan", "TaskObserverAssessment",
    "compose_observer", "check_task_sufficiency", "plan_observer_acquisition",
    "assess_composed_observer",
    "GroundHypothesis", "HypothesisError", "ActiveGroundSession",
    "plan_distinguishing_probe",
    "ObservationEnvelope", "ModelEnvelope", "VerificationRecord",
    "VerificationOutcome", "InterchangeError", "TransitionEvidenceBundle",
    "CompositionError", "ComposedTransitionBundle", "compose_transition_bundles",
    "GroundImportResult", "ExternalGroundAdapterError",
    "import_vgi_signal8_ground", "import_vl64_affine_ground",
    "StructuralVisionAdapterError", "import_structural_vision_report",
    "RecoveryAdapterError", "RecoveryCheckpointEnvelope",
    "import_filevisor_recovery_envelope",
    "ECPUCheckpointAdapterError", "ECPUNavigableCheckpointEnvelope",
    "import_ecpu_navigable_checkpoint",
    "RecoveryContinuityError", "RecoveryContinuityAssessment", "RecoveryContinuityGate",
    "VLKK1AdapterError", "VLKK1ResourceLimit", "VLKK1Request",
    "VLKK1Result", "VLKK1Import", "import_vlk_k1_request",
    "affine_ground_cost", "evaluate_vlk_k1_reference",
    "verify_vlk_k1_result",
    "VDNAStrandAdapterError", "VDNAStrandHeader", "VDNAStrandImport",
    "decode_vdnat", "encode_vdnat", "parse_vdna_strand",
    "import_vdna_strand", "import_vdna_text",
    "GTNAdapterError", "GTNHeader", "GTNLocus", "GTNImport",
    "parse_gtn_container", "import_gtn_container",
    "VDNA2AdapterError", "VDNA2Header", "VDNA2Locus", "VDNA2Adapter",
    "VDNA2KoopmanSkip", "VDNA2PipelineOp", "VDNA2Import",
    "decode_vdna2_acgt", "encode_vdna2_acgt", "parse_vdna2_bytecode",
    "import_vdna2_acgt", "verify_vdna2_native_result",
    "VDNAORFAdapterError", "VDNAORFResult", "execute_vdna_orf",
    "GTNSAdapterError", "GTNSManifest", "GTNSImport",
    "parse_gtns_container", "import_gtns_container", "verify_gtns_native_result",
    "VLCapsuleAdapterError", "VLCapsuleImport", "import_vl_key_state_capsule",
    "IStar8AdapterError", "IStar8Import", "import_istar8_descriptor",
    "bind_istar8_descriptor_to_capsule",
    "WAL256_RECORD_BYTES", "StructuralMemoryError", "MemoryStatus",
    "MemoryFact", "StructuralMemoryRevision", "StructuralMemoryDecision",
    "WAL256Entry", "encode_wal256_record", "verify_wal256_bytes",
    "StructuralMemoryStore",
    "RangePlanningError", "RangeStreamLayout", "TileRect", "TilePoint",
    "RangeRequest", "RangeFirstPlan", "RangeFirstSensingPlanner",
    "ObserverQuorumError", "PreconditionWitness", "ObserverReceipt",
    "VGIMorphismWitness", "InquiryPolicy", "InquirySelection", "QuorumPolicy",
    "QuorumDecision", "evaluate_multi_observer_quorum", "verify_cross_isa_quorum",
    "CAPABILITY_ENVELOPE_SCHEMA", "INTERPRETER_SCHEMA", "REQUIRED_CAPABILITY_FIELDS",
    "SYNTHESIS_REPORT_SCHEMA", "AdaptiveInterpreterGenerator", "AdaptiveSynthesisError",
    "BlackBoxOracle", "BoundaryProfile", "DiscrepancyWitness", "OracleInterfaceSpec",
    "RefinementStep", "SynthesisReport", "SynthesizedInterpreter",
    "build_capability_envelope", "compute_capability_envelope_sha256",
    "solve_linear_mod", "validate_capability_envelope",
]
