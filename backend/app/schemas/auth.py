from pydantic import BaseModel, EmailStr, Field, model_validator


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    firstName: str = Field(min_length=1, max_length=100)
    lastName: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str

    @model_validator(mode="after")
    def validate_names(self):
        self.firstName = self.firstName.strip()
        self.lastName = self.lastName.strip()
        if not self.firstName or not self.lastName:
            raise ValueError("firstName and lastName are required")
        return self


class RefreshTokenRequest(BaseModel):
    refreshToken: str


class TokenResponse(BaseModel):
    token: str
    refreshToken: str


class MessageResponse(BaseModel):
    message: str
