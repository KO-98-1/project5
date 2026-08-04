CATEGORIES = [
    {"category_id": 1, "name": "스킨"},
    {"category_id": 2, "name": "로션"},
    {"category_id": 3, "name": "선크림"},
    {"category_id": 4, "name": "폼클렌징"},
    {"category_id": 5, "name": "세럼"},
]

PRODUCTS = [
    {
        # 이름이 "세럼" 이므로 세럼 카테고리에 둔다. 예전에는 DB 에 세럼 카테고리가
        # 없어서 "스킨" 으로 뒀는데, 2026-08-04 에 세럼이 복원되어 바로잡았다.
        "product_id": "p_001", "name": "리페어 세럼", "brand": "브랜드B", "price": 28000,
        "category": "세럼", "sales_rank": 12,
        "ingredients": ["정제수", "우엉뿌리추출물", "나이아신아마이드", "판테놀", "다이프로필렌글라이콜", "향료"],
    },
    {
        "product_id": "p_002", "name": "모공타이트 토너", "brand": "브랜드A", "price": 19000,
        "category": "스킨", "sales_rank": 1,
        "ingredients": ["정제수", "서양톱풀오일", "알부민추출물"],
    },
    {
        "product_id": "p_003", "name": "촉촉진정 로션", "brand": "브랜드C", "price": 32000,
        "category": "로션", "sales_rank": 5,
        "ingredients": ["정제수", "판테놀", "병풀추출물"],
    },
    {
        "product_id": "p_004", "name": "비타민 브라이트닝 선크림", "brand": "브랜드D", "price": 15000,
        "category": "선크림", "sales_rank": 3,
        "ingredients": ["정제수", "나이아신아마이드", "아스코빌글루코사이드"],
    },
    # 아래 둘은 카테고리 5종이 모두 비지 않도록 채운 것이다. 서버가 꺼진 상태에서
    # 홈 화면의 버튼을 아무거나 눌러도 빈 목록이 나오지 않는다.
    {
        "product_id": "p_005", "name": "딥클린 폼클렌징", "brand": "브랜드A", "price": 12000,
        "category": "폼클렌징", "sales_rank": 7,
        "ingredients": ["정제수", "글리세린", "코카미도프로필베타인"],
    },
    {
        "product_id": "p_006", "name": "콜라겐 탄력 세럼", "brand": "브랜드E", "price": 41000,
        "category": "세럼", "sales_rank": 9,
        "ingredients": ["정제수", "아데노신", "히알루론산"],
    },
]

ANALYSIS = {
    "p_001": {
        "score": 91,
        "concern_summary": "지성 · 모공 · 미백 기준",
        "positive_ingredients": [
            {"name": "우엉뿌리추출물", "reason": "모공 관리에 도움", "evidence": "PMID:29061803"},
            {"name": "나이아신아마이드", "reason": "미백/톤 개선에 도움", "evidence": "DOI:10.3390/molecules26195746"},
        ],
        "caution_ingredients": [],
        "caution_note": "레티놀 함유 제품과 함께 사용 시 자극이 있을 수 있어요.",
    }
}

_SORT_KEYS = {
    "가격 높은순": lambda p: -p["price"],
    "가격 낮은순": lambda p: p["price"],
    "판매 많은순": lambda p: p["sales_rank"],
    "판매 적은순": lambda p: -p["sales_rank"],
}


def get_categories():
    return CATEGORIES


def get_products(category, sort):
    items = [p for p in PRODUCTS if category is None or p["category"] == category]
    items.sort(key=_SORT_KEYS.get(sort, _SORT_KEYS["가격 높은순"]))
    return items


def get_product(product_id):
    return next((p for p in PRODUCTS if p["product_id"] == product_id), None)


def get_analysis(product_id):
    return ANALYSIS.get(product_id, {
        "score": 0, "concern_summary": "", "positive_ingredients": [],
        "caution_ingredients": [], "caution_note": "",
    })


def get_favorites(favorite_ids):
    return [p for p in PRODUCTS if p["product_id"] in favorite_ids]
