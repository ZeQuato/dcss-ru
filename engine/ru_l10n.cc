// SPDX-License-Identifier: GPL-2.0-or-later
#include "ru_l10n.h"

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <regex>
#include <set>
#include <sstream>
#include <unordered_map>

#include "ru_items.h"
#include "ru_text.h"

namespace ru
{
static const char* const FORMAT_LINE = "format 1";
static const size_t CACHE_LIMIT = 4096;

// Разделители склеенных сообщений, см. message_line::full_text() в 0.35.0.
static const char* const JOINERS[] = {
    "<lightgrey> </lightgrey>", "<lightgrey>; </lightgrey>",
};

struct Translator::Impl
{
    Catalog messages;
    Catalog uicat;
    NounTable nouns;
    ItemNamer items;
    std::vector<std::string> errors;
    std::string log_path;
    mutable std::set<std::string> logged;
    mutable std::unordered_map<std::string, std::string> cache;

    Impl() : messages(true), uicat(false), items(nouns) {}

    const Catalog& catalog(Domain d) const
    {
        return d == Domain::Message ? messages : uicat;
    }

    void miss(Domain d, const char* reason, const std::string& text) const
    {
        if (log_path.empty() || !has_ascii_letter(strip_tags(text))
            || has_cyrillic(text))
        {
            return;
        }
        const std::string line =
            std::string(d == Domain::Message ? "message" : "ui") + "\t"
            + reason + "\t" + escape(text);
        if (!logged.insert(line).second)
            return;
        std::ofstream out(log_path.c_str(), std::ios::app | std::ios::binary);
        out << line << "\n";
    }

    bool render(Domain d, const Template& t, const Captures& caps,
                std::string& out, int depth) const;
    bool lookup(Domain d, const std::string& text, std::string& out,
                bool& matched, int depth) const;
    bool sentence(Domain d, const std::string& text, std::string& out,
                  bool& matched, int depth) const;
    std::string fragment(Domain d, const std::string& text) const;
    std::string fragment_extended(Domain d, const std::string& text) const;
    template <typename F>
    std::string cached(char tag, const std::string& s, F f) const;
};

bool Translator::Impl::render(Domain d, const Template& t, const Captures& caps,
                              std::string& out, int depth) const
{
    out.clear();
    for (size_t i = 0; i < t.value.size(); ++i)
    {
        const Piece& p = t.value[i];
        if (p.capture < 0)
        {
            out += p.text;
            continue;
        }
        const std::string& cap = caps[p.capture];
        if (p.text.empty() || p.text == "raw")
        {
            out += cap;
            continue;
        }
        if (p.text == "tr")
        {
            std::string sub;
            bool matched = false;
            if (depth > 3 || !sentence(d, cap, sub, matched, depth + 1))
                return false;
            out += sub;
            continue;
        }
        const std::string plain = strip_tags(cap);
        if (p.text == "plur" && is_number(plain))
        {
            out += p.args[plural_index(std::strtoul(plain.c_str(), nullptr,
                                                    10))];
            continue;
        }

        // Сохраняем крайние или внутренние цветовые теги внутри {N}:
        // "<darkgrey>a ball python corpse<lightgrey>", "the <red>orc</red>",
        // "a <darkgrey>kobold</darkgrey> corpse", "2 <blue>potions</blue>".
        std::string lead, core, tail;
        peel_tags(cap, lead, core, tail);
        if (lead.empty())
        {
            size_t first_at = std::string::npos, first_len = 0;
            size_t last_at = std::string::npos, last_len = 0;
            for (size_t k = 0; k < core.size();)
            {
                if (const size_t tl = tag_length(core, k))
                {
                    if (first_at == std::string::npos)
                    {
                        first_at = k;
                        first_len = tl;
                    }
                    else
                    {
                        last_at = k;
                        last_len = tl;
                    }
                    k += tl;
                }
                else
                    ++k;
            }
            if (first_at != std::string::npos)
            {
                lead = core.substr(first_at, first_len);
                if (tail.empty() && last_at != std::string::npos)
                    tail = core.substr(last_at, last_len);
            }
        }
        NounPhrase np;
        if (!items.parse(core, np))
            return false;
        Case c;
        std::string word;
        if (parse_case(p.text, c))
        {
            word = np.form(c);
            if (word.empty())
                return false;
            out += lead + word + tail;
            continue;
        }
        if (p.text == "plur")
        {
            if (np.count < 0)
                return false;
            word = p.args[plural_index(np.count)];
        }
        else if (p.text == "verb")
        {
            const Gender g = np.agreement();
            if (g == Gender::Player)
                return false;
            word = p.args[g == Gender::Pl ? 1 : 0];
        }
        else if (!agree(np.agreement(), p.args, word))
            return false;
        out += word;
    }
    return true;
}

// Точный ключ, затем шаблоны. matched = шаблон подошёл, но не хватило формы.
bool Translator::Impl::lookup(Domain d, const std::string& text,
                              std::string& out, bool& matched, int depth) const
{
    const Catalog& cat = catalog(d);
    if (const Template* t = cat.find_exact(text))
        return render(d, *t, Captures(10), out, depth);
    return cat.match(text, [&](const Template& t, const Captures& caps)
    {
        matched = true;
        return render(d, t, caps, out, depth);
    });
}

// Одно предложение без крайних тегов и пробелов.
bool Translator::Impl::sentence(Domain d, const std::string& text,
                                std::string& out, bool& matched,
                                int depth) const
{
    bool ok = lookup(d, text, out, matched, depth);

    size_t body = text.size();
    while (body > 0 && text[body - 1] == '!')
        --body;
    const std::string bangs = text.substr(body);
    const std::string stem = text.substr(0, body);

    // Сила удара кодируется числом '!': ключ хранится с точкой или одним '!'.
    if (!ok && !bangs.empty()
        && lookup(d, stem + ".", out, matched, depth) && ends_with(out, "."))
    {
        out = out.substr(0, out.size() - 1) + bangs;
        ok = true;
    }
    if (!ok && bangs.size() > 1
        && lookup(d, stem + "!", out, matched, depth) && ends_with(out, "!"))
    {
        out = out.substr(0, out.size() - 1) + bangs;
        ok = true;
    }
    // Нет конечного знака: пробуем ключ с точкой.
    if (!ok && bangs.empty() && !text.empty()
        && std::string(".?:;,").find(text[text.size() - 1])
           == std::string::npos
        && lookup(d, text + ".", out, matched, depth) && ends_with(out, "."))
    {
        out.erase(out.size() - 1);
        ok = true;
    }
    // Вся строка это имя: списки предметов на полу, заголовки описаний.
    if (!ok)
    {
        const bool dot = ends_with(text, ".") && !ends_with(text, "..");
        NounPhrase np;
        if (items.parse(dot ? text.substr(0, text.size() - 1) : text, np)
            && np.noun.gender != Gender::Player)
        {
            out = np.form(Case::Nom);
            ok = !out.empty();
            if (dot)
                out += ".";
        }
    }
    if (ok && first_letter_upper(strip_tags(text)))
    {
        std::string lead, core, tail;
        peel_tags(out, lead, core, tail);
        out = lead + capitalise(core) + tail;
    }
    return ok;
}

// Фрагмент с тегами, пробелами по краям и, возможно, из нескольких фраз.
std::string Translator::Impl::fragment(Domain d, const std::string& text) const
{
    std::string lead, core, tail;
    peel_tags(text, lead, core, tail);
    size_t b = 0, e = core.size();
    while (b < e && core[b] == ' ')
        ++b;
    while (e > b && core[e - 1] == ' ')
        --e;
    lead += core.substr(0, b);
    tail = core.substr(e) + tail;
    core = core.substr(b, e - b);

    // Суффикс повтора " x2".
    if (d == Domain::Message)
    {
        const size_t at = core.rfind(" x");
        if (at != std::string::npos && at > 0 && is_number(core.substr(at + 2)))
        {
            tail = core.substr(at) + tail;
            core = core.substr(0, at);
        }
    }
    if (!has_ascii_letter(core))
        return text;

    std::string out;
    bool matched = false;
    if (sentence(d, core, out, matched, 0))
        return lead + out + tail;

    // "d - a green potion", "Space - Pick background first": клавишу не трогаем.
    const size_t dash = core.find(" - ");
    if (dash != std::string::npos && dash > 0
        && dash <= (d == Domain::Message ? 1u : 5u)
        && core.find(' ') == dash)
    {
        const std::string prefix = core.substr(0, dash + 3);
        const std::string rest = core.substr(dash + 3);
        const std::string tr = fragment(d, rest);
        return tr == rest ? text : lead + prefix + tr + tail;
    }

    // Несколько предложений подряд: переводим, только если известны все.
    std::vector<std::string> parts;
    size_t from = 0;
    for (size_t i = 1; i < core.size(); ++i)
        if (core[i] == ' ' && std::string(".!?").find(core[i - 1])
                              != std::string::npos)
        {
            parts.push_back(core.substr(from, i - from));
            from = i + 1;
        }
    parts.push_back(core.substr(from));
    bool all = parts.size() > 1;
    std::string joined;
    for (size_t i = 0; all && i < parts.size(); ++i)
    {
        std::string one;
        bool one_matched = false;
        all = sentence(d, parts[i], one, one_matched, 0);
        joined += (i ? " " : "") + one;
    }
    if (all)
        return lead + joined + tail;

    miss(d, matched ? "noform" : "nokey", core);
    return text;
}

// Подсказка повторного применения заклинания собирается из нескольких
// цветных фрагментов. Переводим только её экранное представление.
std::string Translator::Impl::fragment_extended(Domain d, const std::string& text) const
{
    if (d != Domain::Message)
        return fragment(d, text);
    std::string lead, core, tail;
    peel_tags(text, lead, core, tail);

    const std::string plain = strip_tags(core);
    if (starts_with(plain, "Casting: ") && ends_with(plain, "% risk of failure)"))
    {
        static const std::regex re("^Casting: (.+) \\(([^;]+); ([0-9]+)% risk of failure\\)$");
        std::smatch match;
        if (std::regex_match(plain, match, re))
        {
            const std::string name = match[1].str();
            const std::string severity = match[2].str();
            const std::string rate = match[3].str();
            std::string translated_name = name;
            bool matched = false;
            std::string translated;
            if (lookup(Domain::Ui, name, translated, matched, 0))
                translated_name = translated;
            else if (sentence(Domain::Message, name, translated, matched, 0))
                translated_name = translated;

            std::string translated_severity = severity;
            if (lookup(Domain::Message, severity, translated, matched, 0)
                || lookup(Domain::Ui, severity, translated, matched, 0))
                translated_severity = translated;

            // Сохраняем цветовую структуру обычного сообщения DCSS.
            const std::string prefix = "Casting: <white>" + name;
            if (starts_with(core, prefix))
            {
                const std::string rest = core.substr(prefix.size());
                const size_t open = rest.find('(');
                if (open != std::string::npos)
                {
                    return lead + "Заклинание: <white>" + translated_name
                        + rest.substr(0, open) + "(" + translated_severity
                        + "; риск срыва " + rate + "%)" + tail;
                }
            }
            // Для другой раскраски убираем только внутренние теги перевода.
            return lead + "Заклинание: " + translated_name + " ("
                + translated_severity + "; риск срыва " + rate + "%)" + tail;
        }
    }

    const bool back = starts_with(plain, "Welcome back, ");
    if ((back || starts_with(plain, "Welcome, ")) && ends_with(plain, "."))
    {
        const size_t begin = back ? 14 : 9;
        const std::string who = plain.substr(begin, plain.size() - begin - 1);
        size_t at = who.rfind(" the ");
        while (at != std::string::npos)
        {
            const std::string character = who.substr(at + 5);
            for (size_t space = character.find(' '); space != std::string::npos;
                 space = character.find(' ', space + 1))
            {
                std::string species, job;
                bool matched = false;
                if (lookup(Domain::Ui, character.substr(0, space), species, matched, 0)
                    && lookup(Domain::Ui, character.substr(space + 1), job, matched, 0))
                {
                    return lead + (back ? "С возвращением, " : "Добро пожаловать, ")
                        + who.substr(0, at) + ". " + species + ", класс: " + job + "."
                        + tail;
                }
            }
            if (at == 0)
                break;
            at = who.rfind(" the ", at - 1);
        }
    }
    return fragment(d, text);
}

template <typename F>
std::string Translator::Impl::cached(char tag, const std::string& s, F f) const
{
    const std::string key = tag + s;
    const auto it = cache.find(key);
    if (it != cache.end())
        return it->second;
    const std::string r = f();
    if (cache.size() >= CACHE_LIMIT)
        cache.clear();
    cache[key] = r;
    return r;
}

Translator::Translator() : m(new Impl) {}
Translator::~Translator() {}

const std::vector<std::string>& Translator::errors() const
{
    return m->errors;
}

void Translator::set_miss_log(const std::string& path)
{
    m->log_path = path;
}

bool Translator::load(const ReadFn& read)
{
    std::string index;
    if (!read("index.txt", index))
    {
        m->errors.push_back("index.txt not found");
        return false;
    }
    bool versioned = false;
    const std::vector<std::string> lines = split(index, '\n');
    for (size_t i = 0; i < lines.size(); ++i)
    {
        const std::string line = trim(lines[i]);
        if (line.empty() || line[0] == '#')
            continue;
        if (!versioned)
        {
            if (line != FORMAT_LINE)
            {
                m->errors.push_back("unsupported catalog format: " + line);
                return false;
            }
            versioned = true;
            continue;
        }
        const size_t sp = line.find(' ');
        const std::string kind = line.substr(0, sp);
        const std::string name = sp == std::string::npos
                                 ? "" : trim(line.substr(sp));
        std::string text;
        if (name.empty() || !read(name, text))
        {
            m->errors.push_back("cannot read: " + line);
            continue;
        }
        const std::vector<Entry> entries = parse_textdb(text);
        if (kind == "messages")
            m->messages.add(entries, &m->errors);
        else if (kind == "ui")
            m->uicat.add(entries, &m->errors);
        else if (kind == "nouns")
            m->nouns.add_nouns(entries, &m->errors);
        else if (kind == "adjectives")
            m->nouns.add_adjectives(entries, &m->errors);
        else if (kind == "suffixes")
            m->items.add_suffixes(entries);
        else if (kind == "notes")
            m->items.add_notes(entries);
        else
            m->errors.push_back("unknown catalog kind: " + kind);
    }
    m->cache.clear();
    return versioned;
}

bool Translator::load_dir(const std::string& dir)
{
    return load([&](const std::string& name, std::string& out)
    {
        std::ifstream in((dir + "/" + name).c_str(), std::ios::binary);
        if (!in)
            return false;
        std::ostringstream buf;
        buf << in.rdbuf();
        out = buf.str();
        return true;
    });
}

std::string Translator::message(const std::string& english) const
{
    return m->cached('m', english, [&]()
    {
        std::string out;
        size_t from = 0;
        while (from <= english.size())
        {
            size_t at = std::string::npos;
            std::string joiner;
            for (int j = 0; j < 2; ++j)
            {
                const size_t found = english.find(JOINERS[j], from);
                if (found < at)
                {
                    at = found;
                    joiner = JOINERS[j];
                }
            }
            if (at == std::string::npos)
            {
                out += m->fragment_extended(Domain::Message, english.substr(from));
                break;
            }
            out += m->fragment_extended(Domain::Message,
                               english.substr(from, at - from)) + joiner;
            from = at + joiner.size();
        }
        return out;
    });
}

std::string Translator::ui(const std::string& english) const
{
    return m->cached('u', english, [&]()
    {
        if (english.find('\n') == std::string::npos)
            return m->fragment(Domain::Ui, english);
        // Сначала весь текст целиком, затем построчно.
        std::string lead, core, tail, out;
        peel_tags(english, lead, core, tail);
        bool matched = false;
        if (m->lookup(Domain::Ui, core, out, matched, 0))
            return lead + out + tail;
        out.clear();
        const std::vector<std::string> lines = split(english, '\n');
        for (size_t i = 0; i < lines.size(); ++i)
            out += (i ? "\n" : "") + m->fragment(Domain::Ui, lines[i]);
        return out;
    });
}

std::string Translator::menu_entry(const std::string& english) const
{
    // " a - ", " a + ", " a # " после необязательных тегов.
    size_t at = 0;
    while (const size_t n = tag_length(english, at))
        at += n;
    if (at + 5 < english.size() && english[at] == ' '
        && english[at + 1] != ' ' && english[at + 2] == ' '
        && english[at + 4] == ' ')
    {
        return english.substr(0, at + 5) + ui(english.substr(at + 5));
    }
    return ui(english);
}

std::string Translator::caption(const std::string& english) const
{
    const std::string key = trim(english);
    std::string out;
    bool matched = false;
    if (!m->lookup(Domain::Ui, key, out, matched, 0))
    {
        m->miss(Domain::Ui, "nokey", key);
        return english;
    }
    const int want = text_width(english), got = text_width(out);
    if (got > want)
    {
        m->miss(Domain::Ui, "toowide", key);
        return english;
    }
    return out + std::string(want - got, ' ');
}

std::string Translator::noun(const std::string& english, Case c,
                             bool plural) const
{
    NounPhrase np;
    if (!m->items.parse(english, np))
        return "";
    np.plural = np.plural || plural;
    return np.form(c);
}

std::string Translator::item_name(const std::string& english) const
{
    const std::string r = noun(english, Case::Nom, false);
    return r.empty() ? english : r;
}

// ---------------------------------------------------------------------------

static bool g_active = false;

static Translator& _global()
{
    static Translator t;
    return t;
}

bool init_from_dir(const std::string& dir)
{
    if (const char* log = std::getenv("DCSS_RU_LOG"))
        _global().set_miss_log(log);
    return _global().load_dir(dir);
}

void set_active(bool on) { g_active = on; }
bool active() { return g_active; }

std::string translate_message(const std::string& s)
{
    return g_active ? _global().message(s) : s;
}

std::string translate_ui(const std::string& s)
{
    return g_active ? _global().ui(s) : s;
}

std::string translate_menu_entry(const std::string& s)
{
    return g_active ? _global().menu_entry(s) : s;
}

std::string translate_caption(const std::string& s)
{
    return g_active ? _global().caption(s) : s;
}

std::string translate_item_name(const std::string& s)
{
    return g_active ? _global().item_name(s) : s;
}

std::string noun_form(const std::string& s, Case c, bool plural)
{
    return _global().noun(s, c, plural);
}
}
