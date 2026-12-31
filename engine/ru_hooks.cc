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
}
