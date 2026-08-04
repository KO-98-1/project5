"""라이브 skinmatch_db 스키마를 그대로 반영한 SQLAlchemy 매핑.

예전 모델은 SQLite 더미용이라 실 스키마와 어긋나 있었다. 주요 차이:

  - product_id / ingredient_id 는 INTEGER 가 아니라 VARCHAR(20) ("p_001")
  - rag_documents 테이블이 아예 없었다 (매칭 점수·근거의 원천)
  - analysis_results 테이블이 없었다 (분석 결과 저장)
  - skin_profiles.allergies_json 누락, user_id UNIQUE 아님
  - 대부분의 컬럼이 실제로는 NULL 허용

이 파일은 스키마를 만들지 않는다 - create_all() 은 호출하지 않는다
(app/database.py 참고).
"""
from datetime import datetime

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True)
    login_id = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    nickname = Column(String(50), nullable=True)
    email = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    skin_profiles = relationship("SkinProfile", back_populates="user")
    favorites = relationship("Favorite", back_populates="user")


class SkinProfile(Base):
    __tablename__ = "skin_profiles"

    profile_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    gender = Column(String(10), nullable=True)            # 남성/여성
    age_group = Column(String(20), nullable=True)         # 10대/20대/30대/40대 이상
    skin_type = Column(String(20), nullable=True)         # 건성/지성/복합성/민감성
    concerns_json = Column(JSON, nullable=True)           # ["모공", "미백"]
    external_factors_json = Column(JSON, nullable=True)   # ["스트레스"]
    allergies_json = Column(JSON, nullable=True)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    user = relationship("User", back_populates="skin_profiles")


class Category(Base):
    __tablename__ = "categories"

    category_id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), nullable=False)             # "스킨(토너)" 처럼 괄호 부연설명 포함

    products = relationship("Product", back_populates="category")


class Product(Base):
    __tablename__ = "products"

    product_id = Column(String(20), primary_key=True, index=True)
    category_id = Column(Integer, ForeignKey("categories.category_id"), nullable=True)
    brand = Column(String(50), nullable=True)
    name = Column(String(200), nullable=False)
    price = Column(Integer, nullable=True)
    sales_count = Column(Integer, default=0)
    image_url = Column(String(500), nullable=True)

    category = relationship("Category", back_populates="products")
    product_ingredients = relationship(
        "ProductIngredient", back_populates="product",
        order_by="ProductIngredient.display_order",
    )


class Ingredient(Base):
    __tablename__ = "ingredients"

    ingredient_id = Column(String(20), primary_key=True, index=True)
    inci_name = Column(String(255), nullable=False)
    korean_name = Column(String(255), nullable=True)
    recommended_skin_type = Column(JSON, nullable=True)

    product_ingredients = relationship("ProductIngredient", back_populates="ingredient")
    rag_documents = relationship("RagDocument", back_populates="ingredient")

    @property
    def display_name(self) -> str:
        """화면에는 한글명을 쓰고, 없으면 INCI 명으로 대체한다."""
        return self.korean_name or self.inci_name


class ProductIngredient(Base):
    __tablename__ = "product_ingredients"

    product_id = Column(String(20), ForeignKey("products.product_id"), primary_key=True)
    ingredient_id = Column(String(20), ForeignKey("ingredients.ingredient_id"), primary_key=True)
    display_order = Column(Integer, nullable=True)

    product = relationship("Product", back_populates="product_ingredients")
    ingredient = relationship("Ingredient", back_populates="product_ingredients")


class RagDocument(Base):
    """성분 × 피부고민별 근거 문서. 매칭 점수와 '왜 좋은지' 문구의 원천이다.

    polarity 는 'positive' / 'caution' 두 값만 쓰인다.
    concern_type 은 UI의 고민 항목과 표기가 정확히 같다
    (모공 / 여드름 / 미백 / 주름 / 붉어짐).
    """

    __tablename__ = "rag_documents"

    doc_id = Column(Integer, primary_key=True, index=True)
    ingredient_id = Column(String(20), ForeignKey("ingredients.ingredient_id"), nullable=True)
    concern_type = Column(String(20), nullable=True)
    polarity = Column(String(10), nullable=True)
    description = Column(Text, nullable=True)
    source_title = Column(Text, nullable=True)            # PMID/DOI 등 근거 출처
    chroma_id = Column(String(50), nullable=True)         # Chroma 청크 id (있으면)

    ingredient = relationship("Ingredient", back_populates="rag_documents")


class Favorite(Base):
    __tablename__ = "favorites"

    favorite_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=True)
    product_id = Column(String(20), ForeignKey("products.product_id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    user = relationship("User", back_populates="favorites")
    product = relationship("Product")


class AnalysisResult(Base):
    """분석 요청 기록. 순서 문서 11번(점수·근거를 서버가 저장)에 해당한다."""

    __tablename__ = "analysis_results"

    analysis_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=True)
    product_id = Column(String(20), ForeignKey("products.product_id"), nullable=True)
    score = Column(Integer, nullable=True)
    positive_json = Column(JSON, nullable=True)
    caution_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    user = relationship("User")
    product = relationship("Product")
