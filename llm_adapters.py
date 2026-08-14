# llm_adapters.py
# -*- coding: utf-8 -*-
import functools
import logging
import re
import time
from typing import Optional

from novel_generator.common import estimate_llm_cost


class LLMError(RuntimeError):
    """所有 LLM 适配器抛出的类型化异常的基类。"""


class LLMNetworkError(LLMError):
    """网络/超时/5xx/限流错误 —— 值得重试。"""


class LLMAuthError(LLMError):
    """鉴权/授权失败 (401/403/无效 key) —— 不应重试，立即向调用方传播。"""


class LLMParseError(LLMError):
    """响应无法解析 / schema 无效 —— 通常不应重试（除非偶发模型输出问题）。"""


class LLMInvocationError(LLMError):
    """LLM 调用在重试耗尽后仍返回空响应或失败。调用方应显式捕获此异常。"""


# 内容过滤器错误的关键词（GLM/智谱/百度等国产API的Error 1301）
# 这类错误是确定性的：同样的内容重试一定再次触发，重试无意义。
CONTENT_FILTER_MARKERS = (
    "contentfilter",
    "1301",
    "敏感内容",
    "不安全",
    "sensitive content",
    "content_policy",
)


class LLMContentFilterError(LLMError):
    """内容过滤器拦截 (Error 1301 等) —— 不应重试，立即向调用方传播。"""


# 鉴权失败的关键词（出现在异常 message 或 HTTP body 中即判定）
_AUTH_MARKERS = (
    "unauthorized", "invalid api key", "invalid_api_key", "forbidden",
    "authentication", "permission denied", "401", "403",
    # FIX-129: openai SDK raises "The api_key client option must be set ..."
    # at client construction when api_key is empty. That message matched none
    # of the original markers, so it fell through to LLMParseError (retryable).
    "api_key client option",
    "no api_key",
    "no api key",
)

# 网络/限流/服务端错误的关键词
_NETWORK_MARKERS = (
    "timeout", "timed out", "connection reset", "connection aborted",
    "read timeout", "connect timeout", "rate limit", "rate_limit",
    "too many requests", "429", "500", "502", "503", "504",
    "service unavailable", "internal server error", "bad gateway",
    "server overloaded",
)

# 解析/-schema 错误的异常类型
_PARSE_EXC_TYPES = (ValueError, KeyError, TypeError)


def _classify_exception(adapter_name: str, exc: Exception) -> LLMError:
    """把任意异常归类为类型化 LLM 异常。

    已是 LLMError 的直接透传；其他异常按类型和消息关键词判定。

    Args:
        adapter_name: 抛出异常的适配器名（用于日志）。
        exc: 原始异常。

    Returns:
        LLMAuthError / LLMNetworkError / LLMParseError 之一。
    """
    if isinstance(exc, LLMError):
        return exc
    msg = str(exc).lower()
    if any(marker in msg for marker in CONTENT_FILTER_MARKERS):
        return LLMContentFilterError(f"[{adapter_name}] 内容过滤拦截: {exc}")
    if isinstance(exc, PermissionError) or any(s in msg for s in _AUTH_MARKERS):
        return LLMAuthError(f"[{adapter_name}] 鉴权失败: {exc}")
    if isinstance(
        exc,
        (
            TimeoutError,
            ConnectionError,
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            requests.exceptions.ChunkedEncodingError,
        ),
    ) or any(s in msg for s in _NETWORK_MARKERS):
        return LLMNetworkError(f"[{adapter_name}] 网络/超时: {exc}")
    return LLMParseError(f"[{adapter_name}] 调用失败: {exc}")


def _classify_http_status(adapter_name: str, status_code: int, body: str) -> LLMError:
    """根据 HTTP 状态码返回类型化异常。"""
    snippet = (body or "")[:200]
    msg = f"[{adapter_name}] HTTP {status_code}: {snippet}"
    body_lower = (body or "").lower()
    if any(marker in body_lower for marker in CONTENT_FILTER_MARKERS):
        return LLMContentFilterError(msg)
    if status_code in (401, 403):
        return LLMAuthError(msg)
    if status_code == 429 or status_code >= 500:
        return LLMNetworkError(msg)
    return LLMParseError(msg)


from langchain_openai import ChatOpenAI, AzureChatOpenAI

# from google import genai
from google import genai

# from google.genai import types
from google.genai import types
from azure.ai.inference import ChatCompletionsClient
from azure.core.credentials import AzureKeyCredential
from azure.ai.inference.models import SystemMessage, UserMessage
from openai import OpenAI
import requests


def check_base_url(url: str) -> str:
    """
    处理base_url的规则：
    1. 如果url以#结尾，则移除#并直接使用用户提供的url
    2. 否则检查是否需要添加/v1后缀
    """
    import re

    url = url.strip()
    if not url:
        return url

    if url.endswith("#"):
        return url.rstrip("#")

    if not re.search(r"/v\d+$", url):
        if "/v1" not in url:
            url = url.rstrip("/") + "/v1"
    return url


def _warn_coding_endpoint(base_url: str) -> None:
    """Warn when base_url points at a provider's coding-mode endpoint.

    ZhipuAI exposes a coding-mode endpoint (.../coding/paas/v4) whose safety
    filter is far stricter than the standard chat endpoint (.../paas/v4).
    Novel content (combat, cultivation, supernatural themes) trips it even
    when the standard endpoint accepts the same prompt. Surface this loudly
    so the user switches endpoints instead of chasing prompt edits.
    """
    url = str(base_url or "")
    if "/coding/" not in url:
        return
    suggested = url.replace("/coding/paas/", "/paas/")
    if suggested == url:
        suggested = url.replace("/coding/", "/")
    logging.warning(
        "[LLM] Base URL 含有 '/coding/' 路径（%s）。"
        "这是代码生成专用端点，"
        "内容安全过滤器比标准对话"
        "端点严格得多，会拦截小说"
        "类内容（战斗、修炼、超自"
        "然题材等），导致章节生成"
        "失败。请将 Base URL 改为标准对话"
        "端点：%s",
        url, suggested,
    )


class BaseLLMAdapter:
    """
    统一的 LLM 接口基类，为不同后端（OpenAI、Ollama、ML Studio、Gemini等）提供一致的方法签名。
    """

    INVOKE_MAX_RETRIES = 3
    INVOKE_RETRY_BASE_DELAY = 2

    def invoke(self, prompt: str) -> str:
        raise NotImplementedError("Subclasses must implement .invoke(prompt) method.")


class DeepSeekAdapter(BaseLLMAdapter):
    """
    适配官方/OpenAI兼容接口（使用 langchain.ChatOpenAI）
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        self.base_url = check_base_url(base_url)
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        self._client = ChatOpenAI(
            model=self.model_name,
            api_key=self.api_key,
            base_url=self.base_url,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            timeout=self.timeout,
        )

    def invoke(self, prompt: str) -> str:
        try:
            response = self._client.invoke(prompt)
            if not response:
                logging.warning("No response from DeepSeekAdapter.")
                return ""
            self.last_estimated_cost = estimate_llm_cost(len(prompt)//2, len(response.content or "")//2, self.model_name)
            return response.content
        except Exception as e:
            logging.error(f"DeepSeek API 调用超时或失败: {e}")
            raise _classify_exception("DeepSeekAdapter", e) from e


class OpenAIAdapter(BaseLLMAdapter):
    """
    适配官方/OpenAI兼容接口（使用 langchain.ChatOpenAI）
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
        disable_thinking: bool = False,
    ):
        self.base_url = check_base_url(base_url)
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout
        self._raw_client = None

        need_disable_thinking = disable_thinking or (
            "deepseek" in model_name.lower() and temperature > 1.0
        )
        if need_disable_thinking:
            try:
                from openai import OpenAI as _RawOpenAI

                self._raw_client = _RawOpenAI(
                    api_key=self.api_key,
                    base_url=self.base_url,
                    timeout=self.timeout,
                )
                logging.info(
                    "DeepSeek 创意模式：thinking 已关闭，temperature=%.1f 生效", temperature
                )
            except ImportError:
                pass

        self._client = ChatOpenAI(
            model=self.model_name,
            api_key=self.api_key,
            base_url=self.base_url,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            timeout=self.timeout,
        )

    def invoke(self, prompt: str) -> str:
        try:
            if self._raw_client:
                response = self._raw_client.chat.completions.create(
                    model=self.model_name,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                    extra_body={"thinking": {"type": "disabled"}},
                )
                content = response.choices[0].message.content or ""
                self.last_estimated_cost = estimate_llm_cost(len(prompt)//2, len(content)//2, self.model_name)
                return content
            response = self._client.invoke(prompt)
            if not response:
                logging.warning("No response from OpenAIAdapter.")
                return ""
            self.last_estimated_cost = estimate_llm_cost(len(prompt)//2, len(response.content or "")//2, self.model_name)
            return response.content
        except Exception as e:
            logging.error(f"OpenAI API 调用超时或失败: {e}")
            classified = _classify_exception("OpenAIAdapter", e)
            if isinstance(classified, LLMContentFilterError) and "/coding/" in (self.base_url or ""):
                suggested = self.base_url.replace("/coding/paas/", "/paas/").replace("/coding/", "/")
                classified = LLMContentFilterError(
                    f"{classified} | 可能原因：Base URL 使用了代码生成专用端点"
                    f"（含 '/coding/'），其内容过滤器远比标准对话端点严格。"
                    f"建议将 Base URL 改为：{suggested}"
                )
            raise classified from e


class GeminiAdapter(BaseLLMAdapter):
    """
    适配 Google Gemini (Google Generative AI) 接口
    """

    # ???? google-genai SDK ? Client ???
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        # ?? google-genai ???
        self._client = genai.Client(api_key=self.api_key)

    def invoke(self, prompt: str) -> str:
        try:
            # ?? google-genai SDK ??????
            config = types.GenerateContentConfig(
                max_output_tokens=self.max_tokens,
                temperature=self.temperature,
            )

            # ????
            response = self._client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config,
            )

            try:
                text = response.text
            except (ValueError, AttributeError) as ve:
                raise _classify_exception(
                    "GeminiAdapter",
                    LLMContentFilterError(
                        "Gemini response blocked or empty (safety filter)."
                    ),
                ) from ve

            if text:
                self.last_estimated_cost = estimate_llm_cost(len(prompt)//2, len(text)//2, self.model_name)
                return text
            raise _classify_exception(
                "GeminiAdapter",
                LLMInvocationError("No text response from Gemini API."),
            )
        except Exception as e:
            logging.error(f"Gemini API ????: {e}")
            raise _classify_exception("GeminiAdapter", e) from e


class AzureOpenAIAdapter(BaseLLMAdapter):
    """
    适配 Azure OpenAI 接口（使用 langchain.ChatOpenAI）
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        import re

        match = re.match(
            r"https://(.+?)/openai/deployments/(.+?)/chat/completions\?api-version=(.+)", base_url
        )
        if match:
            self.azure_endpoint = f"https://{match.group(1)}"
            self.azure_deployment = match.group(2)
            self.api_version = match.group(3)
        else:
            raise ValueError("Invalid Azure OpenAI base_url format")

        self.api_key = api_key
        self.model_name = self.azure_deployment
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        self._client = AzureChatOpenAI(
            azure_endpoint=self.azure_endpoint,
            azure_deployment=self.azure_deployment,
            api_version=self.api_version,
            api_key=self.api_key,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            timeout=self.timeout,
        )

    def invoke(self, prompt: str) -> str:
        try:
            response = self._client.invoke(prompt)
            if not response:
                logging.warning("No response from AzureOpenAIAdapter.")
                return ""
            return response.content
        except Exception as e:
            logging.error(f"AzureOpenAI API 调用超时或失败: {e}")
            raise _classify_exception("AzureOpenAIAdapter", e) from e


class OllamaAdapter(BaseLLMAdapter):
    """
    Ollama 同样有一个 OpenAI-like /v1/chat 接口，可直接使用 ChatOpenAI。
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        self.base_url = check_base_url(base_url)
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        if self.api_key == "":
            self.api_key = "ollama"

        self._client = ChatOpenAI(
            model=self.model_name,
            api_key=self.api_key,
            base_url=self.base_url,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            timeout=self.timeout,
        )

    def invoke(self, prompt: str) -> str:
        try:
            response = self._client.invoke(prompt)
            if not response:
                logging.warning("No response from OllamaAdapter.")
                return ""
            return response.content
        except Exception as e:
            logging.error(f"Ollama API 调用超时或失败: {e}")
            raise _classify_exception("OllamaAdapter", e) from e


class MLStudioAdapter(BaseLLMAdapter):
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        self.base_url = check_base_url(base_url)
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        self._client = ChatOpenAI(
            model=self.model_name,
            api_key=self.api_key,
            base_url=self.base_url,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            timeout=self.timeout,
        )

    def invoke(self, prompt: str) -> str:
        try:
            response = self._client.invoke(prompt)
            if not response:
                logging.warning("No response from MLStudioAdapter.")
                return ""
            return response.content
        except Exception as e:
            logging.error(f"ML Studio API 调用超时或失败: {e}")
            raise _classify_exception("MLStudioAdapter", e) from e


class AzureAIAdapter(BaseLLMAdapter):
    """
    适配 Azure AI Inference 接口，用于访问Azure AI服务部署的模型
    使用 azure-ai-inference 库进行API调用
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        import re

        # 匹配形如 https://xxx.services.ai.azure.com/models/chat/completions?api-version=xxx 的URL
        match = re.match(
            r"https://(.+?)\.services\.ai\.azure\.com(?:/models)?(?:/chat/completions)?(?:\?api-version=(.+))?",
            base_url,
        )
        if match:
            # endpoint需要是形如 https://xxx.services.ai.azure.com/models 的格式
            self.endpoint = f"https://{match.group(1)}.services.ai.azure.com/models"
            # 如果URL中包含api-version参数，使用它；否则使用默认值
            self.api_version = match.group(2) if match.group(2) else "2024-05-01-preview"
        else:
            raise ValueError(
                "Invalid Azure AI base_url format. Expected format: https://<endpoint>.services.ai.azure.com/models/chat/completions?api-version=xxx"
            )

        self.base_url = self.endpoint  # 存储处理后的endpoint URL
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        self._client = ChatCompletionsClient(
            endpoint=self.endpoint,
            credential=AzureKeyCredential(self.api_key),
            model=self.model_name,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=self.timeout,
        )

    def invoke(self, prompt: str) -> str:
        try:
            response = self._client.complete(
                messages=[SystemMessage("You are a helpful assistant."), UserMessage(prompt)]
            )
            if response and response.choices:
                return response.choices[0].message.content
            else:
                logging.warning("No response from AzureAIAdapter.")
                return ""
        except Exception as e:
            logging.error(f"Azure AI Inference API 调用失败: {e}")
            raise _classify_exception("AzureAIAdapter", e) from e


# 火山引擎实现
class VolcanoEngineAIAdapter(BaseLLMAdapter):
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        self.base_url = check_base_url(base_url)
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout,  # 添加超时配置
        )

    def invoke(self, prompt: str) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "你是DeepSeek，是一个 AI 人工智能助手"},
                    {"role": "user", "content": prompt},
                ],
                timeout=self.timeout,  # 添加超时参数
            )
            if not response:
                logging.warning("No response from DeepSeekAdapter.")
                return ""
            return response.choices[0].message.content
        except Exception as e:
            logging.error(f"火山引擎API调用超时或失败: {e}")
            raise _classify_exception("VolcanoEngineAIAdapter", e) from e


class SiliconFlowAdapter(BaseLLMAdapter):
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        self.base_url = check_base_url(base_url)
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout,  # 添加超时配置
        )

    def invoke(self, prompt: str) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "你是DeepSeek，是一个 AI 人工智能助手"},
                    {"role": "user", "content": prompt},
                ],
                timeout=self.timeout,  # 添加超时参数
            )
            if not response:
                logging.warning("No response from DeepSeekAdapter.")
                return ""
            return response.choices[0].message.content
        except Exception as e:
            logging.error(f"硅基流动API调用超时或失败: {e}")
            raise _classify_exception("SiliconFlowAdapter", e) from e


# grok實現
class GrokAdapter(BaseLLMAdapter):
    """
    适配 xAI Grok API
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        self.base_url = check_base_url(base_url)
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        self._client = OpenAI(base_url=self.base_url, api_key=self.api_key, timeout=self.timeout)

    def invoke(self, prompt: str) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "You are Grok, created by xAI."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                timeout=self.timeout,
            )
            if response and response.choices:
                return response.choices[0].message.content
            else:
                logging.warning("No response from GrokAdapter.")
                return ""
        except Exception as e:
            logging.error(f"Grok API 调用失败: {e}")
            raise _classify_exception("GrokAdapter", e) from e


class ZhipuAIAdapter(BaseLLMAdapter):
    """
    适配智谱AI API (使用 Anthropic Messages API 格式)
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

    def invoke(self, prompt: str) -> str:
        try:
            headers = {
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            }

            data = {
                "model": self.model_name,
                "max_tokens": self.max_tokens,
                "temperature": self.temperature,
                "messages": [{"role": "user", "content": prompt}],
            }

            response = requests.post(
                f"{self.base_url}/v1/messages", headers=headers, json=data, timeout=self.timeout
            )

            if response.status_code == 200:
                result = response.json()
                if result and "content" in result and len(result["content"]) > 0:
                    return result["content"][0].get("text", "")
                else:
                    logging.warning("No content in ZhipuAI response.")
                    return ""
            else:
                logging.error(
                    f"ZhipuAI API returned status {response.status_code}: {response.text}"
                )
                raise _classify_http_status(
                    "ZhipuAIAdapter", response.status_code, response.text
                )

        except requests.exceptions.ConnectionError as e:
            logging.error(f"ZhipuAI API 连接错误: {e}")
            raise LLMNetworkError(f"[ZhipuAIAdapter] 连接错误: {e}") from e
        except requests.exceptions.JSONDecodeError as e:
            logging.error(f"ZhipuAI API JSON解析失败: {e}")
            raise LLMParseError(f"[ZhipuAIAdapter] JSON解析失败: {e}") from e
        except LLMError:
            raise
        except Exception as e:
            logging.error(f"ZhipuAI API 调用失败: {e}")
            raise _classify_exception("ZhipuAIAdapter", e) from e


class AnthropicAdapter(BaseLLMAdapter):
    """
    适配 Anthropic Claude API（使用 Anthropic Messages API via requests.post)
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model_name: str,
        max_tokens: int,
        temperature: float = 0.7,
        timeout: Optional[int] = 600,
    ):
        self.base_url = check_base_url(base_url)
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout

        url = self.base_url
        if not url.endswith("/messages"):
            url = url.rstrip("/") + "/messages"

        self._messages_url = url

    def invoke(self, prompt: str) -> str:
        try:
            headers = {
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            }
            data = {
                "model": self.model_name,
                "max_tokens": self.max_tokens,
                "temperature": self.temperature,
                "messages": [{"role": "user", "content": prompt}],
            }
            resp = requests.post(
                self._messages_url, headers=headers, json=data, timeout=self.timeout
            )

            if resp.status_code == 429 or resp.status_code >= 400:
                error_text = resp.text[:200] if resp.text else ""
                logging.error(f"Anthropic API HTTP {resp.status_code}: {error_text}")
                raise _classify_http_status(
                    "AnthropicAdapter", resp.status_code, error_text
                )

            data = resp.json()
            if data and "content" in data and len(data["content"]) > 0:
                content_blocks = [
                    block.get("text", "")
                    for block in data["content"]
                    if block.get("type") == "text"
                ]
                if content_blocks:
                    return "\n".join(content_blocks)
                else:
                    logging.warning("Anthropic API 返回了非文本 content block.")
                    return ""
            else:
                logging.error("Anthropic API 返回了空 content.")
                return ""
        except requests.exceptions.ChunkedEncodingError as e:
            logging.error(f"Anthropic API 传输中断: {e}")
            raise LLMNetworkError(f"[AnthropicAdapter] 传输中断: {e}") from e
        except requests.exceptions.ConnectionError as e:
            logging.error(f"Anthropic API 连接错误: {e}")
            raise LLMNetworkError(f"[AnthropicAdapter] 连接错误: {e}") from e
        except requests.exceptions.JSONDecodeError as e:
            logging.error(f"Anthropic API JSON解析失败: {e}")
            raise LLMParseError(f"[AnthropicAdapter] JSON解析失败: {e}") from e
        except requests.exceptions.HTTPError as e:
            logging.error(f"Anthropic API HTTP错误: {e}")
            raise _classify_exception("AnthropicAdapter", e) from e
        except LLMError:
            raise
        except Exception as e:
            logging.error(f"Anthropic API 调用失败: {e}")
            raise _classify_exception("AnthropicAdapter", e) from e


def _is_garbled_response(text: str, min_punctuation_ratio: float = 0.02, min_length: int = 100) -> bool:
    if len(text) < min_length:
        return False
    punctuation_count = len(re.findall(r'[。！？，；：、\u201c\u201d\u2018\u2019（）【】《》—….,!?;:]', text))
    return punctuation_count / len(text) < min_punctuation_ratio


def _wrap_invoke_with_retry(adapter: BaseLLMAdapter) -> BaseLLMAdapter:
    """在 adapter.invoke 上叠加空响应重试逻辑。

    重试耗尽后 raise LLMInvocationError，调用方必须显式捕获。
    """
    original_invoke = adapter.invoke
    adapter_name = adapter.__class__.__name__
    max_retries = BaseLLMAdapter.INVOKE_MAX_RETRIES
    base_delay = BaseLLMAdapter.INVOKE_RETRY_BASE_DELAY

    @functools.wraps(original_invoke)
    def _retrying_invoke(prompt: str) -> str:
        for attempt in range(1, max_retries + 1):
            # 分类异常处理：鉴权立即传播；网络/解析重试；空响应重试
            try:
                result = original_invoke(prompt)
            except LLMAuthError:
                # 鉴权错误重试无意义 —— 立即向调用方传播
                logging.error(
                    "[%s] 鉴权失败，不重试（第%d/%d次）", adapter_name, attempt, max_retries
                )
                raise
            except LLMContentFilterError as e:
                # 内容过滤器是确定性的——同样内容重试一定再次触发。
                # 立即向调用方传播，避免浪费 3 轮重试的时间和 API 额度。
                logging.error(
                    "[%s] 内容过滤器拦截，不重试（第%d/%d次）", adapter_name, attempt, max_retries
                )
                raise
            except LLMNetworkError as e:
                if attempt < max_retries:
                    delay = base_delay * attempt
                    logging.warning(
                        "[%s] LLM 网络错误（第%d/%d次），%d秒后重试: %s",
                        adapter_name, attempt, max_retries, delay, e,
                    )
                    time.sleep(delay)
                    continue
                logging.error(
                    "[%s] %d次调用均网络错误，放弃重试", adapter_name, max_retries
                )
                raise LLMInvocationError(
                    f"[{adapter_name}] {max_retries}次调用均网络错误"
                ) from e
            except LLMParseError as e:
                if attempt < max_retries:
                    delay = base_delay * attempt
                    logging.warning(
                        "[%s] LLM 响应解析失败（第%d/%d次），%d秒后重试: %s",
                        adapter_name, attempt, max_retries, delay, e,
                    )
                    time.sleep(delay)
                    continue
                logging.error(
                    "[%s] %d次调用均解析失败，放弃重试", adapter_name, max_retries
                )
                raise LLMInvocationError(
                    f"[{adapter_name}] {max_retries}次调用均解析失败"
                ) from e

            # 合法返回 —— 处理空响应与乱码
            if result and result.strip():
                if _is_garbled_response(result):
                    logging.warning(
                        "[%s] LLM 返回疑似乱码响应（标点比率过低），"
                        "已传递给下游（chapter.py _detect_text_garbled 负责重试）",
                        adapter_name,
                    )
                return result
            if attempt < max_retries:
                delay = base_delay * attempt
                logging.warning(
                    "[%s] LLM 返回空响应（第%d/%d次），%d秒后重试",
                    adapter_name, attempt, max_retries, delay,
                )
                time.sleep(delay)
            else:
                logging.error(
                    "[%s] %d次调用均返回空响应，放弃重试", adapter_name, max_retries
                )
        raise LLMInvocationError(
            f"[{adapter_name}] {max_retries}次调用均返回空响应"
        )

    adapter.invoke = _retrying_invoke
    return adapter


def create_llm_adapter(
    interface_format: str,
    base_url: str,
    model_name: str,
    api_key: str,
    temperature: float,
    max_tokens: int,
    timeout: int,
    disable_thinking: bool = False,
) -> BaseLLMAdapter:
    """工厂函数：根据 interface_format 返回带重试保护的适配器实例。"""
    _warn_coding_endpoint(base_url)
    fmt = interface_format.strip().lower()
    if fmt == "deepseek":
        adapter = DeepSeekAdapter(api_key, base_url, model_name, max_tokens, temperature, timeout)
    elif fmt == "openai":
        adapter = OpenAIAdapter(
            api_key, base_url, model_name, max_tokens, temperature, timeout,
            disable_thinking=disable_thinking,
        )
    elif fmt == "azure openai":
        adapter = AzureOpenAIAdapter(
            api_key, base_url, model_name, max_tokens, temperature, timeout
        )
    elif fmt == "azure ai":
        adapter = AzureAIAdapter(api_key, base_url, model_name, max_tokens, temperature, timeout)
    elif fmt == "ollama":
        adapter = OllamaAdapter(api_key, base_url, model_name, max_tokens, temperature, timeout)
    elif fmt == "ml studio":
        adapter = MLStudioAdapter(api_key, base_url, model_name, max_tokens, temperature, timeout)
    elif fmt == "gemini":
        adapter = GeminiAdapter(api_key, base_url, model_name, max_tokens, temperature, timeout)
    elif fmt == "阿里云百炼":
        adapter = OpenAIAdapter(
            api_key, base_url, model_name, max_tokens, temperature, timeout,
            disable_thinking=disable_thinking,
        )
    elif fmt == "火山引擎":
        adapter = VolcanoEngineAIAdapter(
            api_key, base_url, model_name, max_tokens, temperature, timeout
        )
    elif fmt == "硅基流动":
        adapter = SiliconFlowAdapter(
            api_key, base_url, model_name, max_tokens, temperature, timeout
        )
    elif fmt == "grok":
        adapter = GrokAdapter(api_key, base_url, model_name, max_tokens, temperature, timeout)
    elif fmt == "智谱ai" or fmt == "zhipuai":
        adapter = OpenAIAdapter(
            api_key, base_url, model_name, max_tokens, temperature, timeout,
            disable_thinking=disable_thinking,
        )
    elif fmt == "anthropic":
        adapter = AnthropicAdapter(api_key, base_url, model_name, max_tokens, temperature, timeout)
    elif fmt == "minimax":
        adapter = OpenAIAdapter(
            api_key, base_url, model_name, max_tokens, temperature, timeout,
            disable_thinking=disable_thinking,
        )
    else:
        raise ValueError(f"Unknown interface_format: {interface_format}")

    return _wrap_invoke_with_retry(adapter)
