"""Local certificate-authorized enrollment and single-hop ADP discovery."""

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from acps_sdk.acs.models import AgentCapabilitySpec
from acps_sdk.adp.constants import DISCOVER_API_PATH
from acps_sdk.adp.models import DiscoveryRequest, DiscoveryResponse, DiscoveryResult
from acps_sdk.aip.aip_identity import extract_peer_aic_from_httpx_response
from acps_sdk.aip.aip_peer_cert import AipPeerCertificateMiddleware, get_request_peer_aic
from fastapi import FastAPI, HTTPException, Request

from .. import __version__
from .identity import DIRECTORY, HOST, LEADER, PARTNER, tls

SEARCH = "internship.search"
COLLECT = "internship.collect"


def capability(port: int) -> AgentCapabilitySpec:
    return AgentCapabilitySpec(
        aic=PARTNER, active=True, lastModifiedTime=datetime.now(timezone.utc).isoformat(),
        protocolVersion="02.02", name="Internship Catcher", version=__version__,
        description="实习信息检索与证据审核", provider={"name": "Internship Catcher"},
        securitySchemes={"mtls": {"type": "mutualTLS"}},
        endPoints=[{"url": f"https://{HOST}:{port}/aip", "transport": "JSONRPC",
                    "security": [{"mtls": []}]}],
        capabilities={"streaming": False, "notification": False},
        defaultInputModes=["application/json"], defaultOutputModes=["application/json"],
        skills=[
            {"id": SEARCH, "name": "实习岗位检索", "description": "按条件筛选并附原帖证据",
             "version": "1.0", "tags": ["实习", "岗位"]},
            {"id": COLLECT, "name": "实习笔记采集", "description": "按关键词采集文本，供调用方审核",
             "version": "1.0", "tags": ["实习", "小红书"]},
        ],
    )


def endpoint(spec: AgentCapabilitySpec) -> str:
    if spec.aic != PARTNER or not spec.active or len(spec.end_points) != 1:
        raise ValueError("未授权或无效的本地能力描述")
    entry = spec.end_points[0]
    url = urlsplit(entry.url)
    if (entry.transport != "JSONRPC" or not url.port
            or entry.url != f"https://{HOST}:{url.port}/aip"):
        raise ValueError("仅允许本地 HTTPS JSON-RPC 端点")
    return entry.url


def application():
    app = FastAPI(docs_url=None, redoc_url=None)
    app.add_middleware(AipPeerCertificateMiddleware)
    registered = None

    @app.post("/local/register")
    async def register(request: Request, spec: AgentCapabilitySpec):
        nonlocal registered
        if get_request_peer_aic(request) != PARTNER or spec.aic != PARTNER:
            raise HTTPException(403, "注册身份不匹配")
        try:
            endpoint(spec)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        registered = spec
        return {"aic": spec.aic}

    @app.post(DISCOVER_API_PATH)
    async def discover(request: Request, query: DiscoveryRequest):
        if get_request_peer_aic(request) != LEADER:
            raise HTTPException(403, "未授权的调用方")
        if query.type != "explicit" or query.filter or query.context:
            raise HTTPException(400, "本地发现仅支持显式技能查询")
        spec = registered
        matches = [
            {"aic": spec.aic, "skillId": skill.id, "ranking": index}
            for index, skill in enumerate(spec.skills, 1)
            if query.query in (skill.id, skill.name, *skill.tags)
        ] if spec else []
        result = DiscoveryResult()
        if matches:
            result = DiscoveryResult(
                acsMap={spec.aic: spec.model_dump(mode="json", by_alias=True, exclude_none=True)},
                agents=[{"group": "internships", "agentSkills": matches[:query.limit]}],
            )
        return DiscoveryResponse.success(result).model_dump(by_alias=True, exclude_none=True)

    return app


async def directory_call(folder: Path, port: int, role: str, path: str, body):
    async with httpx.AsyncClient(verify=tls(folder, role), trust_env=False) as client:
        response = await client.post(
            f"https://{HOST}:{port}{path}", json=body.model_dump(mode="json", by_alias=True, exclude_none=True),
        )
        if extract_peer_aic_from_httpx_response(response) != DIRECTORY:
            raise ValueError("发现服务身份不匹配")
        return response.raise_for_status().json()


async def lookup(folder: Path, port: int, skill: str) -> str:
    payload = await directory_call(
        folder, port, LEADER, DISCOVER_API_PATH, DiscoveryRequest(query=skill),
    )
    response = DiscoveryResponse.model_validate(payload)
    if response.result:
        for aic, data, match, _ in response.result.iter_agent_skills():
            if aic == PARTNER and match.skill_id == skill:
                return endpoint(AgentCapabilitySpec.model_validate(data))
    raise LookupError(f"未发现已注册的能力 {skill}")
