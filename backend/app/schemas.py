from pydantic import BaseModel


class SearchResultOut(BaseModel):
    catalog_number: str
    name: str
    manufacturer: str
    category: str | None
    price_amount: float | None
    price_currency: str | None
    status: str
    source: str
    score: float | None
    match_type: str
    reason: str


class ProductDetailOut(BaseModel):
    catalog_number: str
    name: str
    name_harvester: str | None
    manufacturer: str
    category: str | None
    category_raw: str | None
    category_source: str | None
    package_raw: str | None
    package_quantity: float | None
    package_unit: str | None
    price_raw: str | None
    price_amount: float | None
    price_currency: str | None
    attributes_raw: str | None
    attributes_tags: list[str] | None
    description: str | None
    specs: dict | None
    source: str
    status: str

    model_config = {"from_attributes": True}
