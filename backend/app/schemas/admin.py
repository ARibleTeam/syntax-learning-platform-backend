from pydantic import BaseModel, EmailStr, Field, model_validator


class AdminTaskListItem(BaseModel):
    id: str
    title: str
    difficulty: str
    topicId: str
    topicTitle: str


class AdminTaskListResponse(BaseModel):
    tasks: list[AdminTaskListItem]
    total: int
    limit: int
    offset: int


class AdminTaskExampleItem(BaseModel):
    id: str
    input: str
    output: str
    hidden: bool
    sortOrder: int


class AdminTaskSolutionItem(BaseModel):
    id: str
    code: str
    author: str
    description: str | None = None


class AdminTaskDetail(BaseModel):
    id: str
    title: str
    description: str | None = None
    difficulty: str
    starterCode: str | None = None
    topicId: str
    topicTitle: str
    examples: list[AdminTaskExampleItem]
    solution: AdminTaskSolutionItem


class AdminTaskDetailResponse(BaseModel):
    task: AdminTaskDetail


class AdminTaskUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    difficulty: str = Field(pattern="^(Easy|Medium|Hard)$")
    starterCode: str | None = None
    topicId: str


class AdminTaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    difficulty: str = Field(pattern="^(Easy|Medium|Hard)$")
    starterCode: str | None = None
    topicId: str


class AdminTaskExampleUpdateItem(BaseModel):
    id: str | None = None
    input: str
    output: str
    hidden: bool = False
    sortOrder: int = 0


class AdminTaskExamplesUpdateRequest(BaseModel):
    examples: list[AdminTaskExampleUpdateItem]


class AdminTaskSolutionUpdateItem(BaseModel):
    id: str | None = None
    code: str
    author: str = "Система"
    description: str | None = None


class AdminTaskSolutionUpdateRequest(BaseModel):
    solution: AdminTaskSolutionUpdateItem


class AdminTaskCreateWithRelationsRequest(AdminTaskCreateRequest):
    examples: list[AdminTaskExampleUpdateItem] = Field(default_factory=list)
    solution: AdminTaskSolutionUpdateItem


class AdminTaskExportItem(BaseModel):
    title: str
    description: str | None = None
    difficulty: str = Field(pattern="^(Easy|Medium|Hard)$")
    starterCode: str | None = None
    topicId: str | None = None
    topicTitle: str | None = None
    examples: list[AdminTaskExampleUpdateItem] = Field(default_factory=list)
    solution: AdminTaskSolutionUpdateItem


class AdminTaskExportResponse(BaseModel):
    tasks: list[AdminTaskExportItem]


class AdminTaskImportRequest(BaseModel):
    tasks: list[AdminTaskExportItem]


class AdminTheorySectionItem(BaseModel):
    id: str
    topicId: str
    title: str
    content: str
    sortOrder: int


class AdminTheorySectionListResponse(BaseModel):
    sections: list[AdminTheorySectionItem]
    total: int
    limit: int
    offset: int


class AdminTheorySectionDetailResponse(BaseModel):
    section: AdminTheorySectionItem


class AdminTheorySectionCreateRequest(BaseModel):
    topicId: str
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1)
    sortOrder: int = 0


class AdminTheorySectionUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1)
    sortOrder: int = 0


class AdminTheoryTopicItem(BaseModel):
    id: str
    title: str
    subtitle: str
    difficulty: str
    color: str
    longDescription: str | None = None
    codeSnippet: str | None = None


class AdminTheoryTopicDetailResponse(BaseModel):
    topic: AdminTheoryTopicItem


class AdminTheoryTopicListResponse(BaseModel):
    topics: list[AdminTheoryTopicItem]
    total: int
    limit: int
    offset: int


class AdminTheoryTopicUpdateRequest(BaseModel):
    subtitle: str = ""
    difficulty: str = Field(pattern="^(Easy|Medium|Hard)$")
    color: str = "#E0F2FE"
    longDescription: str | None = None
    codeSnippet: str | None = None


class AdminTheoryTopicCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    subtitle: str | None = None
    difficulty: str = Field(default="Easy", pattern="^(Easy|Medium|Hard)$")
    color: str = "#E0F2FE"
    longDescription: str | None = None
    codeSnippet: str | None = None


class AdminTheorySectionExportItem(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1)
    sortOrder: int = 0


class AdminTheoryTopicExportItem(BaseModel):
    title: str
    subtitle: str = ""
    difficulty: str = Field(default="Easy", pattern="^(Easy|Medium|Hard)$")
    color: str = "#E0F2FE"
    longDescription: str | None = None
    codeSnippet: str | None = None
    sortOrder: int = 0
    sections: list[AdminTheorySectionExportItem] = Field(default_factory=list)


class AdminTheoryExportResponse(BaseModel):
    topics: list[AdminTheoryTopicExportItem]


class AdminTheoryImportRequest(BaseModel):
    topics: list[AdminTheoryTopicExportItem]


class AdminUserListItem(BaseModel):
    id: str
    name: str
    email: str
    level: int
    xp: int
    created_at: str | None = None


class AdminUserListResponse(BaseModel):
    users: list[AdminUserListItem]
    total: int
    limit: int
    offset: int


class AdminUserTopicProgressItem(BaseModel):
    topicTitle: str
    status: str
    solvedCount: int
    errorCount: int


class AdminUserAchievementItem(BaseModel):
    title: str
    unlocked: bool


class AdminUserDailyActivityItem(BaseModel):
    date: str
    successCount: int
    errorCount: int


class AdminUserNotificationItem(BaseModel):
    title: str
    type: str
    read: bool
    createdAt: str | None = None


class AdminUserDetail(BaseModel):
    id: str
    name: str
    email: str
    level: int
    xp: int
    nextLevelXp: int
    created_at: str | None = None
    topicProgress: list[AdminUserTopicProgressItem]
    achievements: list[AdminUserAchievementItem]
    recentActivity: list[AdminUserDailyActivityItem]
    recentNotifications: list[AdminUserNotificationItem]


class AdminUserDetailResponse(BaseModel):
    user: AdminUserDetail


class AdminUserCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=6, max_length=255)
    level: int | None = Field(default=None, ge=1)
    xp: int | None = Field(default=None, ge=0)
    nextLevelXp: int | None = Field(default=None, ge=1)


class AdminUserUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    level: int = Field(ge=1)
    xp: int = Field(ge=0)
    nextLevelXp: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_level_progress(self):
        if self.nextLevelXp <= self.xp:
            raise ValueError("nextLevelXp must be greater than xp")
        return self


class AdminUserExportItem(BaseModel):
    name: str
    email: str
    passwordHash: str | None = None
    password: str | None = None
    level: int = Field(ge=1)
    xp: int = Field(ge=0)
    nextLevelXp: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_password_source(self):
        if not self.passwordHash and not self.password:
            raise ValueError("Either passwordHash or password must be provided")
        if self.nextLevelXp <= self.xp:
            raise ValueError("nextLevelXp must be greater than xp")
        return self


class AdminUserExportResponse(BaseModel):
    users: list[AdminUserExportItem]


class AdminUserImportRequest(BaseModel):
    users: list[AdminUserExportItem]
