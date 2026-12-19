"""Client for FlowCalendar and other local leaders."""

import asyncio
import json
from pathlib import Path
from uuid import uuid4

from acps_sdk.aip.aip_base_model import TaskState
from acps_sdk.aip.aip_rpc_client import AipRpcClient
import httpx

from .. import CollectionRequest, CollectionResult, SearchRequest, SearchResult
from .directory import COLLECT, SEARCH, lookup
from .identity import LEADER, PARTNER, tls


async def delegate(
    request: SearchRequest | CollectionRequest, *, folder: Path,
    directory_port: int = 18443, timeout: float = 900, progress=None,
) -> SearchResult | CollectionResult:
    skill, schema = (COLLECT, CollectionResult) if isinstance(request, CollectionRequest) else (
        SEARCH, SearchResult
    )
    url = await lookup(folder, directory_port, skill)
    if progress:
        progress(f"ADP {skill} → {url}")
    rpc = AipRpcClient(
        url, LEADER, expected_partner_aic=PARTNER,
        transport=httpx.AsyncHTTPTransport(verify=tls(folder, LEADER), trust_env=False),
    )
    session, task_id = uuid4().hex, uuid4().hex
    body = json.dumps({"skill": skill, "request": request.model_dump(mode="json")}, ensure_ascii=False)
    try:
        async with asyncio.timeout(timeout):
            task = await rpc.start_task(session, body, task_id=task_id)
            last = None
            while True:
                if task.taskId != task_id or task.sessionId != session:
                    raise ValueError("返回任务与请求不匹配")
                state = task.status.state
                if progress and state != last:
                    progress(f"AIP {task_id} {state.value}")
                if state == TaskState.Completed:
                    product, = task.products or []
                    item, = product.dataItems
                    if product.name != skill or item.type != "data":
                        raise ValueError("意外的任务产物")
                    return schema.model_validate(item.data)
                if state not in (TaskState.Accepted, TaskState.Working):
                    reason = task.status.dataItems or []
                    raise RuntimeError(reason[0].text if reason else state.value)
                last = state
                await asyncio.sleep(0.5)
                task = await rpc.get_task(task_id, session)
    finally:
        await rpc.close()
