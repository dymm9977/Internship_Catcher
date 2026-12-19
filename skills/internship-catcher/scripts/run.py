"""Launch the skill's CLI from a private environment or the active interpreter."""

import os
import subprocess
import sys
import venv
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get("INTERNSHIP_CATCHER_HOME", Path.home() / ".internship-catcher"))
ENV = HOME.resolve() / "venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
COMMANDS = {"collect", "search", "link", "login", "doctor"}


def setup() -> int:
    if sys.version_info < (3, 12):
        print("安装需要 Python 3.12 或更新版本。", file=sys.stderr)
        return 2
    wheel = SKILL / "lib" / "internship_catcher-0.4.1-py3-none-any.whl"
    repo = SKILL.parents[1]
    if wheel.is_file():
        source = wheel
    elif (repo / "src/internship_catcher/client.py").is_file() and (repo / "pyproject.toml").is_file():
        source = repo
    else:
        print("缺少安装包，请使用完整 Skill 压缩包或在源码仓库中安装。", file=sys.stderr)
        return 2
    if not PYTHON.is_file():
        venv.create(ENV, with_pip=True)
    return subprocess.call([
        str(PYTHON), "-m", "pip", "install", "--disable-pip-version-check", str(source),
    ])


def main(args: list[str]) -> int:
    if args == ["setup"]:
        return setup()
    if not args or args[0] not in COMMANDS:
        print("用法：run.py setup | doctor | login | collect 关键词 ... | search 请求文件 | link 笔记ID 关键词", file=sys.stderr)
        return 2
    python = str(PYTHON) if PYTHON.is_file() else sys.executable
    env = dict(os.environ, PYTHONUTF8="1", INTERNSHIP_CATCHER_HOME=str(HOME.resolve()))
    if not PYTHON.is_file():
        from importlib.util import find_spec
        if find_spec("internship_catcher") is None:
            print("请先运行 python scripts/run.py setup 安装实习抓手。", file=sys.stderr)
            return 2
    flags = ["-I", "-X", "utf8"] if PYTHON.is_file() else []
    options = ["--local-links"] if args[0] in {"collect", "search"} else []
    return subprocess.call([python, *flags, "-m", "internship_catcher", *args, *options], env=env)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
