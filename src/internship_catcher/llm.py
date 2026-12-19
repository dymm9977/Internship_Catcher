"""DeepSeek structured API calls, bounded transport and JSON repair retries."""
import json
import os
import time
from typing import TypeVar
import httpx
from pydantic import BaseModel, ValidationError
from .config import Settings

T = TypeVar("T", bound=BaseModel)

class DeepSeekClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    def generate(self, system: str, payload: dict, response_model: type[T],
                 image_urls: list[str] | None = None) -> T:
        key = os.getenv("DEEPSEEK_API_KEY")
        if not key:
            raise RuntimeError("缺少 DEEPSEEK_API_KEY，请配置项目 .env。")
        instruction = system + "\n只返回符合以下 JSON Schema 的 JSON 对象：\n" + json.dumps(response_model.model_json_schema(), ensure_ascii=False)
        content = [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, default=str)}]
        content += [{"type": "image_url", "image_url": {"url": url}} for url in (image_urls or [])]
        messages = [{"role": "system", "content": instruction}, {"role": "user", "content": content}]
        with httpx.Client(timeout=120) as client:
            for repair in range(2):
                for attempt in range(3):
                    try:
                        response = client.post(self.settings.deepseek_base_url.rstrip('/') + '/chat/completions',
                            headers={"Authorization": "Bearer " + key}, json={
                            "model": self.settings.deepseek_model, "messages": messages,
                            "response_format": {"type": "json_object"}, "max_tokens": 6500,
                            "thinking": {"type": "disabled"}})
                        if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                            time.sleep(2 ** attempt)
                            continue
                        response.raise_for_status()
                        break
                    except (httpx.TimeoutException, httpx.TransportError):
                        if attempt == 2:
                            raise
                        time.sleep(2 ** attempt)
                text = response.json()['choices'][0]['message']['content']
                try:
                    return response_model.model_validate_json(text)
                except ValidationError as error:
                    if repair:
                        raise RuntimeError("模型结构化输出修复后仍无效") from error
                    messages += [{"role": "assistant", "content": text},
                                 {"role": "user", "content": "请修复 JSON 与字段类型：" + str(error)[:3500]}]
        raise RuntimeError("模型未返回结果")
