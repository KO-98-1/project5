"""GUI 없이 클라이언트-서버 통합 경로를 검증한다.

    .venv/bin/python -m glue.smoke_test
    .venv/bin/python -m glue.smoke_test --login test01 --password ****

Qt 를 띄우지 않으므로 디스플레이 없는 환경(SSH 등)에서도 돌린다.

예전 버전은 MySQL 을 직접 조회해 검증했다. 지금은 클라이언트가 실제로 쓰는
경로(core/api_client.py -> HTTP -> FastAPI)만 확인한다 - 그게 앱이 도는 방식이니
여기서 통과하면 화면에서도 돈다.

로그인 정보를 주면 인증이 필요한 구간(점수·즐겨찾기·LLM 설명)까지 확인한다.
안 주면 그 구간은 건너뛴다.
"""
if __package__ in (None, ""):
    import os
    import sys as _sys

    _sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import glue  # noqa: F401

    __package__ = "glue"

from . import paths  # noqa: F401

import argparse

from core import api_client

from core.categories import CATEGORIES as HOME_CATEGORIES  # 홈 화면과 같은 목록을 쓴다
SORT_OPTIONS = ["가격 높은순", "가격 낮은순", "판매 많은순", "판매 적은순"]

FAILED = []
SKIPPED = []


def check(label, condition, detail=""):
    mark = "O" if condition else "X"
    print(f"  {mark} {label}" + (f"  ({detail})" if detail else ""))
    if not condition:
        FAILED.append(label)


def skip(label, why):
    print(f"  - {label}  ({why})")
    SKIPPED.append(label)


def main():
    parser = argparse.ArgumentParser(description="클라이언트-서버 통합 스모크 테스트")
    parser.add_argument("--login", help="로그인 아이디(또는 이메일)")
    parser.add_argument("--password", help="비밀번호")
    args = parser.parse_args()

    print(f"서버: {api_client.BASE_URL}\n")

    print("[1] 서버 상태")
    health = api_client.server_health()
    check("서버 응답", bool(health))
    if not health:
        print("\n서버가 꺼져 있습니다. 먼저 띄우세요:")
        print("  cd skinmatch-backend && python main.py")
        return 1
    check("MySQL 연결", bool((health.get("database") or {}).get("ok")),
          (health.get("database") or {}).get("target", ""))
    # Chroma·Ollama 는 없어도 정상 동작이므로 실패로 세지 않는다.
    for key, label in (("chroma", "Chroma"), ("ollama", "Ollama")):
        info = health.get(key) or {}
        state = "연결됨" if info.get("ok") else "없음 (기능 축소로 동작)"
        print(f"  · {label}: {state}  ({info.get('target', '')})")
    if (health.get("auth") or {}).get("jwt_secret_configured") is False:
        print("  · JWT_SECRET 미설정 - 서버 재시작 시 로그인이 풀립니다 (.env 에 고정 권장)")

    print("\n[2] 카테고리")
    categories = api_client.get_categories()
    names = [c["name"] for c in categories]
    check("카테고리 있음", bool(categories), f"{len(categories)}개")
    check(f"홈 화면 {len(HOME_CATEGORIES)}종과 표기 일치",
          set(names) <= set(HOME_CATEGORIES), f"서버={names}")

    print("\n[3] 제품 목록 (화면이 보내는 한글 파라미터 그대로)")
    total_seen = 0
    for name in HOME_CATEGORIES:
        products = api_client.get_products(name, SORT_OPTIONS[0])
        total_seen += len(products)
        check(f"'{name}' 제품 있음", bool(products), f"{len(products)}개")
    check("제품을 하나라도 받음", total_seen > 0, f"총 {total_seen}개")

    print("\n[4] 정렬")
    for sort in SORT_OPTIONS:
        products = api_client.get_products("스킨", sort)
        prices = [p["price"] for p in products]
        sales = [p["sales_count"] for p in products] if products and "sales_count" in products[0] else []
        if sort == "가격 높은순":
            check(sort, prices == sorted(prices, reverse=True), str(prices[:4]))
        elif sort == "가격 낮은순":
            check(sort, prices == sorted(prices), str(prices[:4]))
        elif sales and sort == "판매 많은순":
            check(sort, sales == sorted(sales, reverse=True), str(sales[:4]))
        elif sales and sort == "판매 적은순":
            check(sort, sales == sorted(sales), str(sales[:4]))
        else:
            skip(sort, "sales_count 미포함 응답")

    print("\n[5] 제품 상세 (화면이 읽는 키)")
    sample_products = api_client.get_products("스킨", SORT_OPTIONS[0])
    if not sample_products:
        skip("상세 조회", "제품이 없어 확인 불가")
        product_id = None
    else:
        product_id = sample_products[0]["product_id"]
        detail = api_client.get_product_detail(product_id)
        check("상세 응답", bool(detail), str(product_id))
        if detail:
            for key in ("name", "brand", "price", "ingredients"):
                check(f"'{key}' 존재", key in detail)
            check("ingredients 가 문자열 리스트",
                  isinstance(detail.get("ingredients"), list)
                  and all(isinstance(i, str) for i in detail["ingredients"]),
                  f"{len(detail.get('ingredients') or [])}종")

    print("\n[6] 인증 필요 구간")
    if not (args.login and args.password):
        skip("로그인", "--login/--password 를 주면 확인합니다")
        skip("매칭 점수", "로그인 필요")
        skip("LLM 설명", "로그인 필요")
    else:
        result = api_client.login(args.login, args.password)
        check("로그인 성공", bool(result.get("success")), result.get("error", ""))
        token = result.get("access_token")

        if not token:
            skip("매칭 점수", "토큰 없음")
            skip("LLM 설명", "토큰 없음")
        elif product_id is None:
            # 이걸 걸러 내지 않으면 /api/products/None/analysis 로 요청이 나가고,
            # 404 폴백 dict 에 필수 키가 다 들어 있어서 통과로 찍힌다.
            skip("매칭 점수", "확인할 제품이 없음")
            skip("LLM 설명", "확인할 제품이 없음")
        else:
            profile = result.get("profile") or {}
            print(f"     프로필: {profile.get('skin_type')} / 고민 {profile.get('concerns')}")

            analysis = api_client.get_analysis(product_id, token=token)
            # available=False 면 서버가 준 결과가 아니라 클라이언트가 만든 폴백이다
            # (core/api_client._unavailable_analysis). 폴백에도 필수 키가 전부
            # 있어서, 이 확인이 없으면 401/404 가 '전부 통과' 로 보고됐다.
            if analysis.get("available") is False:
                check("매칭 점수 조회", False, analysis.get("caution_note", ""))
                skip("LLM 설명", "점수 조회 실패")
            else:
                required = {"score", "concern_summary", "positive_ingredients",
                            "caution_ingredients", "caution_note"}
                check("화면이 읽는 키 전부 존재", required <= set(analysis), str(sorted(analysis)))
                check("score 가 0~100", 0 <= analysis.get("score", -1) <= 100,
                      str(analysis.get("score")))
                print(f"     {product_id}: {analysis.get('score')}점, "
                      f"긍정 {len(analysis.get('positive_ingredients', []))}종, "
                      f"주의 {len(analysis.get('caution_ingredients', []))}종")
                if not profile.get("concerns"):
                    print("     (피부 고민이 비어 있어 점수가 0으로 나옵니다 - 내 정보에서 저장하세요)")

                print("\n     LLM 설명 요청 중… 수 초 걸립니다")
                explanation = api_client.get_explanation(product_id, token=token)
                check("설명 응답", bool(explanation))
                if explanation:
                    check("reason_text 채워짐", bool(explanation.get("reason_text")))
                    check("disclaimer 포함", bool(explanation.get("disclaimer")))
                    print(f"     이유: {(explanation.get('reason_text') or '')[:70]}…")

    print()
    if FAILED:
        print(f"{len(FAILED)}개 실패: {', '.join(FAILED)}")
    else:
        note = f" (건너뜀 {len(SKIPPED)}항목)" if SKIPPED else ""
        print(f"모두 통과{note}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
