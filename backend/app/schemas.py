import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationInfo, model_validator


class GenerateRequest(BaseModel):
    website_url: HttpUrl
    goal: Literal["newsletter", "discount", "lead_magnet"] = "newsletter"
    audience: str | None = Field(default=None, max_length=240)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BrandAnalysis(Strict):
    brand_summary: str = Field(min_length=1, max_length=600)
    likely_audience: str = Field(min_length=1, max_length=300)
    tone: str = Field(min_length=1, max_length=100)
    value_proposition: str = Field(min_length=1, max_length=300)


class PopupVariant(Strict):
    name: str = Field(min_length=1, max_length=50)
    headline: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=220)
    cta: str = Field(min_length=1, max_length=32)
    incentive: str = Field(max_length=100)
    rationale: str = Field(min_length=1, max_length=250)
    tone: str = Field(min_length=1, max_length=30)


class PopupSet(Strict):
    variants: list[PopupVariant] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def check(self, info: ValidationInfo):
        for field in ("name", "headline"):
            if len({getattr(v, field).lower() for v in self.variants}) != 3:
                raise ValueError(f"variant {field}s must be different")

        # Heuristic guard against invented offers.
        evidence = (info.context or {}).get("evidence", "").lower()
        for v in self.variants:
            copy = f"{v.headline} {v.body} {v.cta} {v.incentive}".lower()
            claims = re.findall(r"\d+\s?%|[$₹€£]\s?\d+", copy)
            claims += re.findall(r"\b(?:free|discount|off|sale|guarantee)\b", v.incentive.lower())
            if any(c not in evidence for c in claims):
                raise ValueError("offer is not supported by website evidence")
        return self


class BrandContext(BaseModel):
    website_url: str
    title: str
    description: str
    page_text: str
    brand_summary: str


class VariantOut(PopupVariant):
    warnings: list[str] = []


class GenerateResponse(BaseModel):
    brand: BrandContext
    variants: list[VariantOut]