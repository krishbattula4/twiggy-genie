import unicodedata
from decimal import Decimal
from typing import Annotated

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from .models import CITIES, DIETS, LABELS

ALIASES = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "eggs": "egg",
    "milk": "dairy",
    "soya": "soy",
    "tree nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree_nuts": "tree_nut",
}


def label(term: str) -> str | None:
    key = " ".join(term.casefold().split())
    return key if key in LABELS else ALIASES.get(key)


def clean(value: str) -> str:
    if not value.strip() or any(unicodedata.category(ch) in {"Cc", "Cs"} for ch in value):
        raise ValueError("Invalid text")
    return value.strip()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class City(Input):
    city: str

    @field_validator("city")
    @classmethod
    def allowed_city(cls, value):
        if value not in CITIES:
            raise ValueError("Unsupported city")
        return value


class Preferences(City):
    diet: str
    allergens: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(max_length=32)
    budget: int | None = Field(default=None, ge=1, le=100_000)

    @field_validator("diet")
    @classmethod
    def allowed_diet(cls, value):
        if value not in DIETS:
            raise ValueError("Unsupported diet")
        return value

    @field_validator("allergens")
    @classmethod
    def terms(cls, values):
        return list(dict.fromkeys(clean(v) for v in values))


class ProfileEdit(Preferences):
    version: int = Field(ge=1)


class Credentials(Input):
    email: str = Field(max_length=320)
    password: SecretStr = Field(min_length=15, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password(cls, value):
        raw = value.get_secret_value()
        if not raw.strip() or len(set(raw)) == 1:
            raise ValueError("Weak password")
        return value

    @field_validator("email")
    @classmethod
    def email_address(cls, value):
        try:
            valid = validate_email(value.strip(), check_deliverability=False, allow_smtputf8=False)
        except EmailNotValidError as exc:
            raise ValueError("Invalid email") from exc
        return valid.ascii_email.lower()


class Registration(Preferences, Credentials):
    pass


class AddressInput(City):
    address_text: str = Field(min_length=1, max_length=300)
    lat: Decimal = Field(ge=-90, le=90, allow_inf_nan=False)
    lng: Decimal = Field(ge=-180, le=180, allow_inf_nan=False)

    @field_validator("address_text")
    @classmethod
    def validate_address(cls, value):
        return clean(value)

    @field_validator("lat", "lng", mode="before")
    @classmethod
    def numeric(cls, value):
        if type(value) not in (int, float) or len(str(value)) > 32:
            raise ValueError("Numeric coordinate required")
        return Decimal(str(value))


class AddressEdit(AddressInput):
    revision: int = Field(ge=1)


class AddressCreate(AddressInput):
    make_default: bool = False
