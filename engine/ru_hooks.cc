// SPDX-License-Identifier: GPL-2.0-or-later
// Единственный файл движка, который видит заголовки crawl.
#include "AppHdr.h"

#include "ru_hooks.h"

#include <cstring>

#include "files.h"
#include "format.h"
#include "options.h"
#include "ru_l10n.h"

namespace ru
{
// Язык проверяется при каждом вызове: rc-файл читается уже после первых
// сообщений. Каталоги загружаются один раз при первой надобности.
static bool _ready()
{
    static bool tried = false, loaded = false;
    const bool wanted = Options.lang_name
                        && !strcmp(Options.lang_name, "ru");
    if (wanted && !tried)
    {
        tried = true;
        const string index = datafile_path("strings/ru/index.txt", false);
        if (!index.empty())
        {
            loaded = init_from_dir(
                index.substr(0, index.size() - strlen("/index.txt")));
        }
        if (!loaded)
            fprintf(stderr, "dcss-ru: catalogs not found, showing English\n");
    }
    set_active(wanted && loaded);
    return wanted && loaded;
}

string hook_message(const string& full_text, bool is_debug)
{
    if (is_debug || !_ready())
        return full_text;
    return translate_message(full_text);
}

formatted_string hook_ui(const formatted_string& text)
{
    if (!_ready())
        return text;
    const string english = text.to_colour_string();
    const string russian = translate_ui(english);
    // Без перевода отдаём исходный объект: разбор тегов туда и обратно
    // мог бы изменить операции форматирования.
    return russian == english ? text : formatted_string::parse_string(russian);
}

string hook_menu_entry(const string& text)
{
    return _ready() ? translate_menu_entry(text) : text;
}

bool hook_active()
{
    return _ready();
}

string hook_text(const string& text)
{
    return _ready() ? translate_ui(text) : text;
}

string hook_caption(const string& text)
{
    return _ready() ? translate_caption(text) : text;
}

int hook_command_key(int key)
{
    if (!_ready())
        return key;
    // Русская раскладка ЙЦУКЕН -> физические клавиши QWERTY.
    switch (key)
    {
    case 0x0439: return 'q'; case 0x0419: return 'Q'; // й Й
    case 0x0446: return 'w'; case 0x0426: return 'W'; // ц Ц
    case 0x0443: return 'e'; case 0x0423: return 'E'; // у У
    case 0x043A: return 'r'; case 0x041A: return 'R'; // к К
    case 0x0435: return 't'; case 0x0415: return 'T'; // е Е
    case 0x043D: return 'y'; case 0x041D: return 'Y'; // н Н
    case 0x0433: return 'u'; case 0x0413: return 'U'; // г Г
    case 0x0448: return 'i'; case 0x0428: return 'I'; // ш Ш
    case 0x0449: return 'o'; case 0x0429: return 'O'; // щ Щ
    case 0x0437: return 'p'; case 0x0417: return 'P'; // з З
    case 0x0445: return '['; case 0x0425: return '{'; // х Х
    case 0x044A: return ']'; case 0x042A: return '}'; // ъ Ъ
    case 0x0444: return 'a'; case 0x0424: return 'A'; // ф Ф
    case 0x044B: return 's'; case 0x042B: return 'S'; // ы Ы
    case 0x0432: return 'd'; case 0x0412: return 'D'; // в В
    case 0x0430: return 'f'; case 0x0410: return 'F'; // а А
    case 0x043F: return 'g'; case 0x041F: return 'G'; // п П
    case 0x0440: return 'h'; case 0x0420: return 'H'; // р Р
    case 0x043E: return 'j'; case 0x041E: return 'J'; // о О
    case 0x043B: return 'k'; case 0x041B: return 'K'; // л Л
    case 0x0434: return 'l'; case 0x0414: return 'L'; // д Д
    case 0x0436: return ';'; case 0x0416: return ':'; // ж Ж
    case 0x044D: return '\''; case 0x042D: return '"'; // э Э
    case 0x044F: return 'z'; case 0x042F: return 'Z'; // я Я
    case 0x0447: return 'x'; case 0x0427: return 'X'; // ч Ч
    case 0x0441: return 'c'; case 0x0421: return 'C'; // с С
    case 0x043C: return 'v'; case 0x041C: return 'V'; // м М
    case 0x0438: return 'b'; case 0x0418: return 'B'; // и И
    case 0x0442: return 'n'; case 0x0422: return 'N'; // т Т
    case 0x044C: return 'm'; case 0x042C: return 'M'; // ь Ь
    case 0x0431: return ','; case 0x0411: return '<'; // б Б
    case 0x044E: return '.'; case 0x042E: return '>'; // ю Ю
    case 0x0451: return '`'; case 0x0401: return '~'; // ё Ё
    default: return key;
    }
}
}
