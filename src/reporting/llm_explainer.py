"""LLM-based explanation generator for alert attribution.

This module generates natural language explanations for alerts using LLM API.
If no API key is available, it returns placeholder explanations.
"""

import os
import time
from typing import List, Optional, Dict, Any
from dataclasses import dataclass

from ..models import AlertRecord, AlarmLevel


@dataclass
class ExplanationResult:
    """Result of LLM explanation generation."""

    alert_id: str
    explanation: str
    model: str
    success: bool
    error: Optional[str] = None
    tokens_used: Optional[int] = None


class LLMExplanationGenerator:
    """Generates natural language explanations for alert records using LLM.

    Attributes:
        api_key: OpenAI API key (from env or parameter)
        model: LLM model name (default: gpt-4)
        max_tokens: Maximum tokens in response
        temperature: Sampling temperature
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-4",
        max_tokens: int = 500,
        temperature: float = 0.3,
    ):
        """Initialize LLM explanation generator.

        Args:
            api_key: OpenAI API key. If None, reads from OPENAI_API_KEY env var.
            model: Model name to use for generation.
            max_tokens: Maximum tokens in response.
            temperature: Sampling temperature (0-1).
        """
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._available = bool(self.api_key)

    @property
    def is_available(self) -> bool:
        """Check if LLM API is configured and available."""
        return self._available

    def _build_prompt(self, alert: AlertRecord) -> str:
        """Build LLM prompt for a single alert.

        Args:
            alert: AlertRecord to explain

        Returns:
            Formatted prompt string
        """
        severity_label = alert.alert_level.value if hasattr(alert.alert_level, 'value') else str(alert.alert_level)
        severity_color = {
            "CRITICAL": "红色",
            "WARNING": "黄色",
            "INFO": "绿色",
            "NORMAL": "白色",
        }.get(severity_label, "未知")

        spc_status = "检测到" if alert.spc_anomaly else "未检测到"
        leading_info = f"{alert.leading_hours}小时" if alert.leading_hours else "未知"

        prompt = f"""你是一名医疗器械不良事件分析专家。请根据以下告警信息，生成一段简明扼要的归因说明和建议措施。

## 告警信息
- 设备编号: {alert.device_id}
- 设备名称: {alert.device_name}
- 告警级别: {severity_label}（{severity_color}预警）
- 关联事件类型: {alert.event_type}
- 相关性得分: {alert.correlation_score:.2f}
- SPC异常: {spc_status}
- 先行时间窗口: {leading_info}
- 告警描述: {alert.description}

## 输出要求
1. 分析该设备报警与不良事件之间可能的关联原因
2. 提出针对性的建议措施（设备检修、更换、人员培训等）
3. 语言简洁专业，适合医院信息科工作人员阅读
4. 控制在200字以内

请用中文输出归因说明。"""
        return prompt

    def _call_llm_api(self, prompt: str) -> Dict[str, Any]:
        """Call LLM API with a prompt.

        Args:
            prompt: Input prompt

        Returns:
            API response dict with 'content', 'success', 'error', 'tokens'
        """
        if not self._available:
            return {
                "content": "",
                "success": False,
                "error": "API key not available",
                "tokens": 0,
            }

        try:
            import openai
        except ImportError:
            return {
                "content": "",
                "success": False,
                "error": "openai package not installed",
                "tokens": 0,
            }

        client = openai.OpenAI(api_key=self.api_key)

        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "你是一名专业的医疗器械不良事件分析专家，擅长分析设备报警与患者安全事件之间的关联。",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature,
            )

            content = response.choices[0].message.content.strip()
            tokens = response.usage.total_tokens if response.usage else 0

            return {
                "content": content,
                "success": True,
                "error": None,
                "tokens": tokens,
            }
        except Exception as e:
            return {
                "content": "",
                "success": False,
                "error": str(e),
                "tokens": 0,
            }

    def generate_explanation(self, alert: AlertRecord) -> ExplanationResult:
        """Generate explanation for a single alert.

        Args:
            alert: AlertRecord to explain

        Returns:
            ExplanationResult with generated explanation or placeholder
        """
        if not self._available:
            return ExplanationResult(
                alert_id=alert.alert_id,
                explanation=self._generate_placeholder(alert),
                model="none",
                success=False,
                error="API key not configured",
            )

        prompt = self._build_prompt(alert)
        result = self._call_llm_api(prompt)

        if result["success"]:
            return ExplanationResult(
                alert_id=alert.alert_id,
                explanation=result["content"],
                model=self.model,
                success=True,
                tokens_used=result["tokens"],
            )
        else:
            return ExplanationResult(
                alert_id=alert.alert_id,
                explanation=self._generate_placeholder(alert),
                model=self.model,
                success=False,
                error=result["error"],
            )

    def _generate_placeholder(self, alert: AlertRecord) -> str:
        """Generate placeholder explanation when LLM is unavailable.

        Args:
            alert: AlertRecord to create placeholder for

        Returns:
            Placeholder explanation string
        """
        severity_label = alert.alert_level.value if hasattr(alert.alert_level, 'value') else str(alert.alert_level)

        return (
            f"【{alert.device_name}】设备告警（{severity_label}级）"
            f"与{alert.event_type}存在相关性（得分：{alert.correlation_score:.2f}），"
            f"建议检查设备状态并查看历史维修记录。如有需要，可配置 OPENAI_API_KEY 获取详细归因分析。"
        )

    def batch_generate_explain(
        self, alerts: List[AlertRecord], rate_limit_seconds: float = 1.0
    ) -> List[ExplanationResult]:
        """Generate explanations for multiple alerts with rate limiting.

        Args:
            alerts: List of AlertRecord to explain
            rate_limit_seconds: Delay between API calls to respect rate limits

        Returns:
            List of ExplanationResult
        """
        results: List[ExplanationResult] = []

        for alert in alerts:
            result = self.generate_explanation(alert)
            results.append(result)

            # Rate limiting delay (except for last item)
            if result.success and rate_limit_seconds > 0 and alert != alerts[-1]:
                time.sleep(rate_limit_seconds)

        return results


def load_llm_explainer_from_config(config: Dict[str, Any]) -> LLMExplanationGenerator:
    """Load LLMExplanationGenerator from config dict.

    Args:
        config: Configuration dict with 'llm' section

    Returns:
        LLMExplanationGenerator instance (may not be available if no API key)
    """
    llm_config = config.get("llm", {})
    enabled = llm_config.get("enabled", False)
    api_key = llm_config.get("api_key", "") or os.environ.get("OPENAI_API_KEY", "")
    model = llm_config.get("model", "gpt-4")
    max_tokens = llm_config.get("max_tokens", 500)
    temperature = llm_config.get("temperature", 0.3)

    if not enabled:
        # Return a generator that's marked as unavailable
        generator = LLMExplanationGenerator(api_key="", model=model)
        generator._available = False
        return generator

    return LLMExplanationGenerator(
        api_key=api_key,
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
    )
