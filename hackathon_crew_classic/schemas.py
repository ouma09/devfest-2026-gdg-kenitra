"""Structured outputs the agents return. Pydantic validates every one."""

from pydantic import BaseModel, Field


class EventBrief(BaseModel):
    city: str = Field(description="City where the hackathon happens")
    date: str = Field(description="Event date, e.g. 2026-12-19")
    headcount: int = Field(description="Expected number of participants")
    budget_mad: int = Field(description="Total budget in Moroccan dirhams")
    theme: str = Field(description="Hackathon theme")


class VenueChoice(BaseModel):
    name: str
    city: str
    capacity: int
    price_mad: int = Field(description="Price for the day, in MAD")
    has_wifi: bool
    reason: str = Field(description="One sentence on why this venue")


class Speaker(BaseModel):
    name: str
    topic: str
    city: str


class SpeakerShortlist(BaseModel):
    people: list[Speaker]


class Invite(BaseModel):
    name: str
    message: str = Field(description="A short, friendly invitation message")


class SponsorPick(BaseModel):
    name: str
    tier: str
    amount_mad: int
    pitch: str = Field(description="Two sentences tailored to this sponsor")


class SponsorPlan(BaseModel):
    sponsors: list[SponsorPick]
    expected_total_mad: int


class MarketingKit(BaseModel):
    tagline: str
    linkedin_post: str
    x_post: str = Field(description="Under 280 characters")
    registration_blurb: str


class ScheduleItem(BaseModel):
    time: str
    item: str


class LogisticsPlan(BaseModel):
    schedule: list[ScheduleItem]
    checklist: list[str]
