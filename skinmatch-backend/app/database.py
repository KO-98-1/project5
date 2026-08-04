"""MySQL(MariaDB) 커넥션. 이제 이 서버가 DB에 붙는 유일한 곳이다.

예전 버전은 `sqlite:///:memory:` + 더미 데이터였고, 실 DB는 클라이언트 쪽
glue/catalog.py·rag/retriever.py 가 pymysql 로 직접 조회했다. 지금은 반대다 -
DB는 여기서만 열고, 클라이언트는 HTTP 로만 받아 간다.

주의: `Base.metadata.create_all()` 을 부르지 않는다. skinmatch_db 는 팀이
같이 쓰는 라이브 스키마라서 ORM 이 테이블을 만들거나 고치면 안 된다.
모델(app/models.py)은 이미 존재하는 스키마를 그대로 반영한 매핑일 뿐이다.
"""
from __future__ import annotations

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

engine = create_engine(
    settings.database_url,
    echo=settings.db_echo,
    # 사내망 DB라 유휴 커넥션이 끊기는 일이 있다. 빌려줄 때 한 번 찔러보고,
    # MySQL 기본 wait_timeout(8시간)보다 훨씬 짧은 주기로 재활용한다.
    pool_pre_ping=True,
    pool_recycle=280,
    # 5+5 였다가 늘렸다. 근본 원인은 풀 크기가 아니라 느린 요청이 커넥션을
    # 오래 붙들던 것이었고(app/routes/analysis.py 의 db.close() 참고), 이건
    # 여유분이다. MySQL 기본 max_connections(151)에 비해 한참 작아서
    # 팀원 여러 명이 각자 서버를 띄워도 서버 쪽이 먼저 마르지 않는다.
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    # 풀이 빌 때 무한정 기다리지 않고 이 시간 뒤에 에러를 낸다(기본 30초).
    # 요청이 조용히 쌓이는 것보다 빨리 실패해서 로그에 남는 편이 낫다.
    pool_timeout=settings.db_pool_timeout,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# 서버가 기대하는 테이블. 없으면 스키마가 안 올라간 DB에 붙은 것이므로
# 조용히 500 을 내는 대신 시작할 때 알려 준다(app/main.py 의 lifespan).
REQUIRED_TABLES = (
    "users",
    "skin_profiles",
    "categories",
    "products",
    "ingredients",
    "product_ingredients",
    "rag_documents",
    "favorites",
    "analysis_results",
)


def check_schema() -> list[str]:
    """없는 테이블 이름을 돌려준다. 접속 자체가 안 되면 예외가 그대로 올라간다."""
    present = set(inspect(engine).get_table_names())
    return [name for name in REQUIRED_TABLES if name not in present]
