"""ACPs partner with asynchronous Start/Get and a bounded, process-local history."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from acps_sdk.aip.aip_base_model import (
    Product, StructuredDataItem, TaskCommandType, TaskResult, TaskState, TaskStatus, TextDataItem,
)
from acps_sdk.aip.aip_peer_cert import AipPeerCertificateMiddleware
from acps_sdk.aip.aip_rpc_model import JSONRPCError, RpcRequest, RpcResponse
from acps_sdk.aip.aip_rpc_server import CommandHandlers, handle_rpc_request
from fastapi import FastAPI, Request
from filelock import Timeout

from .. import CollectionRequest, InternshipClient, LoginRequired, SearchRequest, VerificationRequired
from .directory import COLLECT, SEARCH, capability, directory_call
from .identity import LEADER, PARTNER


def now():
    return datetime.now(timezone.utc).isoformat()


def status(state, reason=None):
    return TaskStatus(state=state, stateChangedAt=now(),
                      dataItems=[TextDataItem(text=reason)] if reason else [])


def application(folder: Path, directory_port: int, port: int, client: InternshipClient):
    tasks: dict[str, TaskResult] = {}
    workers = set()

    @asynccontextmanager
    async def lifespan(app):
        await directory_call(folder, directory_port, PARTNER, "/local/register", capability(port))
        yield
        if workers:
            await asyncio.gather(*workers)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(AipPeerCertificateMiddleware)

    async def run(task, skill, criteria):
        try:
            operation = client.collect if skill == COLLECT else client.search
            result = await asyncio.to_thread(operation, criteria)
            task.products = [Product(
                id=task.taskId, name=skill,
                dataItems=[StructuredDataItem(data=result.model_dump(mode="json"))],
            )]
            task.status = status(TaskState.Completed)
        except (LoginRequired, VerificationRequired, Timeout) as exc:
            task.status = status(TaskState.Failed, type(exc).__name__)
        except Exception:
            task.status = status(TaskState.Failed, "SearchFailed")
        task.statusHistory.append(task.status)

    async def dispatch(rpc: RpcRequest) -> RpcResponse:
        command = rpc.params.command

        def error(code, message):
            return RpcResponse(id=rpc.id, error=JSONRPCError(code=code, message=message))

        if command.senderId != LEADER or command.senderRole != "leader":
            return error(-32009, "Unauthorized leader")
        if not command.taskId or not command.sessionId:
            return error(-32602, "Missing task or session")
        if command.command not in (TaskCommandType.Start, TaskCommandType.Get):
            return error(-32601, "Only Start and Get are supported")
        task = tasks.get(command.taskId)
        if task and task.sessionId != command.sessionId:
            return error(-32009, "Session mismatch")
        if task:
            return RpcResponse(id=rpc.id, result=task)
        if command.command == TaskCommandType.Get:
            return error(-32001, "Task not found")

        try:
            item, = command.dataItems or []
            if not isinstance(item, TextDataItem):
                raise ValueError
            body = json.loads(item.text)
            skill = body["skill"]
            schema = {COLLECT: CollectionRequest, SEARCH: SearchRequest}[skill]
            criteria = schema.model_validate(body["request"])
        except (TypeError, KeyError, ValueError):
            return error(-32602, "Invalid internship request")
        if workers:
            return error(-32000, "Collector busy")
        if len(tasks) >= 128:
            del tasks[next(iter(tasks))]
        accepted, working = status(TaskState.Accepted), status(TaskState.Working)
        task = TaskResult(
            id=uuid4().hex, sentAt=now(), senderRole="partner", senderId=PARTNER,
            sessionId=command.sessionId, taskId=command.taskId, status=working,
            statusHistory=[accepted, working],
        )
        tasks[command.taskId] = task
        worker = asyncio.create_task(run(task, skill, criteria))
        workers.add(worker)
        worker.add_done_callback(workers.discard)
        return RpcResponse(id=rpc.id, result=task)

    @app.post("/aip", response_model=RpcResponse)
    async def rpc(request: Request):
        return await handle_rpc_request(
            request, CommandHandlers(), local_aic=PARTNER, dispatch_request=dispatch,
        )

    return app
