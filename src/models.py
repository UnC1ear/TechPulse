# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


Platform = Literal["github", "youtube", "bilibili"]


@dataclass
class RawItem:
    """Normalized raw item fetched from GitHub, YouTube, or Bilibili."""

    id: str                          # Unique stable ID for cross-week deduplication
    platform: Platform
    title: str
    url: str
    author: str
    published_at: Optional[datetime] = None
    summary: str = ""                # Description / release notes / snippet
    extra_context: str = ""          # README excerpt, video transcript, or AI conclusion
    metrics: dict[str, int | str] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    score_hint: float = 0.0          # Heuristic priority for pre-ranking before LLM

    def to_llm_dict(self) -> dict:
        return {
            "id": self.id,
            "platform": self.platform,
            "title": self.title,
            "url": self.url,
            "author": self.author,
            "published_at": self.published_at.strftime("%Y-%m-%d") if self.published_at else "",
            "metrics": self.metrics,
            "tags": self.tags,
            "summary": self.summary[:1000],
            "extra_context": self.extra_context[:2500],
        }


@dataclass
class SourceStatus:
    """Health report for each data source, rendered in the email footer."""

    platform: Platform
    status: Literal["ok", "degraded", "failed", "disabled"]
    fetched_count: int = 0
    kept_count: int = 0
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ---------- Pydantic schemas for Gemini Structured Output ----------

class DigestSourceRef(BaseModel):
    platform: Platform = Field(description="来源平台：github / youtube / bilibili")
    label: str = Field(description="简短来源标签，如仓库名、频道名或 UP 主名")
    url: str = Field(description="原始可点击链接，必须严格来自输入数据中的 url")


class DigestItemSchema(BaseModel):
    title: str = Field(description="精炼、有信息量的中文标题（保留关键英文技术专有名词）")
    one_liner: str = Field(description="一句话核心亮点（25-50 字）")
    analysis: str = Field(description="核心技术解读（2-4 句，讲清楚解决了什么问题、关键技术原理或突破点）")
    why_it_matters: str = Field(description="为什么值得工程师关注/实践价值（1-2 句）")
    tags: list[str] = Field(default_factory=list, description="2-4 个简短技术标签")
    source_ids: list[str] = Field(default_factory=list, description="该条目对应的原始输入 id 列表（用于去重追踪）")
    sources: list[DigestSourceRef] = Field(description="1 个或多个来源链接（跨平台热点合并时列出全部相关来源）")


class DigestSectionSchema(BaseModel):
    topic: str = Field(description="技术领域名称，必须匹配目标领域之一")
    items: list[DigestItemSchema] = Field(default_factory=list, description="该领域精选条目")


class WeeklyDigestSchema(BaseModel):
    week_summary: str = Field(description="本周全球技术趋势总览（2-3 句话，提炼宏观主线）")
    top_picks: list[DigestItemSchema] = Field(
        default_factory=list,
        description="本周 Top 3 必看重磅进展（最多 3 条，不要在下方各领域板块中重复出现）",
    )
    sections: list[DigestSectionSchema] = Field(
        default_factory=list,
        description="按技术领域聚合的精选条目（总计与 top_picks 合计约 15-20 条）",
    )


# ---------- Models for Real-time AI Lab News Monitor ----------

MonitorChannel = Literal["official_web", "x", "github", "huggingface"]
LabRegion = Literal["global", "cn"]

CHANNEL_LABELS: dict[str, str] = {
    "official_web": "官网",
    "x": "X",
    "github": "GitHub",
    "huggingface": "HuggingFace",
}


@dataclass
class AINewsItem:
    """Normalized news item from an AI lab's official website, X, GitHub, or HuggingFace."""

    id: str                          # Stable unique ID for deduplication
    lab_id: str                      # claude / gemini / openai / grok / deepseek / qwen / ...
    lab_name: str                    # Display name, e.g. "DeepSeek"
    lab_color: str                   # Hex brand color for email badge
    channel: MonitorChannel          # "official_web" | "x" | "github" | "huggingface"
    source_name: str                 # e.g. "OpenAI News", "@deepseek_ai", "QwenLM"
    title: str
    url: str
    published_at: Optional[datetime] = None
    content: str = ""                # Raw summary / tweet text / release notes / model card info
    author: str = ""
    region: LabRegion = "global"     # "global" or "cn"

    def to_llm_dict(self) -> dict:
        return {
            "id": self.id,
            "lab": self.lab_name,
            "region": "中国" if self.region == "cn" else "海外",
            "channel": CHANNEL_LABELS.get(self.channel, self.channel),
            "source_name": self.source_name,
            "title": self.title,
            "url": self.url,
            "published_at": self.published_at.strftime("%Y-%m-%d %H:%M UTC") if self.published_at else "",
            "content": self.content[:2500],
        }


@dataclass
class MonitorSourceStatus:
    """Health report for each monitored official site or X handle."""

    lab_name: str
    channel: MonitorChannel
    source_name: str
    status: Literal["ok", "degraded", "failed", "disabled"]
    fetched_count: int = 0
    via: str = ""
    error: str = ""


class AINewsBriefSchema(BaseModel):
    id: str = Field(description="必须严格对应输入素材中的 id")
    headline_zh: str = Field(description="精炼的中文快讯标题（保留模型名、版本号等关键英文专有名词）")
    summary_zh: str = Field(description="中文核心内容摘要（2-4 句，准确传达发布了什么、关键能力/数据或时间节点）")
    key_points: list[str] = Field(default_factory=list, description="2-4 条核心要点（每条简明扼要）")
    importance: Literal["high", "medium", "normal"] = Field(
        default="medium",
        description="重要程度：high=重大模型/产品/API发布，medium=功能更新/研究论文/工程博客，normal=常规动态",
    )


class AINewsAlertBatchSchema(BaseModel):
    overview: str = Field(description="一句话总览本次捕捉到的最新 AI 动态")
    items: list[AINewsBriefSchema] = Field(
        default_factory=list,
        description="逐条对应的中文快讯解读（每条输入素材都必须输出对应条目）",
    )
