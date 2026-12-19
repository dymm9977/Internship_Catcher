# 通过 ACPs 委托实习检索

本地实验使用[北邮 ACPs 官方 SDK 2.2.0](https://github.com/AIP-PUB/ACPs-community/tree/a0bb0b510823a90f0fec3758b84b3347eae7ab0e/acps-sdk)。日常使用 CLI 或 Skill 无需安装这些依赖。

## 运行演示

在项目根目录、已按 README 安装实习抓手的 Python 3.12 虚拟环境中执行。依赖文件锁定官方 Git 提交，需要 Git 和网络安装。

```powershell
python -m pip install -r requirements-acps.txt
python examples/acps_demo.py
python -m pytest -q
```

演示在三个进程中运行调用方、发现服务和实习抓手。它创建临时实验 CA 与证书，在回环地址开启两个随机端口，完成注册、发现、任务委托和结果读取。示例笔记与模型回复均为虚构，通信和证书校验实际运行。退出时释放两个服务，清除临时凭据。

如果已经登录小红书，可以用以下命令验证真实的文字采集。使用与登录时相同的 `INTERNSHIP_CATCHER_HOME`。默认最多读两篇笔记，内容只输出到当前终端。不要公开真实采集结果。

```powershell
python examples/acps_demo.py --live
```

## 能力与数据流

| 能力 ID | 输入 | 输出 | 模型 |
| --- | --- | --- | --- |
| `internship.collect` | [CollectionRequest](../examples/collect.json) | CollectionResult，未经筛选的文字与来源 | 不调用 |
| `internship.search` | [SearchRequest](../examples/request.json) | SearchResult，筛选后的岗位与证据 | 内置模型，默认只看文字 |

1. 抓手用自己的客户端证书将 ACS 能力描述提交到本地目录。目录核实证书身份与 AIC，校验端点为回环 HTTPS 地址。
2. 调用方用 ADP 发送显式技能查询，按返回的 ACS 确定 JSON-RPC 端点。服务支持精确技能 ID、名称和标签。
3. AIP 客户端验证对端证书与预期 AIC，服务端校验发送者和客户端证书身份。Start 提交包含 `skill`、`request` 的 JSON 文本，Get 轮询状态，完成后用结构化 Product 返回结果。进度输出到标准错误，JSON 输出到标准输出。
4. 抓手复用独立 SDK 的采集、去重、筛选和补查逻辑。调用方负责归档。图文审核只能由服务运行方配置，远端输入不能打开配图。

## 分别启动

初始化证书一次，默认存入工作目录的 `.data/acps/`，有效期 30 天。目录存在时不覆盖，需重新初始化时，可在所有命令中用 `--certs` 指定新的凭据目录。保持各终端使用相同环境与目录。

```powershell
python -m internship_catcher.acps init
# 终端 1
python -m internship_catcher.acps directory
# 终端 2
python -m internship_catcher.acps serve
# 终端 3，任选其一
python -m internship_catcher.acps request --collect examples/collect.json
python -m internship_catcher.acps request examples/request.json
```

默认发现端口 18443，抓手端口 18444。用 `python -m internship_catcher.acps --directory-port 19443 serve --port 19444` 可调整端口。调用方只需知道发现端口和本地证书位置。

其他 Python 系统可以直接接入异步客户端。

```python
from pathlib import Path
from internship_catcher import CollectionRequest
from internship_catcher.acps.leader import delegate

async def collect_for_notebook(cert_dir: Path):
    request = CollectionRequest(queries=["北京 大模型实习"], days=14, limit=5)
    return await delegate(request, folder=cert_dir, progress=print)
```

## 实验边界

- 使用本地 AIC、实验 CA 和证书授权登记接口 `/local/register`，没有接入公共注册中心或完整 ATR 审批流程。目录只保存一个服务的注册信息，重启目录后要重启抓手重新登记。证书仅在实验环境有效，不安装系统根证书。
- 仅限单机受信环境。服务一次处理一个任务，内存保留最近 128 个任务。相同会话和任务 ID 的 Start 在保留期内复用结果，跨会话读取会被拒绝。客户端默认等待 900 秒，超时不等于取消服务端任务。
- 若返回 LoginRequired，在抓手所在机器登录。若返回 VerificationRequired，停止访问并按平台提示处理。不要把登录状态、证书私钥、个人配置或实习原帖打进发布包。
- 该示例客户端可独立运行。另一个本地集成示例由 FlowCalendar 发起检索，在聊天中展示结果，用户确认后保存文档或添加待办。日历端代码与界面由宿主项目提供，本仓库只提供抓手与协议示例。
