"""
LLM 客户端：兼容 OpenAI 接口，支持 DeepSeek 等国内模型。
"""
import time
import logging
from typing import Optional
from openai import OpenAI

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout: int = 60,
        max_retries: int = 3
    ):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        self.default_temperature = 0.8
        self.default_max_tokens = 1024

    def call(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """
        调用 LLM，返回原始文本。
        内置重试机制：超时、服务端错误自动重试。
        """
        temp = temperature if temperature is not None else self.default_temperature
        tokens = max_tokens if max_tokens is not None else self.default_max_tokens

        last_error = None
        for attempt in range(self.max_retries):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=temp,
                    max_tokens=tokens,
                    timeout=self.timeout,
                )
                return response.choices[0].message.content or ""

            except Exception as e:
                last_error = e
                logger.warning(
                    f"LLM call attempt {attempt + 1}/{self.max_retries} failed: {e}"
                )
                if attempt < self.max_retries - 1:
                    wait = 2 ** attempt
                    time.sleep(wait)

        raise RuntimeError(
            f"LLM call failed after {self.max_retries} attempts. "
            f"Last error: {last_error}"
        )

    def call_narrator(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """上帝叙事调用，使用较高的 temperature 以获得更多样的表达。"""
        return self.call(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.9,
            max_tokens=512,
        )
