"""매칭 점수 + 근거 설명. 예전 rag/retriever.py 가 하던 일을 서버 안으로 옮긴 것.

바뀐 것은 '누가 부르는지'다. 계산 자체는 그대로 MySQL 의 rag_documents 를
근거로 하고, 문장 생성도 그대로 Ollama 를 쓴다. 다만 pymysql 직접 접속 대신
서버의 SQLAlchemy 세션을 쓰고, 클라이언트가 아니라 FastAPI 라우터가 부른다.

응답은 두 단계로 나눠 둔다. 상세 화면을 열자마자 점수가 보여야 하는데
EXAONE 문장 생성은 몇 초 걸리기 때문이다.

  analyze()  MySQL 만 본다. 빠르다(수십 ms). 점수·성분·근거.
  explain()  Chroma 검색 + Ollama 생성. 느리다(수 초). 자연어 문구.

라우터도 이 경계에 맞춰 엔드포인트가 둘이다
(/analysis, /analysis/explain - app/routes/analysis.py).
"""
from __future__ import annotations

import json
import logging

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Ingredient,
    Product,
    ProductIngredient,
    RagDocument,
    SkinProfile,
)
from app.services import llm, vectorstore

log = logging.getLogger(__name__)

# 점수 공식 (docs/README 의 정의를 그대로 옮긴 것)
#   기본 50점 + 긍정 성분 비율 × 40 − 주의 성분 비율 × 30, 0~100 으로 자름
BASE_SCORE = 50.0
POSITIVE_WEIGHT = 40.0
CAUTION_WEIGHT = 30.0

# 잘라 보내는 reason/evidence 는 이제 호환용이다.
#
# 원래는 화면 폭이 좁아서(480px) 원문을 그대로 넣으면 카드가 늘어난다는 이유로
# 여기서 '…' 로 잘랐다. 그런데 클라이언트 상세 화면이 word wrap + 세로 스크롤로
# 바뀌어서 폭 걱정이 없어졌고, 잘린 문장만 보이는 게 오히려 문제가 됐다.
# 그래서 원문을 reason_full/evidence_full 로 같이 보내고 화면은 그쪽을 먼저 쓴다
# (문장 생성 프롬프트도 원문을 쓴다). 잘린 필드는 구버전 클라이언트와
# analysis_results 에 이미 쌓인 기록의 모양을 유지하려고 남겨 둔다.
REASON_LIMIT = 70
EVIDENCE_LIMIT = 40

DISCLAIMER = (
    "본 서비스는 화장품 성분 정보와 문서 관련성을 제공할 뿐, 피부 질환을 진단하거나 "
    "치료를 처방하지 않습니다. 주의 성분 정보는 사용자가 입력한 정보와 공개 문서를 "
    "바탕으로 하므로 사용 전 패치 테스트와 전문가 확인이 필요하며, 통증·염증·급격한 "
    "악화 등이 있다면 피부과 등 전문가 상담을 권장합니다."
)


# ---------------------------------------------------------------------------
# 도우미
# ---------------------------------------------------------------------------

def as_list(value) -> list[str]:
    """concerns_json 같은 JSON 컬럼을 항상 list[str] 로 만든다.

    SQLAlchemy 의 JSON 타입이 보통 알아서 역직렬화해 주지만, 드라이버/서버
    버전에 따라 문자열이 그대로 오는 경우가 있어 양쪽을 다 받는다.
    """
    if isinstance(value, list):
        return [str(v) for v in value if v]
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        if isinstance(parsed, list):
            return [str(v) for v in parsed if v]
    return []


def shorten(text, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def profile_to_dict(profile: SkinProfile | None) -> dict:
    if profile is None:
        return {"gender": None, "age_group": None, "skin_type": None,
                "concerns": [], "external_factors": []}
    return {
        "gender": profile.gender,
        "age_group": profile.age_group,
        "skin_type": profile.skin_type,
        "concerns": as_list(profile.concerns_json),
        "external_factors": as_list(profile.external_factors_json),
    }


def build_concern_summary(profile: dict) -> str:
    parts = [p for p in [profile.get("skin_type")] + (profile.get("concerns") or []) if p]
    return " · ".join(parts) + " 기준" if parts else ""


def profile_to_sentence(profile: dict) -> str:
    age_group = profile.get("age_group") or ""
    gender = profile.get("gender") or ""
    skin_type = profile.get("skin_type") or ""
    concerns = profile.get("concerns") or []
    concern_text = ", ".join(concerns) if concerns else "특별한 고민 없음"
    return f"{age_group} {gender}이며 {skin_type} 피부이고 {concern_text}이 고민입니다"


def fallback_text(ingredients: list[dict], verb: str) -> str:
    """Ollama 가 없어도 화면에 뭔가는 보여준다 - DB 문구를 그대로 나열한다."""
    if not ingredients:
        return ""
    names = ", ".join(i["name"] for i in ingredients)
    return f"{names} 성분이 {verb} 것으로 DB에 기록되어 있습니다."


# ---------------------------------------------------------------------------
# 점수 계산 (MySQL 만 사용 - 빠름)
# ---------------------------------------------------------------------------

def compute_score(db: Session, product_id: str, concerns: list[str]) -> dict:
    total_ingredients = (
        db.query(func.count(ProductIngredient.ingredient_id))
        .filter(ProductIngredient.product_id == product_id)
        .scalar()
    ) or 0

    positive: list[dict] = []
    caution: list[dict] = []

    if concerns:
        rows = (
            db.query(
                Ingredient.korean_name,
                Ingredient.inci_name,
                RagDocument.polarity,
                RagDocument.description,
                RagDocument.source_title,
            )
            .join(ProductIngredient,
                  ProductIngredient.ingredient_id == Ingredient.ingredient_id)
            .join(RagDocument, RagDocument.ingredient_id == Ingredient.ingredient_id)
            .filter(
                ProductIngredient.product_id == product_id,
                RagDocument.concern_type.in_(concerns),
            )
            .order_by(RagDocument.doc_id)
            .all()
        )

        # 성분 하나가 여러 고민에 걸리면 행이 여러 개 나온다. 화면에 같은 성분이
        # 두 번 뜨는 것도, 점수 분자가 부풀는 것도 막기 위해 성분명으로 접는다
        # (doc_id 순으로 정렬해 뒀으니 가장 먼저 등록된 근거가 남는다).
        seen: dict[tuple[str, str], bool] = {}
        for korean_name, inci_name, polarity, description, source_title in rows:
            name = korean_name or inci_name
            if not name or polarity not in ("positive", "caution"):
                continue
            key = (polarity, name)
            if key in seen:
                continue
            seen[key] = True
            item = {
                "name": name,
                "reason": shorten(description, REASON_LIMIT),
                "reason_full": " ".join(str(description or "").split()),
                "evidence": shorten(source_title, EVIDENCE_LIMIT),
                "evidence_full": " ".join(str(source_title or "").split()),
            }
            (positive if polarity == "positive" else caution).append(item)

    score = BASE_SCORE
    if total_ingredients > 0:
        score += (len(positive) / total_ingredients) * POSITIVE_WEIGHT
        score -= (len(caution) / total_ingredients) * CAUTION_WEIGHT
    score = round(max(0.0, min(100.0, score)))

    return {
        "score": score,
        "total_ingredients": total_ingredients,
        "positive_ingredients": positive,
        "caution_ingredients": caution,
    }


def analyze(db: Session, product: Product, profile: dict) -> dict:
    """상세 화면이 바로 렌더링할 수 있는 dict. LLM 을 부르지 않아 빠르다."""
    concerns = profile.get("concerns") or []
    if not concerns:
        return {
            "product_id": product.product_id,
            "product_name": product.name,
            "score": 0,
            "concern_summary": "분석 준비 안 됨",
            "positive_ingredients": [],
            "caution_ingredients": [],
            "caution_note": "내 정보에서 피부 고민을 저장하면 맞춤 점수가 나옵니다.",
            "total_ingredients": 0,
        }

    result = compute_score(db, product.product_id, concerns)
    return {
        "product_id": product.product_id,
        "product_name": product.name,
        "score": result["score"],
        "concern_summary": build_concern_summary(profile),
        "positive_ingredients": result["positive_ingredients"],
        "caution_ingredients": result["caution_ingredients"],
        # 즉시 응답용 문구. explain() 이 EXAONE 문장으로 갈아치운다.
        "caution_note": fallback_text(result["caution_ingredients"], "주의가 필요한"),
        "total_ingredients": result["total_ingredients"],
    }


# ---------------------------------------------------------------------------
# 자연어 문구 생성 (Chroma + Ollama - 느림)
# ---------------------------------------------------------------------------

REASON_SYSTEM = (
    "너는 [사용자 프로필]과 [성분 함량 데이터]를 함께 고려해서 이 제품이 왜 이 사용자에게 "
    "맞는지 설명하는 어시스턴트다.\n"
    "규칙:\n"
    "- [성분 함량 데이터]에 있는 성분명만 언급하라. 거기 없는 성분은 언급조차 하지 마라.\n"
    "- [유사 사례 문서]가 주어지면 이는 이 사용자 프로필과 비슷한 다른 사례의 배경 맥락일 "
    "뿐, 이 제품에 대한 데이터가 아니다. 사례 속 제품명·성분명을 이 제품의 것처럼 말하지 "
    "마라. 왜 이런 피부 고민이 생기는지, 어떤 관리가 일반적으로 권장되는지 같은 맥락만 "
    "참고하라.\n"
    "- 제공된 문맥 밖의 내용은 절대 말하지 마라. 근거에 없는 효능·수치를 지어내지 마라.\n"
    "- '효과가 있다', '개선된다', '치료된다'처럼 단정하지 말고, "
    "'관련 근거 문서에서 진정·보습 등과 연관성이 높게 검색되었다'처럼 문서 근거 기반 "
    "표현만 사용하라.\n"
    "- 의학적 진단이나 처방은 하지 마라.\n"
    "- 존댓말로 2~3문장, 200자 이내로 요약해서 설명 문장만 출력하라(규칙·근거·문서 번호 언급 금지)."
)

CAUTION_SYSTEM = (
    "너는 주어진 [근거] 안의 문장만 바꿔 말해서 화장품 사용 주의 문구를 쓰는 어시스턴트다.\n"
    "규칙:\n"
    "- 제공된 문맥 밖의 내용은 절대 말하지 마라. 근거에 없는 부작용을 지어내지 마라.\n"
    "- [성분 목록]에 있는 성분명만 언급하라. 목록에 없는 성분은 언급조차 하지 마라.\n"
    "- '부작용이 있다'처럼 단정하지 말고, '관련 문서에서 자극 가능성이 언급되었다'처럼 "
    "문서 근거 기반 표현만 사용하고, 사용 전 패치 테스트를 권장하라.\n"
    "- 의학적 진단이나 처방은 하지 마라.\n"
    "- 존댓말로 1~2문장, 150자 이내로 요약해서 문구만 출력하라(규칙·근거·문서 번호 언급 금지)."
)


def _evidence_block(ingredients: list[dict]) -> str:
    return "\n".join(
        f"[성분: {i['name']}]\n{i.get('reason_full') or i.get('reason', '')}"
        for i in ingredients
    )


def search_context(profile: dict) -> list[str]:
    """비슷한 프로필의 사례 문서. Chroma·Ollama 중 하나만 없어도 빈 리스트."""
    embedding = llm.embed(profile_to_sentence(profile))
    if embedding is None:
        return []
    return vectorstore.search_qa(embedding, profile.get("concerns") or [], n_results=3)


def generate_reason_text(product_name: str, positive: list[dict],
                         profile: dict, extra_context: list[str]) -> str:
    if not positive:
        return "근거가 충분하지 않습니다."

    case_block = "\n\n".join(
        f"[사례 {i + 1}]\n{doc[:300]}" for i, doc in enumerate(extra_context or [])
    )
    prompt = (
        f"[제품]\n{product_name}\n\n"
        f"[사용자 프로필]\n{profile_to_sentence(profile)}\n\n"
        f"[성분 함량 데이터] (이 이름만 사용 가능)\n"
        f"{', '.join(i['name'] for i in positive)}\n\n"
        f"[근거]\n{_evidence_block(positive)}\n\n"
        + (f"[유사 사례 문서]\n{case_block}\n\n" if case_block else "")
        + "위 자료를 바탕으로 이 제품이 이 사용자 프로필에 왜 맞는지 한국어로 설명하라."
    )
    return llm.chat(REASON_SYSTEM, prompt, max_tokens=280) or fallback_text(
        positive, "도움이 되는"
    )


def generate_caution_text(product_name: str, caution: list[dict]) -> str:
    if not caution:
        return "특별히 주의할 성분은 발견되지 않았습니다."
    prompt = (
        f"[제품]\n{product_name}\n\n"
        f"[성분 목록] (이 이름만 사용 가능)\n"
        f"{', '.join(i['name'] for i in caution)}\n\n"
        f"[근거]\n{_evidence_block(caution)}\n\n"
        f"위 근거만 바탕으로 사용 시 주의할 점을 한국어로 설명하라."
    )
    return llm.chat(CAUTION_SYSTEM, prompt) or fallback_text(caution, "주의가 필요한")


# explain 은 두 단계로 쪼개 둔다. DB 조회는 수십 ms 인데 Chroma + LLM 은 수십
# 초라서, 한 함수 안에서 처리하면 세션(=커넥션 풀 자리)을 수십 초 동안 붙들게
# 된다. 동시 요청 몇 개만으로 풀이 고갈되어 `QueuePool limit ... timed out` 이
# 터진다. 그래서 라우터가 [1단계 -> 커넥션 반납 -> 2단계] 순서로 부를 수 있게
# 나눴다 (app/routes/analysis.py 참고).

def collect_explain_inputs(db: Session, product: Product, profile: dict) -> dict:
    """1단계 - DB만 본다. 빠르다.

    ORM 객체를 그대로 넘기지 않고 필요한 값만 순수 dict 로 뽑아낸다. 세션을
    닫은 뒤에 ORM 속성에 접근하면 lazy load 가 일어나 DetachedInstanceError 가
    나기 때문이다.
    """
    concerns = profile.get("concerns") or []
    result = compute_score(db, product.product_id, concerns) if concerns else {
        "positive_ingredients": [], "caution_ingredients": []
    }
    return {
        "product_id": product.product_id,
        "product_name": product.name,
        "positive": result["positive_ingredients"],
        "caution": result["caution_ingredients"],
    }


def generate_explanation(inputs: dict, profile: dict) -> dict:
    """2단계 - Chroma 검색 + LLM 생성. 수 초 걸린다. DB 를 쓰지 않는다."""
    product_name = inputs["product_name"]
    positive = inputs["positive"]
    caution = inputs["caution"]

    extra_context = search_context(profile) if positive else []

    return {
        "product_id": inputs["product_id"],
        "product_name": product_name,
        "reason_text": generate_reason_text(product_name, positive, profile, extra_context),
        "caution_text": generate_caution_text(product_name, caution),
        "extra_context": extra_context,
        "disclaimer": DISCLAIMER,
    }
