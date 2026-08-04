def _empty_profile():
    return {
        "gender": None,
        "age_group": None,
        "skin_type": None,
        "concerns": [],
        "external_factors": [],
    }


class AppState:
    def __init__(self):
        self.logged_in = False
        self.token = None
        self.profile = _empty_profile()
        self.current_category = "스킨"
        self.current_sort = "가격 높은순"
        self.current_product_id = None
        self.favorite_ids = set()

    def login(self, token, profile):
        self.logged_in = True
        self.token = token
        self.profile.update(profile)

    def logout(self):
        self.logged_in = False
        self.token = None
        self.favorite_ids = set()
        # 이전 사용자의 피부 프로필을 남겨 두지 않는다. 다음 로그인 때 서버가
        # 전부 덮어쓰긴 하지만, 로그아웃 상태에서 남의 고민 항목이 화면에
        # 체크된 채로 남아 있을 이유가 없다.
        self.profile = _empty_profile()


state = AppState()
