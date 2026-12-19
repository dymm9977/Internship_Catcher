"""Run the local ACPs directory, partner or independent client."""

import argparse
import asyncio
from pathlib import Path
import sys

from .. import CollectionRequest, InternshipClient, SearchRequest
from ..config import load_settings
from . import directory, partner
from .identity import DIRECTORY, PARTNER, issue_credentials, serve
from .leader import delegate


def main():
    parser = argparse.ArgumentParser(description="实习抓手 ACPs 本地互联")
    parser.add_argument("--certs", type=Path)
    parser.add_argument("--directory-port", type=int, default=18443)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    commands.add_parser("directory")
    server = commands.add_parser("serve")
    server.add_argument("--port", type=int, default=18444)
    request = commands.add_parser("request")
    request.add_argument("file", type=Path)
    request.add_argument("--collect", action="store_true", help="只采集文本，不请求模型")
    args = parser.parse_args()
    settings = load_settings()
    folder = args.certs or settings.state_dir / "acps"
    if args.command == "init":
        issue_credentials(folder)
        print(folder)
    elif args.command == "directory":
        serve(directory.application(), folder, DIRECTORY, args.directory_port)
    elif args.command == "serve":
        app = partner.application(folder, args.directory_port, args.port, InternshipClient(settings))
        serve(app, folder, PARTNER, args.port)
    else:
        schema = CollectionRequest if args.collect else SearchRequest
        result = asyncio.run(delegate(
            schema.model_validate_json(args.file.read_text(encoding="utf-8-sig")),
            folder=folder, directory_port=args.directory_port,
            progress=lambda message: print(message, file=sys.stderr),
        ))
        print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
