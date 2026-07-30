class AppState:
    def __init__(self):
        self.logged_in = False
        self.token = None
        self.profile = {
            "gender": None,
            "age_group": None,
            "skin_type": None,
            "concerns": [],
            "external_factors": [],
        }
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


state = AppState()
