from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Product
from app.schemas import ProductDetailOut, SearchResultOut
from app.search import hybrid_search

app = FastAPI(title="Product Catalog Search API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/search", response_model=list[SearchResultOut])
def search(
    q: str | None = Query(default=None, description="Catalog number or free-text search query"),
    manufacturer: str | None = None,
    category: str | None = None,
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    return hybrid_search(db, q=q, manufacturer=manufacturer, category=category, limit=limit)


@app.get("/products/{catalog_number}", response_model=ProductDetailOut)
def get_product(catalog_number: str, db: Session = Depends(get_db)):
    product = (
        db.query(Product)
        .filter(func.upper(Product.catalog_number) == catalog_number.strip().upper())
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@app.get("/manufacturers", response_model=list[str])
def list_manufacturers(db: Session = Depends(get_db)):
    rows = db.query(Product.manufacturer).distinct().order_by(Product.manufacturer).all()
    return [r[0] for r in rows]


@app.get("/categories", response_model=list[str])
def list_categories(db: Session = Depends(get_db)):
    rows = (
        db.query(Product.category)
        .filter(Product.category.is_not(None))
        .distinct()
        .order_by(Product.category)
        .all()
    )
    return [r[0] for r in rows]
