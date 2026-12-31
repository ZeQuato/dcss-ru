// SPDX-License-Identifier: GPL-2.0-or-later
// Публичный API движка перевода. Не зависит от заголовков crawl.
//
// Общий контракт: при отсутствии перевода, шаблона или нужной формы функция
// возвращает исходную английскую строку байт в байт. Исключений нет.
#pragma once

#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "ru_grammar.h"

namespace ru
{
enum class Domain { Message, Ui };

// Прочитать файл каталога по имени относительно dat/strings/ru/.
typedef std::function<bool(const std::string& name, std::string& out)> ReadFn;

class Translator
{
public:
    Translator();
    ~Translator();

    // Читает index.txt и перечисленные в нём файлы. false, если индекса нет
    // или версия формата неизвестна. Ошибки отдельных записей не фатальны.
    bool load(const ReadFn& read);
    bool load_dir(const std::string& dir);
    const std::vector<std::string>& errors() const;

    // Лог непереведённых строк; пустой путь выключает.
    void set_miss_log(const std::string& path);

    // Строка окна сообщений в том виде, в каком её отдаёт
    // message_line::full_text(): теги, склейка, " xN".
    std::string message(const std::string& english) const;
    // Любой текст интерфейса, в том числе многострочный.
    std::string ui(const std::string& english) const;
    // Пункт меню вида " a - текст": префикс с клавишей не меняется.
    std::string menu_entry(const std::string& english) const;
    // Подпись фиксированной ширины: ровно столько же знакомест, что у
    // оригинала. Если перевод шире, возвращается английский.
    std::string caption(const std::string& english) const;
    // Имя предмета или монстра в падеже; пустая строка, если не разобрано.
    std::string noun(const std::string& english, Case c, bool plural) const;
    std::string item_name(const std::string& english) const;

private:
    Translator(const Translator&);
    Translator& operator=(const Translator&);
    struct Impl;
    std::unique_ptr<Impl> m;
};

// Глобальный экземпляр для хуков.
bool init_from_dir(const std::string& dir);
void set_active(bool on);
bool active();
std::string translate_message(const std::string& english);
std::string translate_ui(const std::string& english);
std::string translate_menu_entry(const std::string& english);
std::string translate_caption(const std::string& english);
std::string translate_item_name(const std::string& english);
std::string noun_form(const std::string& english, Case c, bool plural);
}
