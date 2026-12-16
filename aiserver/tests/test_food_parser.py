from food_parser import find_allergens, find_expiry_date


class TestFindAllergens:
    def test_finds_allergens_in_order_without_duplicates(self):
        texts = ['원재료: 밀가루, 우유, 대두', '우유, 땅콩 함유']
        assert find_allergens(texts) == ['우유', '대두', '밀', '땅콩']

    def test_single_letter_allergens_need_a_separate_word(self):
        assert find_allergens(['메밀']) == ['메밀']        # '밀' 아님
        assert find_allergens(['밀, 대두']) == ['대두', '밀']
        assert find_allergens(['(밀:미국산)']) == ['밀']
        assert find_allergens(['게']) == ['게']
        assert find_allergens(['게맛살']) == []           # 게가 안 들어간 가공품 이름
        assert find_allergens(['밀봉']) == []

    def test_common_words_for_wheat_and_crab(self):
        assert find_allergens(['밀가루(미국산)']) == ['밀']
        assert find_allergens(['소맥분']) == ['밀']
        assert find_allergens(['대게살']) == ['게']
        assert find_allergens(['꽃게, 새우']) == ['게', '새우']
        assert find_allergens(['잣']) == ['잣']

    def test_synonyms_map_to_registration_names(self):
        assert find_allergens(['계란']) == ['난류']
        assert find_allergens(['달걀']) == ['난류']
        assert find_allergens(['소고기']) == ['쇠고기']
        assert find_allergens(['아황산나트륨']) == ['아황산류']

    def test_shellfish_also_adds_shellfish_group(self):
        assert find_allergens(['굴소스']) == ['굴', '조개류']
        assert find_allergens(['홍합, 전복']) == ['전복', '조개류', '홍합']

    def test_empty_input(self):
        assert find_allergens([]) == []
        assert find_allergens(['', None]) == []


class TestFindExpiryDate:
    def test_full_year(self):
        assert find_expiry_date(['2024.05.12']) == '2024년05월12일'
        assert find_expiry_date(['2024-5-1까지']) == '2024년05월01일'

    def test_two_digit_year_is_read_as_yy_mm_dd(self):
        assert find_expiry_date(['24.05.12']) == '2024년05월12일'

    def test_two_digit_falls_back_to_dd_mm_yy_when_invalid(self):
        # 2024년 2월 30일은 없으므로 일.월.연(30년 2월 24일)으로 다시 해석
        assert find_expiry_date(['24.02.30']) == '2030년02월24일'

    def test_four_digit_year_at_end(self):
        assert find_expiry_date(['05.12.2024']) == '2024년05월12일'
        assert find_expiry_date(['25.12.2024']) == '2024년12월25일'

    def test_picks_latest_date(self):
        texts = ['제조일 2024.01.02', '유통기한 2024.06.30']
        assert find_expiry_date(texts) == '2024년06월30일'

    def test_ignores_impossible_dates_and_other_numbers(self):
        assert find_expiry_date(['2024.13.40']) == '0'
        assert find_expiry_date(['02-123-4567']) == '0'
        assert find_expiry_date(['내용량 500g']) == '0'
        assert find_expiry_date([]) == '0'
