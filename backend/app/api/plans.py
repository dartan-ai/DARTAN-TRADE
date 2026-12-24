from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator

from app.api.deps import Ctx, CurrentUser
from app.market.groups import SYMBOL

router = APIRouter(prefix="/plans", tags=["plans"])


class Item(BaseModel):
    symbol: str = Field(pattern=SYMBOL)
    weight: float = Field(gt=0, le=1000, allow_inf_nan=False)


class Split(BaseModel):
    amount: Decimal = Field(ge=20, le=Decimal("1000000"), allow_inf_nan=False)
    items: Annotated[list[Item], Field(min_length=1, max_length=15)]

    @field_validator("items")
    @classmethod
    def _once(cls, items: list[Item]) -> list[Item]:
        if len({i.symbol for i in items}) < len(items):
            raise ValueError("Hay un activo repetido")
        return items

    def weights(self) -> dict[str, float]:
        return {i.symbol: i.weight for i in self.items}


class PlanBody(Split):
    key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    name: str = Field(min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def _named(cls, name: str) -> str:
        if not name.strip():
            raise ValueError("Ponle un nombre")
        return name.strip()


@router.get("")
async def plans(ctx: Ctx, user: CurrentUser) -> list[dict]:
    return await ctx.plans.all(user.id)


@router.get("/ideas")
async def ideas(ctx: Ctx, _: CurrentUser) -> list[dict]:
    return await ctx.plans.ideas()


@router.post("/preview")
async def preview(body: Split, ctx: Ctx, _: CurrentUser) -> dict:
    return await ctx.plans.preview(body.amount, body.weights())


@router.post("", status_code=201)
async def create(body: PlanBody, ctx: Ctx, user: CurrentUser) -> dict:
    return {"id": (await ctx.plans.create(user.id, body.key, body.name, body.amount, body.weights())).id}


@router.get("/{plan_id}/curve")
async def curve(plan_id: int, ctx: Ctx, user: CurrentUser) -> list[dict]:
    return await ctx.plans.curve(user.id, plan_id)


@router.post("/{plan_id}/sell")
async def sell(plan_id: int, ctx: Ctx, user: CurrentUser) -> dict:
    return ctx.plans.view(await ctx.plans.sell(user.id, plan_id), {})
