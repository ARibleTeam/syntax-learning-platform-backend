from typing import Literal

from pydantic import BaseModel, Field


# ── List tasks ────────────────────────────────────────────

class TaskListItem(BaseModel):
    id: str
    title: str
    status: str
    difficulty: str
    topicId: str
    topicTitle: str


class TaskListResponse(BaseModel):
    tasks: list[TaskListItem]
    total: int


# ── Task detail ───────────────────────────────────────────

class TaskExample(BaseModel):
    input: str
    output: str


class TaskDetail(BaseModel):
    id: str
    title: str
    description: str | None = None
    examples: list[TaskExample] | None = None
    starterCode: str | None = None
    difficulty: str
    topicId: str
    topicTitle: str


class TaskDetailResponse(BaseModel):
    task: TaskDetail


# ── Run code ──────────────────────────────────────────────

class RunCodeRequest(BaseModel):
    code: str


class RunResult(BaseModel):
    type: str
    message: str
    output: str | None = None
    error: str | None = None


class RunCodeResponse(BaseModel):
    result: RunResult


# ── Quick test (visible examples only) ─────────────────────


class QuickTestRequest(BaseModel):
    code: str


class QuickTestResult(BaseModel):
    success: bool
    message: str
    testsPassed: int
    testsTotal: int


class QuickTestResponse(BaseModel):
    result: QuickTestResult


# ── Submit code ───────────────────────────────────────────

class SubmitCodeRequest(BaseModel):
    code: str


class SubmitResult(BaseModel):
    success: bool
    message: str
    xpGained: int | None = None
    testsPassed: int | None = None
    testsTotal: int | None = None


class SubmitCodeResponse(BaseModel):
    result: SubmitResult


# ── Solutions ─────────────────────────────────────────────

class SolutionItem(BaseModel):
    id: str
    code: str
    author: str
    description: str | None = None


class SolutionResponse(BaseModel):
    solution: SolutionItem


# ── AI Analyze ────────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    code: str
    question: str | None = None


class AnalyzeResponse(BaseModel):
    analysis: str
    status: Literal["needs_fix", "improvable", "ideal"]
    explanation: str
    fixedCode: str | None = None
    improvements: list[str] = Field(default_factory=list)
    cooldownRemaining: int


# ── Chat ──────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    code: str


class ChatResponse(BaseModel):
    response: str
    messageId: str


class ChatHistoryMessage(BaseModel):
    id: str
    role: str
    text: str
    timestamp: str


class ChatHistoryResponse(BaseModel):
    messages: list[ChatHistoryMessage]


# ── Save code ─────────────────────────────────────────────

class SaveCodeRequest(BaseModel):
    code: str


class SaveCodeResponse(BaseModel):
    saved: bool
    timestamp: str


class SavedCodeGetResponse(BaseModel):
    code: str
    timestamp: str


# ── Timer ─────────────────────────────────────────────────

class TimerStartResponse(BaseModel):
    started: bool
    startTime: str
    elapsedSeconds: int


class TimerPauseResponse(BaseModel):
    paused: bool
    elapsedSeconds: int


class TimerResponse(BaseModel):
    elapsedSeconds: int
    isRunning: bool
