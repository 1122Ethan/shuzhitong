"""大模型调用封装：OpenAI 兼容接口（DeepSeek / 通义 / GPT 都可）。"""
import httpx

from app.core.config import settings


class LLMError(RuntimeError):
    pass


def chat(messages: list[dict], temperature: float = 0.1, timeout: float = 30.0) -> tuple[str, int, int]:
    """返回 (内容, 输入token, 输出token)。"""
    if not settings.llm_ready:
        raise LLMError("LLM 未配置：请在 .env 填写 LLM_BASE_URL 和 LLM_API_KEY")

    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": temperature,
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise LLMError(f"调用模型失败：{exc}") from exc

    content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    usage = data.get("usage") or {}
    return content.strip(), int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
