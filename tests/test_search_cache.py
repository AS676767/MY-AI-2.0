"""Remembering recent searches, and not searching for plain sums.

Tavily's free plan is small (an "advanced" search costs 2 credits), so the
same question asked again shouldn't cost again.
"""
from unittest.mock import MagicMock

import pytest

import chat_logic
from chat_logic import (
    SEARCH_CACHE_MAX_ENTRIES,
    SEARCH_CACHE_SECONDS,
    is_plain_arithmetic,
    search_approved_websites,
    search_approved_with_images,
)

RESULT = {"results": [{"url": "https://www.nasa.gov/moon",
                       "content": "The Moon orbits Earth.", "score": 0.9}]}


def fake_tavily(result=RESULT):
    tavily = MagicMock()
    tavily.search.return_value = result
    return tavily


def test_the_same_question_is_searched_once():
    tavily = fake_tavily()
    first = search_approved_websites(tavily, "What is the Moon made of?")
    second = search_approved_websites(tavily, "what is the moon made of?  ")
    assert first == second
    assert first[0]["url"] == "https://www.nasa.gov/moon"
    tavily.search.assert_called_once()


def test_a_different_question_is_searched_again():
    tavily = fake_tavily()
    search_approved_websites(tavily, "What is the Moon made of?")
    search_approved_websites(tavily, "How far away is the Moon?")
    assert tavily.search.call_count == 2


def test_pictures_come_from_the_remembered_search_too():
    tavily = fake_tavily()
    search_approved_with_images(tavily, "What is the Moon made of?")
    matches, _ = search_approved_with_images(tavily, "What is the Moon made of?")
    assert matches
    tavily.search.assert_called_once()


def test_a_search_that_found_nothing_is_not_remembered():
    tavily = fake_tavily({"results": []})
    search_approved_websites(tavily, "What is the Moon made of?")
    search_approved_websites(tavily, "What is the Moon made of?")
    assert tavily.search.call_count == 2


def test_a_failed_search_is_not_remembered():
    tavily = MagicMock()
    tavily.search.side_effect = [RuntimeError("boom"), RESULT]
    assert search_approved_websites(tavily, "What is the Moon made of?") == []
    assert search_approved_websites(tavily, "What is the Moon made of?")
    assert tavily.search.call_count == 2


def test_a_remembered_search_expires(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(chat_logic.time, "monotonic", lambda: now[0])
    tavily = fake_tavily()
    search_approved_websites(tavily, "What is the Moon made of?")
    now[0] += SEARCH_CACHE_SECONDS - 1
    search_approved_websites(tavily, "What is the Moon made of?")
    assert tavily.search.call_count == 1
    now[0] += 2
    search_approved_websites(tavily, "What is the Moon made of?")
    assert tavily.search.call_count == 2


def test_only_a_limited_number_of_searches_is_remembered(monkeypatch):
    monkeypatch.setattr(chat_logic, "SEARCH_CACHE_MAX_ENTRIES", 3)
    tavily = fake_tavily()
    for number in range(5):
        search_approved_websites(tavily, f"Tell me about planet number {number}")
    assert len(chat_logic._search_cache) == 3
    assert SEARCH_CACHE_MAX_ENTRIES >= 50


def test_remembered_text_is_not_changed_by_one_student():
    tavily = fake_tavily()
    first = search_approved_websites(tavily, "What is the Moon made of?")
    first[0]["content"] = "changed"
    second = search_approved_websites(tavily, "What is the Moon made of?")
    assert second[0]["content"] == "The Moon orbits Earth."


@pytest.mark.parametrize("message", [
    "2+2", "12 x 7", "what is 15 * 4?", "What's 144 / 12", "15% of 80",
    "calculate (3 + 4) * 5", "10 - 3.5", "solve 3x + 2 = 11",
    "100 ÷ 4", "2^10",
])
def test_plain_sums_are_recognised(message):
    assert is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "what is 7 times 8", "12 plus 5", "20 divided by 4?", "what's 9 minus 3",
    "6 multiplied by  7", "calculate 3 plus 4 times 2", "(2 plus 3) times 4",
])
def test_sums_written_in_words_are_recognised(message):
    assert is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "how much is 100 divided by 4", "How much is 12 plus 5?",
    "15 plus 27 equals?", "7 x 8 equals", "what is 3 squared",
    "2 cubed", "what is 2 to the power of 5", "10 to the power of 3",
    "square root of 144", "what is the square root of 81?", "sqrt 49",
    "what is the square root of (4 + 5)", "15% of 80",
])
def test_everyday_ways_to_ask_a_sum_are_recognised(message):
    assert is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "25 percent of 200", "what is 10 percent of 50?", "What's 15 per cent of 80",
    "calculate 20 percent of (3 + 4)", "50percent of 8",
])
def test_percent_in_words_is_a_sum(message):
    assert is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "what is 25 percent", "25 percent of apples", "what is a percent of 200",
    "percent of 200", "what is 25 percent as a fraction",
    "why do 90 percent of people yawn",
])
def test_percent_words_in_real_questions_are_not_sums(message):
    assert not is_plain_arithmetic(message)


def test_a_percent_sum_in_words_is_not_searched():
    tavily = fake_tavily()
    assert search_approved_websites(tavily, "what is 25 percent of 200") == []
    tavily.search.assert_not_called()


@pytest.mark.parametrize("message", [
    "how much is a ticket to the zoo", "how much is 5", "square root",
    "square root of 2 and why is it irrational", "what is 5 squared meters",
    "what is 5 apples squared", "equals 5 plus 3", "sqrt",
    "what is a square root", "2 to the power of", "what is the power of 5",
])
def test_words_around_a_sum_make_it_a_real_question(message):
    assert not is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "what is 3 squared", "square root of 144", "15 plus 27 equals?",
    "how much is 100 divided by 4",
])
def test_these_sums_are_not_searched(message):
    tavily = fake_tavily()
    assert search_approved_websites(tavily, message) == []
    tavily.search.assert_not_called()


@pytest.mark.parametrize("message", [
    "what is 5 apples plus 3", "2 times table", "what is 5 times",
    "times 5", "plus", "how many times 8 goes into 64",
    "what is 2 plus 2 in binary",
])
def test_word_signs_in_real_questions_are_not_sums(message):
    assert not is_plain_arithmetic(message)


def test_a_sum_in_words_is_not_searched():
    tavily = fake_tavily()
    assert search_approved_websites(tavily, "what is 7 times 8") == []
    tavily.search.assert_not_called()


@pytest.mark.parametrize("message", [
    "what is the Moon", "5 apples", "2024", "what is 5", "why is 2+2=4?",
    "who won in 1998 - 2002?", "what is 5 apples plus 3", "", None,
    "What is the capital of France?", "history 1914-1918 summary",
])
def test_real_questions_are_not_plain_sums(message):
    assert not is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "1914-1918", "2020-2021", "what is 1939-1945?", "1939 \u2013 1945",
    "9/11", "what's 9/11", "12/25", "7/4/1776",
])
def test_years_and_dates_are_topics_not_sums(message):
    assert not is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "2000-1999", "2024-2000-5", "13/4", "100/4", "144/12", "10-3.5",
    "calculate 9/11", "solve 1914-1918", "12 / 4", "9/11 + 2",
])
def test_things_that_still_look_like_sums_stay_sums(message):
    # "calculate 9/11" and "solve 1914-1918" are asked as sums; a first number
    # above 12 can't be a month; a span that runs backwards is a subtraction.
    assert is_plain_arithmetic(message)


@pytest.mark.parametrize("message", ["1914-1918", "what is 9/11"])
def test_years_and_dates_are_searched(message):
    tavily = fake_tavily()
    assert search_approved_websites(tavily, message)
    tavily.search.assert_called_once()


@pytest.mark.parametrize("message", ["12 x 7", "what is 15 * 4?"])
def test_plain_sums_do_not_use_a_search(message):
    tavily = MagicMock()
    assert search_approved_websites(tavily, message) == []
    assert search_approved_with_images(tavily, message) == ([], [])
    tavily.search.assert_not_called()


@pytest.mark.parametrize("message", [
    "half of 50", "what is half of 50?", "what is a quarter of 80",
    "what's a third of 90", "a tenth of 250", "what is half of (10 + 6)",
    "double 45", "what is twice 7", "triple 12", "what is treble 4 plus 1",
    "what is 7 mod 3", "7 modulo 3", "what is 3 to the 4th power",
    "2 to the 10th power", "what's the remainder of 17 divided by 5",
    "remainder of 17 divided by 5",
])
def test_parts_multiples_remainders_and_powers_in_words_are_sums(message):
    assert is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "half of the class", "what is half of", "what is a half of an orange",
    "half of 50 apples", "a third of the world", "double trouble",
    "what does double 45 mean", "twice a day", "what is triple A",
    "3 mod", "mod 3", "what is a mod", "what is the mod of 3",
    "what is 3 to the 4th power of ten", "the remainder of the book",
    "what is a remainder", "what is the 4th power",
])
def test_those_words_in_real_questions_are_not_sums(message):
    assert not is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "what is half of 50", "double 45", "what is 7 mod 3",
    "what is 3 to the 4th power",
])
def test_these_worded_sums_are_not_searched(message):
    tavily = fake_tavily()
    assert search_approved_websites(tavily, message) == []
    tavily.search.assert_not_called()


@pytest.mark.parametrize("message", [
    "what is two plus two", "one plus one", "what is five times six",
    "twenty five times four", "what is twenty-five plus a hundred",
    "one hundred divided by four", "what is nine squared",
    "what is half of fifty", "what is the square root of sixteen",
    "what is ten thousand times two", "what is 7 times eight",
])
def test_sums_written_with_number_words_are_sums(message):
    assert is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "add 5 and 6", "what is add 5 to 6", "subtract 3 from 10",
    "multiply 6 by 7", "divide 20 by 4", "find 12 plus 30",
    "what is the sum of 12 and 30", "the sum of 1,200 and 30.5",
    "find the product of 6 and 7", "what is the quotient of 20 and 4",
    "the difference between 10 and 4", "what is the square of 9",
    "what is the cube of 3",
])
def test_sums_given_as_an_order_or_a_noun_are_sums(message):
    assert is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "what is one", "who is number one", "three little pigs",
    "two and a half men", "what is five", "one plus",
    "what is one of them plus two", "add salt to the soup", "add 5",
    "add 5 apples and 6 pears", "the sum of all angles in a triangle",
    "the sum of 5", "subtract", "multiply 6 by", "divide the cake by 4",
    "divide 20 by the number of kids", "what is the square of a number",
    "the square of the hypotenuse", "the difference between cats and dogs",
    "what is the difference between 10 and 4 in maths",
    "the product of photosynthesis", "what is twenty",
])
def test_number_words_and_sum_words_in_real_questions_are_not_sums(message):
    assert not is_plain_arithmetic(message)


@pytest.mark.parametrize("message", [
    "what is two plus two", "add 5 and 6", "what is the sum of 12 and 30",
])
def test_these_sums_in_words_are_not_searched(message):
    tavily = fake_tavily()
    assert search_approved_websites(tavily, message) == []
    assert search_approved_with_images(tavily, message) == ([], [])
    tavily.search.assert_not_called()
