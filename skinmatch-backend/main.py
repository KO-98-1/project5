"""SkinMatch API 서버 진입점.

이 프로세스 하나가 MySQL·Chroma·Ollama 세 곳에 붙는다. 클라이언트
(PySide6 앱)는 HTTP 로 이 서버만 부른다.

    cd skinmatch-backend
    python main.py                     # .env 의 API_HOST/API_PORT 사용
    python main.py --host 0.0.0.0      # 사내망 다른 PC에서도 접속 허용
    python main.py --port 8010         # 8000 이 이미 쓰이고 있을 때

    # 개발 중 자동 리로드
    uvicorn main:app --reload --port 8000

Swagger: http://<host>:<port>/docs
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import settings
from app.database import check_schema, engine
from app.routes import analysis, auth, products, users
from app.services import llm, vectorstore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
log = logging.getLogger("skinmatch")


def _probe() -> dict:
    """세 의존성의 상태를 한 번에 확인한다. 여기서 죽지는 않는다.

    MySQL 만 필수다. Chroma·Ollama 가 없으면 기능이 줄어든 채로(점수는 나오고
    자연어 설명은 DB 원문 폴백) 계속 서비스한다 - 데모 중에 Ollama 가 꺼져도
    화면이 비지 않아야 하기 때문이다.
    """
    report = {"database": {}, "chroma": {}, "ollama": {}}

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        missing = check_schema()
        report["database"] = {
            "ok": not missing,
            "target": settings.db_summary,
            "missing_tables": missing,
        }
    except Exception as e:
        report["database"] = {"ok": False, "target": settings.db_summary, "error": str(e)}

    report["chroma"] = {
        "ok": vectorstore.available(),
        "target": settings.chroma_summary,
        "collections": vectorstore.stats(),
    }

    ollama_ok = llm.available()
    models = llm.installed_models() if ollama_ok else []
    report["ollama"] = {
        "ok": ollama_ok,
        "target": settings.ollama_host,
        "embed_model": settings.embed_model,
        "chat_model": settings.chat_model,
        # 설정된 모델이 실제로 받아져 있는지. 이름에 태그가 붙는 경우가 있어
        # (bge-m3 vs bge-m3:latest) 접두사로 비교한다.
        "embed_model_present": any(m.split(":")[0] == settings.embed_model.split(":")[0]
                                   for m in models),
        "chat_model_present": any(m.split(":")[0] == settings.chat_model.split(":")[0]
                                  for m in models),
    }
    return report


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("SkinMatch API 시작")
    report = _probe()

    db = report["database"]
    if db.get("ok"):
        log.info("MySQL   OK   %s", db["target"])
    elif db.get("missing_tables"):
        log.error("MySQL   스키마 불일치 %s - 없는 테이블: %s",
                  db["target"], ", ".join(db["missing_tables"]))
    else:
        log.error("MySQL   접속 실패 %s - %s", db["target"], db.get("error"))
        log.error("        .env 의 DB_HOST/DB_USER/DB_PASSWORD 를 확인하세요.")

    chroma = report["chroma"]
    if chroma["ok"]:
        log.info("Chroma  OK   %s (컬렉션 %d개)", chroma["target"], len(chroma["collections"]))
    else:
        log.warning("Chroma  없음 %s - 유사 사례 보강 없이 동작합니다", chroma["target"])

    ollama = report["ollama"]
    if ollama["ok"]:
        log.info("Ollama  OK   %s (임베딩 %s / 생성 %s)",
                 ollama["target"], settings.embed_model, settings.chat_model)
        for key, name in (("embed_model_present", settings.embed_model),
                          ("chat_model_present", settings.chat_model)):
            if not ollama[key]:
                log.warning("        모델 '%s' 이 안 받아져 있습니다 - `ollama pull %s`", name, name)
    else:
        log.warning("Ollama  없음 %s - 자연어 설명이 DB 원문으로 나옵니다", ollama["target"])

    app.state.startup_report = report
    yield
    log.info("SkinMatch API 종료")


app = FastAPI(
    title="SkinMatch API",
    description=(
        "피부 고민 맞춤 화장품 추천 서비스. MySQL(skinmatch_db) · Chroma 벡터 DB · "
        "로컬 LLM(Ollama) 을 이 서버가 모아서 제공한다."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

# 데스크톱 클라이언트라 브라우저 출처 제약이 없고, 사내망 데모용이라 전부 허용한다.
# 외부에 노출할 일이 생기면 allow_origins 를 좁힐 것.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(products.router)
app.include_router(analysis.router)
app.include_router(users.router)


@app.get("/", tags=["health"])
def read_root():
    return {
        "status": "ok",
        "message": "SkinMatch API 서버가 실행 중입니다",
        "version": app.version,
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["health"])
def health():
    """MySQL·Chroma·Ollama 를 지금 다시 찔러 보고 결과를 돌려준다.

    시작 로그를 놓쳤거나, 서버를 띄운 뒤에 Ollama 를 켠 경우를 확인하는 용도다.
    """
    report = _probe()
    return {"ok": bool(report["database"].get("ok")), **report}


if __name__ == "__main__":
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="SkinMatch API 서버")
    parser.add_argument("--host", default=settings.api_host,
                        help=f"기본 {settings.api_host} (0.0.0.0 이면 외부 접속 허용)")
    parser.add_argument("--port", type=int, default=settings.api_port,
                        help=f"기본 {settings.api_port}")
    parser.add_argument("--reload", action="store_true", help="코드 변경 시 자동 재시작")
    args = parser.parse_args()

    print(f"서버 시작:  http://{args.host}:{args.port}")
    print(f"Swagger:   http://{args.host}:{args.port}/docs")
    print(f"상태 확인: http://{args.host}:{args.port}/health")

    uvicorn.run("main:app" if args.reload else app,
                host=args.host, port=args.port, reload=args.reload)
