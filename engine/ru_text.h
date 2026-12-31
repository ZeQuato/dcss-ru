// SPDX-License-Identifier: GPL-2.0-or-later
// Текстовые утилиты движка: UTF-8, теги цвета, числа. Без зависимостей от crawl.
#pragma once

#include <string>
#include <vector>

namespace ru
{
// Ширина строки в знакоместах (кодовые точки; тегов в строке быть не должно).
int text_width(const std::string& s);

std::string trim(const std::string& s);
std::string ascii_lower(const std::string& s);
std::vector<std::string> split(const std::string& s, char sep);
bool starts_with(const std::string& s, const std::string& prefix);
bool ends_with(const std::string& s, const std::string& suffix);
// Непустая строка только из цифр 0-9.
bool is_number(const std::string& s);
bool has_ascii_letter(const std::string& s);
// Есть ли буквы кириллического блока U+0400..U+04FF.
bool has_cyrillic(const std::string& s);

// Поднять регистр первой буквы (латиница и русский алфавит).
// Ведущие небуквенные символы пропускаются.
std::string capitalise(const std::string& s);
// true, если первая ASCII-буква строки заглавная.
bool first_letter_upper(const std::string& s);

// Экранирование \\ и \n в runtime-каталогах.
std::string escape(const std::string& s);
std::string unescape(const std::string& s);

// Длина тега crawl "<red>", "</red>", "<bg:blue>" в позиции pos, иначе 0.
// "<<" это экранированный символ '<', а не тег.
size_t tag_length(const std::string& s, size_t pos);
std::string strip_tags(const std::string& s);
// Отрезать ведущие и хвостовые теги; core остаётся между ними.
void peel_tags(const std::string& s, std::string& lead, std::string& core,
               std::string& tail);

// Индекс формы после числительного: 0 = one (1, 21), 1 = few (2-4, 22),
// 2 = many (0, 5-20, 11-14).
int plural_index(unsigned long n);
}
