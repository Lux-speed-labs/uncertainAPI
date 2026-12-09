"""Framework-independent IntegrationPlan executor."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from uncertainAPI.core.interfaces import (
    CheckpointStore,
    ContractValidator,
    MappingEngine,
    RecordStore,
    RuntimeObserver,
    SourceAdapter,
    SourceAdapterResolver,
)
from uncertainAPI.core.plan import IntegrationPlan
from uncertainAPI.core.specs import SourceSpec
from uncertainAPI.core.types import CHECKPOINT_METADATA_KEY, ExecutionContext, ExecutionResult
from uncertainAPI.runtime.resolver import FirstMatchAdapterResolver


class NullRuntimeObserver:
    """No-op observer used when observability is not configured."""

    async def started(self, context: ExecutionContext) -> None:
        pass

    async def succeeded(
        self, context: ExecutionContext, result: ExecutionResult
    ) -> None:
        pass

    async def retrying(self, context: ExecutionContext, error: Exception) -> None:
        pass

    async def failed(self, context: ExecutionContext, error: Exception) -> None:
        pass


class IntegrationRuntime:
    """Execute plans using injected extension interfaces.

    No Django, DRF, browser vendor, scheduler, telemetry provider, or AI
    framework is required by this class.
    """

    def __init__(
        self,
        *,
        adapters: Sequence[SourceAdapter],
        mapper: MappingEngine,
        validator: ContractValidator,
        observer: RuntimeObserver | None = None,
        adapter_resolver: SourceAdapterResolver | None = None,
        checkpoint_store: CheckpointStore | None = None,
        record_store: RecordStore | None = None,
    ) -> None:
        self._adapters = tuple(adapters)
        self._mapper = mapper
        self._validator = validator
        self._observer = observer or NullRuntimeObserver()
        self._adapter_resolver = adapter_resolver or FirstMatchAdapterResolver()
        self._checkpoint_store = checkpoint_store
        self._record_store = record_store

    async def execute(
        self,
        plan: IntegrationPlan,
        *,
        execution_id: str | None = None,
        metadata: dict | None = None,
    ) -> ExecutionResult:
        context = ExecutionContext(
            execution_id=execution_id or str(uuid.uuid4()),
            integration_id=plan.integration_id,
            metadata=dict(metadata or {}),
        )
        await self._observer.started(context)

        try:
            checkpoint_key = _checkpoint_key(plan.integration.source)
            if self._checkpoint_store is not None:
                stored = await self._checkpoint_store.get(
                    plan.integration_id,
                    checkpoint_key,
                )
                if stored is not None:
                    context.metadata[CHECKPOINT_METADATA_KEY] = stored
            adapter = await self._adapter_resolver.resolve(
                plan.integration.source,
                self._adapters,
                context,
            )
            payload = await adapter.fetch(plan.integration.source, context)
            records = await self._mapper.map(
                payload,
                plan.integration.mapping,
                context,
            )
            validated = await self._validator.validate(
                records,
                plan.integration.contract,
                context,
            )
            checkpoint_update = payload.metadata.pop(CHECKPOINT_METADATA_KEY, None)
            if self._checkpoint_store is not None and checkpoint_update is not None:
                await self._checkpoint_store.set(
                    plan.integration_id,
                    checkpoint_key,
                    checkpoint_update,
                )
            if self._record_store is not None:
                await self._record_store.put(
                    plan.integration_id,
                    context.execution_id,
                    validated,
                )
            result = ExecutionResult(
                records=validated,
                metadata={
                    **payload.metadata,
                    "plan_version": plan.plan_version,
                    "ir_version": plan.ir_version,
                },
            )
            await self._observer.succeeded(context, result)
            return result
        except Exception as exc:
            await self._observer.failed(context, exc)
            raise


def _checkpoint_key(source: SourceSpec) -> str:
    return f"{source.type}:{source.method.upper()}:{source.endpoint}"
