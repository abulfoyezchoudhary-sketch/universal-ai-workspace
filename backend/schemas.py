from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

TaskLifecycleState = Literal[
    "Draft",
    "Awaiting plan approval",
    "Queued",
    "Running",
    "Waiting for user",
    "Waiting for external service",
    "Pausing",
    "Paused",
    "Cancelling",
    "Cancelled",
    "Retrying",
    "Failed",
    "Completed with warnings",
    "Completed and verified",
]

RiskLevel = Literal["low", "moderate", "high"]

ConnectorStatus = Literal[
    "Not configured",
    "Requires user sign-in",
    "Requires API credentials",
    "Ready but not yet tested",
    "Connected and verified",
    "Temporarily unavailable",
    "Unsupported",
    "Blocked by provider requirements",
]


class UserPreference(BaseModel):
    theme: str = "obsidian-editorial"
    default_browser: str = "chromium"
    secondary_browser: str = "firefox"
    preferred_model_id: str = "local-ollama-qwen2.5"
    privacy_local_only: bool = False
    export_directory: str = "./Projects"
    max_concurrent_workers: int = 2
    max_wall_clock_sec: int = 1800
    max_retries_per_node: int = 2
    min_free_disk_mb: int = 256
    approved_roots: List[str] = Field(default_factory=lambda: ["./Projects", "./workspace_sandbox"])
    approved_domains: List[str] = Field(default_factory=lambda: ["127.0.0.1", "localhost"])


class ModelProvider(BaseModel):
    provider_id: str
    name: str
    adapter_type: Literal["ollama", "openai_compat", "anthropic", "huggingface", "local_deterministic"]
    base_url: str
    auth_secret_ref: Optional[str] = None
    capabilities: List[str] = Field(default_factory=list)
    privacy_policy: Literal["local", "external_cloud"] = "local"
    status: ConnectorStatus = "Not configured"
    last_tested_at: Optional[str] = None
    last_error: Optional[str] = None


class ModelDefinition(BaseModel):
    model_id: str
    provider_id: str
    name: str
    version: str = "latest"
    license: str = "Apache-2.0"
    openness: Literal["open_source", "open_weight", "proprietary_api"] = "open_weight"
    modalities: List[str] = Field(default_factory=lambda: ["text", "reasoning", "code"])
    context_limit: int = 32768
    required_vram_gb: Optional[float] = None
    endpoint_ref: str = ""
    status: ConnectorStatus = "Ready but not yet tested"


class BrowserProfile(BaseModel):
    profile_id: str
    browser_type: str
    executable_path: str
    profile_path: str
    user_label: str
    persistent_session: bool = True
    allowed_domains: List[str] = Field(default_factory=lambda: ["127.0.0.1", "localhost"])
    status: Literal["closed", "open", "waiting_user", "error"] = "closed"
    active_url: str = ""


class ApplicationDefinition(BaseModel):
    application_id: str
    name: str
    executable: str
    version: str = "unknown"
    adapter_type: Literal["cli", "scripting_api", "ui_automation", "browser_controlled"] = "cli"
    permissions: List[str] = Field(default_factory=list)
    capabilities: List[str] = Field(default_factory=list)
    available: bool = False
    limitations: str = ""
    last_verified_at: Optional[str] = None


class ToolDefinition(BaseModel):
    tool_name: str
    version: str = "1.0.0"
    description: str
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)
    permission_scope: str
    risk_level: RiskLevel = "low"
    adapter: str
    idempotent: bool = True
    verification_method: str = "schema_and_file_check"


class AgentDefinition(BaseModel):
    agent_id: str
    role: str
    instructions: str
    allowed_tools: List[str]
    model_preference: str = "auto"
    memory_scope: Literal["project", "session", "none"] = "project"
    max_steps: int = 20


class Asset(BaseModel):
    asset_id: str
    project_id: str
    file_path: str
    file_type: str
    size_bytes: int
    sha256: str
    origin: Literal["user_import", "tool_output", "generated", "transformed", "report"]
    version: int = 1
    task_id: Optional[str] = None
    node_id: Optional[str] = None
    created_at: str = ""


class QualityCheck(BaseModel):
    check_id: str
    task_id: str
    criterion: str
    method: str
    result: Literal["passed", "failed", "not_run", "manual_review"]
    evidence: str
    severity: Literal["info", "warning", "high", "critical"] = "info"
    mandatory: bool = True
    created_at: str = ""


class ApprovalRequest(BaseModel):
    approval_id: str
    task_id: str
    node_id: Optional[str] = None
    action_summary: str
    target: str
    risk_level: RiskLevel
    consequence: str
    reversibility: str
    decision: Literal["pending", "approved", "rejected", "expired"] = "pending"
    decided_by: Optional[str] = None
    created_at: str = ""
    decided_at: Optional[str] = None


class TaskNode(BaseModel):
    node_id: str
    purpose: str
    agent_id: str = "orchestrator"
    tool_name: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    outputs: Dict[str, Any] = Field(default_factory=dict)
    dependencies: List[str] = Field(default_factory=list)
    permission_scope: str = "workspace.read"
    risk_level: RiskLevel = "low"
    idempotent: bool = True
    timeout_sec: int = 120
    max_retries: int = 2
    attempts: int = 0
    state: Literal["pending", "running", "awaiting_approval", "completed", "failed", "skipped", "cancelled"] = "pending"
    verification_status: Literal["unverified", "passed", "failed"] = "unverified"
    error_category: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


class Task(BaseModel):
    task_id: str
    project_id: str
    correlation_id: str
    objective: str
    success_criteria: List[str] = Field(default_factory=list)
    state: TaskLifecycleState = "Draft"
    current_phase: str = "Planning"
    current_action: str = "Awaiting plan approval"
    active_target: str = "None"
    priority: int = 5
    nodes: List[TaskNode] = Field(default_factory=list)
    checkpoint_node_id: Optional[str] = None
    revision_notes: List[str] = Field(default_factory=list)
    completion_report: Optional[Dict[str, Any]] = None
    created_at: str = ""
    updated_at: str = ""


class Project(BaseModel):
    project_id: str
    title: str
    brief: str
    directory: str
    lifecycle_state: Literal["active", "archived"] = "active"
    created_at: str = ""
    updated_at: str = ""


class AuditEvent(BaseModel):
    event_id: Optional[int] = None
    correlation_id: str
    task_id: Optional[str] = None
    node_id: Optional[str] = None
    category: str
    action: str
    outcome: str
    details: str
    created_at: str = ""
