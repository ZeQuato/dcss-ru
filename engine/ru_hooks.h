// SPDX-License-Identifier: GPL-2.0-or-later
// Граница между crawl и движком. Патчи вызывают только эти функции.
// Все функции возвращают вход без изменений, если язык не русский,
// каталоги не найдены или перевода нет.
#pragma once

#include <string>

class formatted_string;

namespace ru
{
// Строка буфера сообщений (message_line::full_text()) перед показом.
// is_debug: каналы MSGCH_ERROR и MSGCH_DIAGNOSTICS не переводятся.
// ASSUMPTION: дамп (morgue) и crash-отчёт остаются английскими, их читают
// сторонние инструменты и разработчики upstream.
std::string hook_message(const std::string& full_text, bool is_debug);

// Текст виджета ui::Text.
formatted_string hook_ui(const formatted_string& text);

// Результат MenuEntry::get_text(), только для показа и поиска.
std::string hook_menu_entry(const std::string& text);

// Включён ли русский перевод.
bool hook_active();

// Обычная строка интерфейса без тегов, например имя оружия в панели.
std::string hook_text(const std::string& text);

// Подпись фиксированной ширины (панель статуса).
std::string hook_caption(const std::string& text);

// Перевод кириллической клавиши (ЙЦУКЕН -> QWERTY) для команд и меню.
int hook_command_key(int key);
}
