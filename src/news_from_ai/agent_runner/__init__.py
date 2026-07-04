"""Agent runner package — Claude Code CLI integration for PPT generation.

v0.9: Provides PptAgentRunner (launches Claude CLI) and PptCommandExecutor
(runs whitelisted ppt-master post-processing commands).
"""

from news_from_ai.agent_runner.claude_runner import (
    PptAgentRunner,
    check_artifact_status,
    determine_agent_state,
    resolve_claude_command,
)
from news_from_ai.agent_runner.command_executor import (
    PptCommandExecutor,
    is_allowed_command,
)
from news_from_ai.agent_runner.models import (
    AgentRunResult,
    AgentState,
    ArtifactStatus,
    CommandRunResult,
    CommandState,
)

__all__ = [
    "AgentRunResult",
    "AgentState",
    "ArtifactStatus",
    "CommandRunResult",
    "CommandState",
    "PptAgentRunner",
    "PptCommandExecutor",
    "check_artifact_status",
    "determine_agent_state",
    "is_allowed_command",
    "resolve_claude_command",
]
