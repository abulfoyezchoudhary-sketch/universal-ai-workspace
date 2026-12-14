from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

from ..schemas import ApprovalRequest, AuditEvent, Task, TaskNode
from ..security.policy_engine import PolicyViolationError, SecurityPolicyEngine
from ..storage import WorkspaceStorage
from .tool_registry import ToolRegistry


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DurableTaskEngine:
    """
    Durable, interruptible DAG Task Execution Engine (Part 8 & Part 9).
    - Persists every node transition and checkpoint to SQLite
    - Enforces tool permissions and user approvals in backend code
    - Supports Pause, Resume, Interrupt-and-Replan, Cancel, and Safe Crash Recovery
    - Never blindly replays non-idempotent operations after a crash
    """

    def __init__(
        self,
        storage: WorkspaceStorage,
        policy: SecurityPolicyEngine,
        registry: ToolRegistry,
        on_update: Optional[Callable[[Task], Awaitable[None]]] = None,
    ) -> None:
        self.storage = storage
        self.policy = policy
        self.registry = registry
        self.on_update = on_update

        self._pause_events: Dict[str, asyncio.Event] = {}
        self._cancel_flags: Dict[str, bool] = {}
        self._interrupt_notes: Dict[str, str] = {}
        self._running_tasks: Dict[str, asyncio.Task] = {}

    async def _save_and_notify(self, task: Task, action: str, outcome: str, details: str, node_id: Optional[str] = None) -> None:
        self.storage.save_task(task)
        self.storage.record_audit(
            AuditEvent(
                correlation_id=task.correlation_id,
                task_id=task.task_id,
                node_id=node_id,
                category="task_engine",
                action=action,
                outcome=outcome,
                details=details,
            )
        )
        if self.on_update:
            await self.on_update(task)

    def create_task_plan(
        self,
        project_id: str,
        objective: str,
        nodes: List[TaskNode],
        success_criteria: List[str],
    ) -> Task:
        task = Task(
            task_id=f"task_{uuid.uuid4().hex[:10]}",
            project_id=project_id,
            correlation_id=f"corr_{uuid.uuid4().hex[:10]}",
            objective=objective,
            success_criteria=success_criteria,
            state="Awaiting plan approval",
            current_phase="Planning",
            current_action="Plan ready for user review & approval",
            nodes=nodes,
        )
        self.storage.save_task(task)
        self.storage.record_audit(
            AuditEvent(
                correlation_id=task.correlation_id,
                task_id=task.task_id,
                category="planning",
                action="plan_created",
                outcome="awaiting_approval",
                details=f"Created structured plan with {len(nodes)} nodes for objective: {objective}",
            )
        )
        return task

    def recover_after_restart(self) -> List[Dict[str, str]]:
        """
        Inspect persisted tasks on startup.
        - Completed checkpoints are preserved.
        - Running idempotent nodes reset cleanly to pending for safe resumption.
        - Running non-idempotent nodes are NEVER blindly replayed; marked 'Waiting for user'.
        """
        actions: List[Dict[str, str]] = []
        for task in self.storage.list_tasks(limit=100):
            if task.state in ("Running", "Pausing", "Retrying"):
                needs_user = False
                for node in task.nodes:
                    if node.state == "running":
                        if node.idempotent:
                            node.state = "pending"
                            node.error_message = "Recovered after restart; safe to resume."
                        else:
                            node.state = "awaiting_approval"
                            node.error_category = "NON_IDEMPOTENT_CRASH_RECOVERY"
                            node.error_message = (
                                "Process restarted during a non-idempotent operation. "
                                "Verify external state before approving retry."
                            )
                            needs_user = True
                task.state = "Waiting for user" if needs_user else "Paused"
                task.current_action = (
                    "Manual verification required for interrupted non-idempotent step"
                    if needs_user
                    else "Recovered at last checkpoint; ready to resume"
                )
                self.storage.save_task(task)
                actions.append({"task_id": task.task_id, "recovered_state": task.state})
        return actions

    async def approve_and_run(self, task_id: str) -> Task:
        task = self.storage.get_task(task_id)
        if not task:
            raise KeyError(f"Task not found: {task_id}")
        self.policy.assert_not_emergency_stopped()
        task.state = "Queued"
        task.current_action = "Approved by user — queued for execution"
        await self._save_and_notify(task, "plan_approved", "queued", "User approved execution plan.")

        ev = asyncio.Event()
        ev.set()
        self._pause_events[task_id] = ev
        self._cancel_flags[task_id] = False
        self._running_tasks[task_id] = asyncio.create_task(self._execute_dag(task_id))
        return task

    async def execute_synchronously(self, task_id: str) -> Task:
        """Helper for deterministic tests and CLI execution."""
        ev = asyncio.Event()
        ev.set()
        self._pause_events[task_id] = ev
        self._cancel_flags[task_id] = False
        await self._execute_dag(task_id)
        updated = self.storage.get_task(task_id)
        assert updated is not None
        return updated

    async def pause_task(self, task_id: str, reason: str = "Paused by user") -> Optional[Task]:
        if task_id in self._pause_events:
            self._pause_events[task_id].clear()
        task = self.storage.get_task(task_id)
        if task and task.state in ("Running", "Queued"):
            task.state = "Paused"
            task.current_action = reason
            await self._save_and_notify(task, "task_paused", "paused", reason)
        return task

    async def resume_task(self, task_id: str) -> Optional[Task]:
        self.policy.assert_not_emergency_stopped()
        task = self.storage.get_task(task_id)
        if not task:
            return None
        if task.state in ("Paused", "Waiting for user"):
            task.state = "Running"
            task.current_action = "Resuming from last checkpoint"
            await self._save_and_notify(task, "task_resumed", "running", "User resumed task.")
            if task_id in self._pause_events:
                self._pause_events[task_id].set()
            else:
                ev = asyncio.Event()
                ev.set()
                self._pause_events[task_id] = ev
                self._cancel_flags[task_id] = False
                self._running_tasks[task_id] = asyncio.create_task(self._execute_dag(task_id))
        return task

    async def interrupt_and_replan(self, task_id: str, revised_instruction: str, updated_inputs: Optional[Dict[str, Dict[str, Any]]] = None) -> Task:
        """
        Pause safely, preserve all completed checkpoint outputs, revise affected pending nodes,
        and prepare for safe resumption (Part 8.2 & Appendix A step 12-13).
        """
        await self.pause_task(task_id, reason=f"Interrupted for replanning: {revised_instruction}")
        task = self.storage.get_task(task_id)
        if not task:
            raise KeyError(f"Task not found: {task_id}")
        task.revision_notes.append(revised_instruction)
        if updated_inputs:
            for node in task.nodes:
                if node.node_id in updated_inputs and node.state in ("pending", "failed"):
                    node.inputs.update(updated_inputs[node.node_id])
                    node.state = "pending"
        task.current_action = f"Replanned remaining nodes ({revised_instruction[:60]})"
        await self._save_and_notify(task, "task_replanned", "paused", revised_instruction)
        return task

    async def cancel_task(self, task_id: str) -> Optional[Task]:
        self._cancel_flags[task_id] = True
        if task_id in self._pause_events:
            self._pause_events[task_id].set()
        rt = self._running_tasks.get(task_id)
        if rt and not rt.done():
            rt.cancel()
            try:
                await rt
            except BaseException:
                pass
        task = self.storage.get_task(task_id)
        if task:
            task.state = "Cancelled"
            task.current_action = "Cancelled by user"
            for n in task.nodes:
                if n.state in ("pending", "running"):
                    n.state = "cancelled"
            await self._save_and_notify(task, "task_cancelled", "cancelled", "User cancelled task.")
        return task

    async def _execute_dag(self, task_id: str) -> None:
        task = self.storage.get_task(task_id)
        if not task:
            return
        task.state = "Running"
        await self._save_and_notify(task, "execution_started", "running", "DAG execution started.")

        try:
            while True:
                if self._cancel_flags.get(task_id) or self.policy.emergency_stop_active:
                    task.state = "Cancelled"
                    task.current_action = "Stopped (Emergency Stop or Cancel)"
                    await self._save_and_notify(task, "execution_stopped", "cancelled", task.current_action)
                    return

                ev = self._pause_events.get(task_id)
                if ev:
                    await ev.wait()

                # Re-load task in case interrupt_and_replan modified pending node inputs
                task = self.storage.get_task(task_id)
                assert task is not None

                completed_ids = {n.node_id for n in task.nodes if n.state == "completed"}
                ready_nodes = [
                    n for n in task.nodes
                    if n.state == "pending" and all(dep in completed_ids for dep in n.dependencies)
                ]

                if not ready_nodes:
                    break

                node = ready_nodes[0]
                tool_def = self.registry.get_tool(node.tool_name)
                agent_def = self.registry.get_agent(node.agent_id)

                # Deterministic backend permission & approval enforcement
                try:
                    self.policy.check_tool_permission(tool_def, agent_def.allowed_tools)
                except PolicyViolationError as pve:
                    node.state = "failed"
                    node.error_category = pve.category
                    node.error_message = str(pve)
                    task.state = "Failed"
                    task.current_action = f"Policy blocked {node.tool_name}"
                    await self._save_and_notify(task, "policy_denied", "failed", str(pve), node_id=node.node_id)
                    return

                if self.policy.requires_user_approval(tool_def.risk_level, tool_def.tool_name):
                    existing = [
                        a for a in self.storage.list_approvals(task.task_id)
                        if a.node_id == node.node_id and a.decision == "approved"
                    ]
                    if not existing:
                        req = ApprovalRequest(
                            approval_id=f"appr_{uuid.uuid4().hex[:8]}",
                            task_id=task.task_id,
                            node_id=node.node_id,
                            action_summary=node.purpose,
                            target=str(node.inputs.get("target") or node.tool_name),
                            risk_level=tool_def.risk_level,
                            consequence="Executes a high-risk operation.",
                            reversibility="May not be reversible.",
                        )
                        self.storage.save_approval(req)
                        node.state = "awaiting_approval"
                        task.state = "Waiting for user"
                        task.current_action = f"Approval required for {node.tool_name}"
                        await self._save_and_notify(task, "approval_required", "waiting_user", req.action_summary, node_id=node.node_id)
                        return

                # Execute node with bounded retry
                node.state = "running"
                node.started_at = _now()
                node.attempts += 1
                task.current_phase = node.purpose
                task.current_action = f"Executing {node.tool_name}"
                await self._save_and_notify(task, "node_started", "running", f"Attempt {node.attempts}", node_id=node.node_id)

                handler = self.registry.get_handler(node.tool_name)
                try:
                    result = await asyncio.wait_for(handler(node.inputs), timeout=node.timeout_sec)
                    node.outputs = result
                    node.state = "completed"
                    node.verification_status = "passed"
                    node.completed_at = _now()
                    node.error_category = None
                    node.error_message = None
                    task.checkpoint_node_id = node.node_id
                    await self._save_and_notify(task, "node_completed", "passed", f"Checkpoint saved at {node.node_id}", node_id=node.node_id)
                except Exception as exc:
                    cat = getattr(exc, "category", type(exc).__name__)
                    node.error_category = str(cat)
                    node.error_message = str(exc)
                    if node.attempts <= node.max_retries and getattr(exc, "retryable", False):
                        node.state = "pending"
                        task.state = "Retrying"
                        await self._save_and_notify(task, "node_retry", "retrying", str(exc), node_id=node.node_id)
                        await asyncio.sleep(0.2 * node.attempts)
                    else:
                        node.state = "failed"
                        node.verification_status = "failed"
                        task.state = "Failed"
                        task.current_action = f"Node {node.node_id} failed: {cat}"
                        await self._save_and_notify(task, "node_failed", "failed", str(exc), node_id=node.node_id)
                        return

            # Finalize status honestly
            if all(n.state == "completed" for n in task.nodes):
                checks = self.storage.list_quality_checks(task.task_id)
                failed_mandatory = [c for c in checks if c.mandatory and c.result == "failed"]
                if failed_mandatory:
                    task.state = "Failed"
                    task.current_action = "Mandatory quality checks failed"
                elif checks:
                    task.state = "Completed and verified"
                    task.current_action = f"Verified ({len(checks)} quality checks passed)"
                else:
                    task.state = "Completed with warnings"
                    task.current_action = "Completed (no mandatory quality checks attached)"
                task.completion_report = {
                    "passed_checks": sum(1 for c in checks if c.result == "passed"),
                    "failed_checks": sum(1 for c in checks if c.result == "failed"),
                    "checkpoint_node_id": task.checkpoint_node_id,
                    "revisions_applied": task.revision_notes,
                }
                await self._save_and_notify(task, "task_finished", task.state, task.current_action)

        except asyncio.CancelledError:
            task.state = "Cancelled"
            task.current_action = "Cancelled during execution"
            await self._save_and_notify(task, "task_cancelled", "cancelled", "CancelledError caught cleanly.")
