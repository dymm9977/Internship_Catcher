"""Opt-in loopback integration checks using the upstream ACPs client and server."""

import asyncio
import json
from pathlib import Path
import ssl

import httpx
import pytest

pytest.importorskip("acps_sdk")
pytest.importorskip("cryptography")

from acps_sdk.aic import AICValidator
from acps_sdk.aip.aip_rpc_client import AipRpcClient

from internship_catcher import CollectionRequest, SearchRequest
from internship_catcher.acps.directory import SEARCH, lookup
from internship_catcher.acps.identity import DIRECTORY, HOST, LEADER, PARTNER, issue_credentials, tls
from internship_catcher.acps.leader import delegate


def test_certificates_and_local_identities(tmp_path):
    folder = tmp_path / "lab"
    issue_credentials(folder)
    with pytest.raises(FileExistsError):
        issue_credentials(folder)
    for role in [DIRECTORY, LEADER, PARTNER]:
        assert AICValidator(salt=b"IC").validate(role)
    assert not (folder / "ca.key").exists()


def test_cross_process_discovery_and_tasks(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples"))
    from acps_demo import running, start_directory, start_partner
    folder = tmp_path / "lab"
    issue_credentials(folder)
    with running(start_directory, folder) as port:
        with pytest.raises(LookupError):
            asyncio.run(lookup(folder, port, SEARCH))
        with running(start_partner, folder, port, False) as partner_port:
            asyncio.run(check_network(folder, port, partner_port))


async def check_network(folder, port, partner_port):
    with pytest.raises(LookupError):
        await lookup(folder, port, "unknown.skill")
    url = await lookup(folder, port, SEARCH)
    assert url == f"https://{HOST}:{partner_port}/aip"
    no_identity = ssl.create_default_context(cafile=str(folder / "ca.pem"))
    async with httpx.AsyncClient(verify=no_identity, trust_env=False) as client:
        with pytest.raises(httpx.TransportError):
            await client.post(url, json={})
    wrong = AipRpcClient(
        url, LEADER, expected_partner_aic=PARTNER,
        transport=httpx.AsyncHTTPTransport(verify=tls(folder, PARTNER), trust_env=False),
    )
    try:
        with pytest.raises(Exception, match="RPC Error: -3200[89]"):
            await wrong.start_task("session", "{}")
    finally:
        await wrong.close()
    events = []
    result = await delegate(SearchRequest(directions=["大模型"]), folder=folder,
                            directory_port=port, progress=events.append, timeout=15)
    assert result.records[0].position == "大模型预训练实习生"
    assert events[0].startswith("ADP ") and events[-1].endswith("completed")
    evidence = await delegate(CollectionRequest(queries=["北京实习"]), folder=folder,
                              directory_port=port, timeout=15)
    assert evidence.mode == "text_only" and evidence.notes[0].note_id == "demo"
    client = AipRpcClient(
        url, LEADER, expected_partner_aic=PARTNER,
        transport=httpx.AsyncHTTPTransport(verify=tls(folder, LEADER), trust_env=False),
    )
    try:
        with pytest.raises(Exception, match="-32602"):
            await client.start_task("session", "{}")
        body = json.dumps({"skill": SEARCH, "request": {"directions": ["设计"]}})
        first = await client.start_task("session", body)
        again = await client.start_task("session", body, task_id=first.taskId)
        assert first.id == again.id
        with pytest.raises(Exception, match="-32009"):
            await client.get_task(first.taskId, "different")
    finally:
        await client.close()
