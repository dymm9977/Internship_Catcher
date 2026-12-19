"""Run directory, partner and leader as separate local processes with a temporary CA."""

import argparse
import asyncio
from contextlib import contextmanager
from multiprocessing import get_context
from pathlib import Path
import socket
import ssl
import sys
from tempfile import TemporaryDirectory
import time

from internship_catcher import CollectionRequest, InternshipClient, SearchRequest, Settings
from internship_catcher.acps import directory, partner
from internship_catcher.acps.identity import DIRECTORY, HOST, LEADER, PARTNER, issue_credentials, serve, tls
from internship_catcher.acps.leader import delegate
from offline_search import DemoModel, DemoSource


def start_directory(folder, port):
    serve(directory.application(), folder, DIRECTORY, port)


def start_partner(folder, port, directory_port, live):
    client = InternshipClient() if live else InternshipClient(
        Settings(), source=DemoSource(), llm=DemoModel(),
    )
    app = partner.application(folder, directory_port, port, client)
    serve(app, folder, PARTNER, port)


@contextmanager
def running(target, folder, *args):
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    process = get_context("spawn").Process(target=target, args=(folder, port, *args))
    process.start()
    try:
        context = tls(folder, LEADER)
        deadline = time.monotonic() + 40
        while True:
            if not process.is_alive() or time.monotonic() >= deadline:
                raise RuntimeError(f"{target.__name__} 未就绪")
            try:
                with socket.create_connection((HOST, port), timeout=0.5) as connection:
                    with context.wrap_socket(connection, server_hostname=HOST):
                        break
            except (ConnectionRefusedError, TimeoutError, ssl.SSLError):
                time.sleep(0.1)
        yield port
    finally:
        if process.is_alive():
            process.terminate()
        process.join(5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="真实采集少量文本，需小红书登录")
    args = parser.parse_args()
    schema, filename = (CollectionRequest, "collect.json") if args.live else (SearchRequest, "request.json")
    request = schema.model_validate_json(Path(__file__).with_name(filename).read_bytes())
    print("真实文本采集" if args.live else "离线演示，岗位和模型回复均为虚构", file=sys.stderr)
    with TemporaryDirectory() as temp:
        folder = Path(temp) / "certs"
        issue_credentials(folder)
        with running(start_directory, folder) as port, running(start_partner, folder, port, args.live):
            result = asyncio.run(delegate(
                request, folder=folder, directory_port=port, progress=lambda s: print(s, file=sys.stderr),
            ))
            print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
