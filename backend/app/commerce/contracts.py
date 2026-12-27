from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..inputs import clean
from ..models import CITIES, DIETS

MESSAGES = {
    "group_locked": "Group is locked; ask the owner for a new review.",
    "group_limit": "Group capacity reached.",
    "invite_invalid": "Invitation is invalid, expired, revoked or exhausted.",
    "already_member": "Already a member of this group.",
    "owner_cart_not_empty": "Clear your own cart before reviewing a group.",
    "invalid_arguments": "Check required fields, types and limits in tools/list.",
    "unavailable": "Service unavailable. Check current state before retrying writes.",
    "response_too_large": "Reduce the page size or cart size.",
    "authentication_required": "Sign in again.",
    "restaurant_missing": "Restaurant not found.",
    "dish_missing": "Dish not found.",
    "line_missing": "Cart line not found.",
    "city_conflict": "Use a restaurant and destination in your profile city.",
    "closed": "This restaurant is closed.",
    "diet_conflict": "This item conflicts with your dietary restrictions.",
    "allergen_conflict": "This dish lists an excluded allergen.",
    "allergen_unknown": "This allergy does not match one label our menus record, so nothing can be "
    "checked or ordered. Clarify it first: dairy, egg, gluten, peanut, shellfish, soy or "
    "tree nut. Never guess.",
    "metadata_unknown": "The dish has incomplete allergen metadata.",
    "over_budget": "Reduce the quantity or choose a lower price.",
    "eta_unknown": "Select an owned destination within the city's catalog coverage.",
    "too_late": "The simulated estimate exceeds the time limit.",
    "destination_missing": "Select an active delivery destination.",
    "outside_delivery_area": "This spot is outside the area this city's restaurants deliver to.",
    "empty_cart": "Add an item before requesting a preview.",
    "different_restaurant": "Clear the existing cart first or keep its restaurant.",
    "invalid_quantity": "Use a whole number from 1 through 99.",
    "cart_changed": "Refresh the cart and try again.",
    "key_conflict": "Use a different idempotency key for a different command.",
    "confirmation_missing": "Request an order preview.",
    "confirmation_used": "This preview has already been consumed.",
    "confirmation_expired": "The preview expired. Request a new preview.",
    "quote_changed": "Details changed. Review a new preview.",
    "approval_required": "Explicit approval is required.",
    "second_approval_required": "Ask again above ₹2,000. Only after a second approval, "
    "send the same confirmation ID with the returned second_challenge.",
    "invalid_evidence": "Trusted authorization evidence is missing or invalid.",
    "order_missing": "Order not found.",
    "not_cancellable": "Only a simulated order still in PLACED can be cancelled.",
}


class Conflict(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(MESSAGES[code])


DishID = Annotated[str, Field(pattern=r"^D[0-9]{4}$")]
RestaurantID = Annotated[str, Field(pattern=r"^R[0-9]{3}$")]
Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,100}$")]
Amount = Annotated[int, Field(ge=1, le=100_000)]
Minutes = Annotated[int, Field(ge=1, le=1440)]
Term = Annotated[str, Field(min_length=1, max_length=64)]


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    diet: str | None = None
    allergens: list[Term] = Field(default_factory=list, max_length=32)
    budget: Amount | None = None
    under: Amount | None = None
    max_total_paise: int | None = Field(default=None, ge=1, le=10_000_000)
    max_eta_minutes: Minutes | None = None

    @field_validator("diet")
    @classmethod
    def diet_name(cls, v):
        if v is not None and v not in DIETS:
            raise ValueError("Unsupported diet")
        return v

    @field_validator("allergens")
    @classmethod
    def terms(cls, v):
        return [clean(term) for term in v]


class Filters(Limits):
    # HTTP query numbers arrive as strings.
    model_config = ConfigDict(strict=False)
    city: str | None = None
    query: str = Field(default="", max_length=80)
    cuisine: str = Field(default="", max_length=60)
    min_price: int = Field(default=0, ge=0, le=100_000)
    max_price: Amount | None = None
    min_rating: float = Field(default=0, ge=0, le=5)
    price_band: int | None = Field(default=None, ge=1, le=4)
    spice_level: int | None = Field(default=None, ge=0, le=5)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    max_spice: int | None = Field(default=None, ge=0, le=5)
    jain_friendly: bool | None = None
    availability: Literal["open", "closed", "all"] = "open"
    offset: int = Field(default=0, ge=0, le=3000)
    limit: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def bounds(self):
        if self.city is not None and self.city not in CITIES:
            raise ValueError("Unsupported city")
        if self.max_price is not None and self.min_price > self.max_price:
            raise ValueError("Invalid price range")
        if (
            self.min_spice is not None
            and self.max_spice is not None
            and self.min_spice > self.max_spice
        ):
            raise ValueError("Invalid spice range")
        if self.spice_level is not None and (
            self.min_spice is not None
            and self.spice_level < self.min_spice
            or self.max_spice is not None
            and self.spice_level > self.max_spice
        ):
            raise ValueError("Exact spice level is outside the requested range")
        clean(self.query or "-")
        clean(self.cuisine or "-")
        return self


class Browse(Filters):
    """Website only. MCP tools keep the plain Filters contract."""

    view_only: bool = False


class BrowseMenu(Browse):
    # A whole menu fits in one page unless the caller asks for a smaller one.
    limit: int = Field(default=50, ge=1, le=50)


class Write(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_version: int | None = Field(default=None, ge=1)
    idempotency_key: Key | None = None


class CartSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    cart_id: Annotated[UUID, Field(strict=False)]
    expected_version: int = Field(ge=1)


class Portion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    dish_id: DishID
    quantity: int = Field(default=1, ge=1, le=99)


Also = Annotated[list[Portion], Field(max_length=4)]


class Change(Write):
    dish_id: DishID
    quantity: int = Field(default=1, ge=1, le=99)
    replace_dish_id: DishID | None = None
    also: Also = Field(default_factory=list)
    limits: Limits = Field(default_factory=Limits)


class Replace(Write):
    quantity: int = Field(ge=0, le=99)
    limits: Limits = Field(default_factory=Limits)


class Preview(Write):
    address_id: Annotated[UUID, Field(strict=False)] | None = None
    limits: Limits = Field(default_factory=Limits)


class Effective(BaseModel):
    diet: str
    allergens: list[str]
    unresolved: list[str]
    max_total_paise: int | None
    max_eta_minutes: int | None


class Estimate(BaseModel):
    prep_minutes: int
    travel_minutes: int | None
    total_minutes: int | None
    destination_type: str
    model: str = "simulated-v1"
    assumptions: str = "Parallel prep, great-circle travel at 20 km/h. No traffic or routing data."


class Merchant(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class Item(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] | None
    rating: float
    price: int
    prep_minutes: int


class Match(BaseModel):
    restaurant: Merchant
    dish: Item
    eta: Estimate
    orderable: bool


class ConflictSummary(BaseModel):
    diet_conflict: int = 0
    allergen_conflicts: dict[str, int] = Field(default_factory=dict)
    metadata_unknown: int = 0
    over_budget: int = 0
    too_late: int = 0


class Results(BaseModel):
    restaurant: Merchant | None = None
    matches: list[Match]
    next_offset: int | None
    constraints: Effective
    conflict_summary: ConflictSummary | None = None
    limitation: str = "Listed allergens only. Ingredients and cross-contact are unverified."


class Line(BaseModel):
    dish: Item
    quantity: int
    unit_paise: int
    subtotal_paise: int
    blockers: list[str]


class Basket(BaseModel):
    cart_id: UUID
    version: int
    restaurant: Merchant | None
    lines: list[Line]
    total_paise: int
    additional_fees_paise: Literal[0] = 0
    constraints: Effective
    blockers: list[str]
    eta: Estimate | None
    limitation: str = "Listed allergens only. Empty lists cannot establish allergy safety."


class Destination(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    revision: int
    city: str
    source: str
    address_text: str | None


class Quote(BaseModel):
    confirmation_id: str
    cart: Basket
    destination: Destination
    profile_version: int
    approvals_required: int
    expires_at: datetime
    simulated: bool = True


class Event(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    status: str
    occurred_at: datetime


class Receipt(BaseModel):
    order_id: UUID
    placed_at: datetime
    status: str
    events: list[Event]
    cart: Basket
    destination: Destination
    simulated: bool = True


class Timeline(BaseModel):
    """When the simulator reaches each stage. Unrelated to the real-world estimate."""

    server_time: datetime
    due: dict[str, datetime]


class TrackedReceipt(Receipt):
    """Website receipt. MCP keeps the plain Receipt contract."""

    simulation: Timeline
