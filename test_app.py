import pytest
from app import validate_book_data, get_size_category

def test_validate_book_data_valid():
    validate_book_data("Дюна", "Фрэнк Герберт", "Фантастика", 700, 5)

def test_validate_book_data_invalid_rating():
    with pytest.raises(ValueError):
        validate_book_data("Дюна", "Фрэнк Герберт", "Фантастика", 700, 6)

def test_get_size_category():
    assert get_size_category(150) == "Короткая"
    assert get_size_category(300) == "Средняя"
    assert get_size_category(600) == "Длинная"