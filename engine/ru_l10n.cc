// SPDX-License-Identifier: GPL-2.0-or-later
#include "ru_l10n.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <regex>
#include <set>
#include <sstream>
#include <unordered_map>

#include "ru_items.h"
#include "ru_text.h"
#include "ru_newgame.h"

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
    bool god_fragment(const std::string& text, std::string& result) const;
    bool newgame_fragment(const std::string& text, std::string& result) const;
    std::string fragment_extended(Domain d, const std::string& text) const;
    std::string decline_leading_english_name(const std::string& text) const;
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
            std::string lead, core, tail, sub;
            peel_tags(cap, lead, core, tail);
            bool matched = false;
            if (depth > 3
                || (!sentence(d, core, sub, matched, depth + 1)
                    && (d == Domain::Ui
                        || !sentence(Domain::Ui, core, sub, matched, depth + 1))))
                return false;
            out += lead + sub + tail;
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
        {
            // Имя уже по-русски (титул уника из montitle): оставляем как есть.
            if (has_cyrillic(core))
            {
                out += lead + core + tail;
                continue;
            }
            return false;
        }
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
    if (d == Domain::Ui && has_ascii_letter(text))
    {
        std::string lead, core, tail, translated;
        peel_tags(text, lead, core, tail);
        const std::string trimmed = trim(core);
        if ((starts_with(trimmed, "Welcome") || starts_with(trimmed, "You are ")
             || starts_with(trimmed, "Tab - ")
             || starts_with(trimmed, "What is your name today?")
             || starts_with(trimmed, "[tab]<")
             || starts_with(trimmed, "[ctrl-p]<")
             || trimmed.find(", a level ") != std::string::npos)
            && newgame_fragment(trimmed, translated))
        {
            const size_t begin = core.find(trimmed);
            return lead + core.substr(0, begin) + translated
                   + core.substr(begin + trimmed.size()) + tail;
        }
    }
    if (d == Domain::Ui && has_ascii_letter(text))
    {
        std::string lead, core, tail, translated;
        peel_tags(text, lead, core, tail);
        const std::string trimmed = trim(core);
        bool maybe = false;
        static const char* const markers[] = {
            " it when ", " forbids you from ", " wrath ", " powers are ",
            " abandonment", " towards you", " forgive your sins",
            " remembers your sins"
        };
        for (const char* marker : markers)
            if (trimmed.find(marker) != std::string::npos)
                maybe = true;
        if (maybe && god_fragment(trimmed, translated))
        {
            const size_t begin = core.find(trimmed);
            const size_t end = begin + trimmed.size();
            return lead + core.substr(0, begin) + translated + core.substr(end) + tail;
        }
    }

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
    if (text.find('<') != std::string::npos)
    {
        const std::string plain = trim(strip_tags(text));
        if (!plain.empty() && plain != core && sentence(d, plain, out, matched, 0))
            return out;
    }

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

namespace
{
struct GodName { const char* en; const char* ru; };
const GodName GOD_NAMES[] = {
    {"Ashenzari", "Ашензари"},
    {"Beogh", "Беог"},
    {"Cheibriados", "Хейбриадос"},
    {"Dithmenos", "Дитменос"},
    {"Elyvilon", "Эливилон"},
    {"Fedhas", "Федхас"},
    {"Gozag", "Гозаг"},
    {"Hepliaklqana", "Хеплиаклкана"},
    {"Ignis", "Игнис"},
    {"Jiyva", "Джайва"},
    {"Kikubaaqudgha", "Кикубаакудха"},
    {"Lugonu", "Лугону"},
    {"Makhleb", "Махлеб"},
    {"Nemelex Xobeh", "Немелекс Ксобех"},
    {"Okawaru", "Окавару"},
    {"Qazlal", "Казлал"},
    {"Ru", "Ру"},
    {"Sif Muna", "Сиф Муна"},
    {"The Shining One", "Сияющий"},
    {"Trog", "Трог"},
    {"Uskayaw", "Ускаяв"},
    {"Vehumet", "Вехумет"},
    {"Wu Jian", "У Цзянь"},
    {"Xom", "Ксом"},
    {"Yredelemnul", "Иределемнул"},
    {"Zin", "Зин"}
};

const char* const GOD_CONDUCTS[] = {
    "you hurt your foes; however, effects that cause damage over time do not interest Uskayaw",
    "you kill living or demonic beings while their torch is lit",
    "you kill holy or unique beings while their torch is lit",
    "hastening yourself or using unnaturally quick items",
    "you explore the world outside of the Slime Pits",
    "using magical staves or other wizardly items",
    "mutating or transforming yourself or others",
    "you kill wizards and other users of magic",
    "you kill the priests of other religions",
    "you encounter other hostile creatures",
    "you attack non-hostile holy beings",
    "you kill unclean or chaotic beings",
    "you banish creatures to the Abyss",
    "you kill non-hostile holy beings",
    "you bind yourself with curses",
    "you destroy nonliving beings",
    "you kill non-sluggish things",
    "you make personal sacrifices",
    "using chaotic magic or items",
    "casting or memorising spells",
    "you attack non-hostile orcs",
    "you attack neutral beings",
    "you attack your followers",
    "you kill challenging foes",
    "using evil magic or items",
    "using holy magic or items",
    "you destroy the undead",
    "you kill living beings",
    "you explore the world",
    "training magic skills",
    "you kill holy beings",
    "you kill evil beings",
    "you kill the undead",
    "you attack allies",
    "you collect gold",
    "you donate money",
    "you kill demons"
};

}

// Составные описания правил богов на экране религии.
bool Translator::Impl::god_fragment(const std::string& text, std::string& result) const
{
    for (const GodName& g : GOD_NAMES)
    {
        const std::string en = g.en;
        if (!starts_with(text, en) || text.size() <= en.size()
            || (text[en.size()] != ' ' && text[en.size()] != '\''))
            continue;

        const std::string ru = g.ru;
        std::string rest = text.substr(en.size());
        bool possessive = false;
        if (starts_with(rest, "'s "))
        {
            rest = rest.substr(2);
            possessive = true;
        }
        else if (starts_with(rest, "' "))
        {
            rest = rest.substr(1);
            possessive = true;
        }

        const auto exact_ui = [&](const std::string& key, std::string& out)
        {
            bool matched = false;
            return lookup(Domain::Ui, key, out, matched, 0);
        };

        struct Conduct { const char* marker; const char* prefix; bool prohib; };
        static const Conduct conducts[] = {
            {" likes it when ", " одобряет, когда ", false},
            {" especially likes it when ", " особенно одобряет, когда ", false},
            {" dislikes it when ", " не одобряет, когда ", false},
            {" strongly dislikes it when ", " крайне не одобряет, когда ", false},
            {" forbids you from ", " запрещает ", true},
        };
        if (!possessive)
        {
            for (const Conduct& c : conducts)
            {
                if (!starts_with(rest, c.marker))
                    continue;
                std::string remaining = rest.substr(strlen(c.marker));
                std::string out = ru + c.prefix;
                for (;;)
                {
                    std::string found;
                    for (const char* key : GOD_CONDUCTS)
                    {
                        const std::string k = key;
                        if (!starts_with(remaining, k))
                            continue;
                        const std::string after = remaining.substr(k.size());
                        if (starts_with(after, ".") || starts_with(after, ", ")
                            || starts_with(after, " and ") || starts_with(after, " or "))
                        {
                            found = k;
                            break;
                        }
                    }
                    std::string tr;
                    if (found.empty() || !exact_ui(found, tr))
                        return false;
                    out += tr;
                    remaining.erase(0, found.size());
                    if (remaining == ".")
                    {
                        result = out + ".";
                        return true;
                    }
                    const std::string next = ". " + en + " especially likes it when ";
                    if (starts_with(remaining, next))
                    {
                        out += ". " + ru + " особенно одобряет, когда ";
                        remaining.erase(0, next.size());
                        continue;
                    }
                    bool separated = false;
                    const char* const separators[] = {", ", " and ", " or "};
                    const char* const replacements[] = {", ", " и ", " или "};
                    for (int i = 0; i < 3; ++i)
                    {
                        if (starts_with(remaining, separators[i]))
                        {
                            out += replacements[i];
                            remaining.erase(0, strlen(separators[i]));
                            separated = true;
                            break;
                        }
                    }
                    if (!separated)
                        return false;
                }
            }
        }

        const auto god_list = [&](const std::string& list, std::string& out)
        {
            out.clear();
            size_t pos = 0;
            while (pos < list.size())
            {
                const GodName* found = nullptr;
                for (const GodName& n : GOD_NAMES)
                {
                    const std::string name = n.en;
                    if (list.compare(pos, name.size(), name) == 0
                        && (pos + name.size() == list.size() || list[pos + name.size()] == ','
                            || list[pos + name.size()] == ' '))
                    {
                        found = &n;
                        break;
                    }
                }
                if (!found)
                    return false;
                out += found->ru;
                pos += strlen(found->en);
                if (pos == list.size())
                    return true;
                const std::string tail = list.substr(pos);
                if (starts_with(tail, ", "))
                {
                    out += ", ";
                    pos += 2;
                }
                else if (starts_with(tail, " and "))
                {
                    out += " и ";
                    pos += 5;
                }
                else
                    return false;
            }
            return false;
        };

        if (possessive)
        {
            if (rest == " wrath lasts for a relatively long duration.")
            {
                result = ru + ": гнев длится относительно долго.";
                return true;
            }
            if (rest == " wrath lasts for a relatively short duration.")
            {
                result = ru + ": гнев длится относительно недолго.";
                return true;
            }
            if (rest == " wrath is upon you!")
            {
                result = "На тебя обрушился гнев божества " + ru + "!";
                return true;
            }
            if (rest == " wrath is beginning to fade.")
            {
                result = "Гнев божества " + ru + " начинает ослабевать.";
                return true;
            }
            if (rest == " wrath will not burn much longer.")
            {
                result = "Гнев божества " + ru + " уже скоро угаснет.";
                return true;
            }
            if (rest == " powers are not affected by the Invocations skill.")
            {
                result = ru + ": силы не зависят от навыка «Воззвание».";
                return true;
            }
            const std::string based = " powers are based on ";
            const std::string instead = " instead of Invocations skill.";
            if (starts_with(rest, based) && ends_with(rest, instead))
            {
                const std::string skill = rest.substr(based.size(),
                    rest.size() - based.size() - instead.size());
                std::string tr;
                if (exact_ui(skill, tr))
                {
                    result = ru + ": силы зависят от навыка «" + tr
                             + "», а не от навыка «Воззвание».";
                    return true;
                }
            }
            return false;
        }

        struct Simple { const char* en; const char* ru; };
        static const Simple simple[] = {
            {" does not appreciate abandonment, and will call down fearful punishments on disloyal followers!",
             " не прощает отступничества и обрушит страшные кары на неверных последователей!"},
            {" is ambivalent towards you.", ": отношение к тебе неоднозначное."},
            {" is almost ready to forgive your sins.", " уже почти не гневается: прощение близко."},
            {" well remembers your sins.", " хорошо помнит твои грехи."},
            {" is neutral towards you.", ": нейтральное отношение к тебе."},
        };
        for (const Simple& s : simple)
        {
            if (rest == s.en)
            {
                result = ru + s.ru;
                return true;
            }
        }

        const std::string evil = " forgives followers for abandonment; however, those who later take up the worship of an evil god will be punished. (";
        const std::string chaos = " forgives followers for abandonment; however, those who later take up the worship of an evil or chaotic god will be scourged. (";
        if (starts_with(rest, evil) && ends_with(rest, " are evil gods.)"))
        {
            const std::string end = " are evil gods.)";
            const std::string list = rest.substr(evil.size(), rest.size()-evil.size()-end.size());
            std::string translated;
            if (god_list(list, translated))
            {
                result = ru + " прощает отступничество, но накажет тех, кто затем начнёт поклоняться злому богу. (Злые боги: "
                         + translated + ".)";
                return true;
            }
        }
        if (starts_with(rest, chaos) && ends_with(rest, " are chaotic.)"))
        {
            const std::string body = rest.substr(chaos.size(), rest.size()-chaos.size()-strlen(" are chaotic.)"));
            const size_t split_at = body.find(" are evil, and ");
            if (split_at != std::string::npos)
            {
                std::string a, b;
                if (god_list(body.substr(0, split_at), a)
                    && god_list(body.substr(split_at + strlen(" are evil, and ")), b))
                {
                    result = ru + " прощает отступничество, но покарает тех, кто затем начнёт поклоняться злому или хаотическому богу. (Злые боги: "
                             + a + ". Хаотические боги: " + b + ".)";
                    return true;
                }
            }
        }
        return false;
    }
    return false;
}

// Приветствия, предыдущие комбинации и ввод имени при создании персонажа.
bool Translator::Impl::newgame_fragment(const std::string& text,
                                        std::string& result) const
{
    auto lookup = [&](const NewgameTerm& t) -> std::string
    {
        std::string out;
        const Template* e = uicat.find_exact(t.en);
        if (e && render(Domain::Ui, *e, Captures(10), out, 0) && !out.empty())
            return out;
        return t.ru;
    };

    if (text == "Welcome.<yellow> Please select your species."
        || text == "Welcome. Please select your species.")
    {
        result = "Добро пожаловать."
                 + std::string(text.find('<') == std::string::npos ? "" : "<yellow>")
                 + " Выбери вид.";
        return true;
    }
    if (text == "Welcome.<yellow> Please select your background."
        || text == "Welcome. Please select your background.")
    {
        result = "Добро пожаловать."
                 + std::string(text.find('<') == std::string::npos ? "" : "<yellow>")
                 + " Выбери класс.";
        return true;
    }
    if (text == "Welcome.")
    {
        result = "Добро пожаловать.";
        return true;
    }
    if (starts_with(text, "Welcome, "))
    {
        struct Suffix { const char* en; const char* ru; };
        static const Suffix suffixes[] = {
            {".<yellow> Please select your species.", ".<yellow> Выбери вид."},
            {".<yellow> Please select your background.", ".<yellow> Выбери класс."},
            {". Please select your species.", ". Выбери вид."},
            {". Please select your background.", ". Выбери класс."},
            {".", "."},
        };
        for (const Suffix& suf : suffixes)
        {
            const std::string end = suf.en;
            if (!ends_with(text, end) || text.size() <= 9 + end.size())
                continue;
            const std::string who = text.substr(9, text.size() - 9 - end.size());
            // Не захватываем другие многотаговые строки.
            if (who.find('<') != std::string::npos)
                continue;
            std::string translated;
            NewgameChar c;
            if (ng_named(who, translated, lookup, false))
            {
                // Имя игрока уже сохранено.
            }
            else if (starts_with(who, "unnamed ")
                     && ng_parse(who.substr(8), c, lookup, true))
            {
                const std::string first = c.species.empty() ? c.job : c.species;
                translated = std::string(c.gender == 'f' ? "безымянная " : "безымянный ")
                             + ng_lower_first(first);
                if (!c.species.empty() && !c.job.empty())
                    translated += ", класс: " + c.job;
            }
            else
                translated = who;
            result = "Добро пожаловать, " + translated + suf.ru;
            return true;
        }
        return false;
    }

    if (starts_with(text, "You are a ") || starts_with(text, "You are an "))
    {
        const size_t begin = starts_with(text, "You are an ") ? 11 : 10;
        if (ends_with(text, ".") && text.size() > begin + 1)
        {
            NewgameChar c;
            if (ng_parse(text.substr(begin, text.size() - begin - 1), c, lookup, false))
            {
                result = "Твой персонаж: " + ng_lower_first(c.species)
                         + ", класс: " + c.job + ".";
                return true;
            }
        }
        return false;
    }

    if (starts_with(text, "Tab - "))
    {
        const std::string rest = text.substr(6);
        std::string out;
        if (ng_previous(rest, out, lookup))
        {
            result = "Tab - " + out;
            return true;
        }
        if (rest == "Random")
        {
            result = "Tab - Случайное оружие";
            return true;
        }
        if (rest == "Recommended")
        {
            result = "Tab - Рекомендуемое оружие";
            return true;
        }
        return false;
    }

    if (starts_with(text, "What is your name today? "))
    {
        // Введённое имя не переводим, даже если оно совпадает со словом словаря.
        result = "Как тебя зовут сегодня? " + text.substr(25);
        return true;
    }

    // Игра записывает закрывающие теги как фактический цвет, например
    // "[tab]<lightgrey> ...": цвет зависит от консоли или графики.
    const bool tab = starts_with(text, "[tab]<");
    const bool ctrl = starts_with(text, "[ctrl-p]<");
    if (((tab && !starts_with(text, "[tab]</white> ")) || ctrl))
    {
        const size_t open = text.find('<');
        const size_t n = tag_length(text, open);
        if (n && open + n < text.size() && text[open + n] == ' ')
        {
            std::string rest = text.substr(open + n + 1);
            const std::string head = text.substr(0, open + n + 1);
            if (ctrl)
            {
                const std::string base = "view rc file information and log";
                if (starts_with(rest, base))
                {
                    std::string suffix = rest.substr(base.size());
                    if (suffix.empty()
                        || suffix == " (<red>Errors during initialization!</red>)")
                    {
                        if (!suffix.empty())
                            suffix = " (<red>Ошибки при запуске!</red>)";
                        result = head + "показать сведения о файле настроек и журнал"
                                 + suffix;
                        return true;
                    }
                }
                return false;
            }
            const std::string original = "[tab]</white> " + rest;
            if (newgame_fragment(original, result) && starts_with(result, "[tab]"))
            {
                result = head + result.substr(std::string("[tab]</white> ").size());
                return true;
            }
            return false;
        }
    }

    if (starts_with(text, "[tab]</white> "))
    {
        const std::string rest = text.substr(14);
        for (int i = 0; i < 2; ++i)
        {
            const std::string prefix = i == 0 ? "quick-start last combo: "
                                              : "quick-load last game: ";
            if (!starts_with(rest, prefix))
                continue;
            const std::string who = rest.substr(prefix.size());
            std::string out;
            if (ng_named(who, out, lookup, true) || ng_previous(who, out, lookup))
            {
                result = std::string("[tab]</white> ")
                         + (i == 0 ? "начать с прежней комбинацией: "
                                   : "загрузить последнюю игру: ") + out;
                return true;
            }
        }
        return false;
    }

    // Сохранённая игра: "Ivan, a level 3 Deep Elf Hedge Wizard of Trog".
    const size_t level = text.find(", a level ");
    if (level != std::string::npos && text.find('<') == std::string::npos)
    {
        const size_t begin = level + 10;
        const size_t space = text.find(' ', begin);
        if (space != std::string::npos
            && is_number(text.substr(begin, space - begin)))
        {
            std::string character = text.substr(space + 1);
            std::string god;
            const size_t of = character.find(" of ");
            if (of != std::string::npos)
            {
                god = character.substr(of + 4);
                character = character.substr(0, of);
            }
            NewgameChar c;
            if (ng_parse(character, c, lookup, false))
            {
                std::string player = text.substr(0, level);
                static const char* const modes[][2] = {
                    {"[Seeded] ", "[Сид] "},
                    {"[Tutorial] ", "[Обучение] "},
                    {"[Arena] ", "[Арена] "},
                    {"[Dungeon Sprint] ", "[Спринт] "},
                    {"[Dungeon Descent] ", "[Спуск] "},
                };
                for (const auto& mode : modes)
                    if (starts_with(player, mode[0]))
                    {
                        player = mode[1] + player.substr(strlen(mode[0]));
                        break;
                    }
                result = player + ", ур. " + text.substr(begin, space - begin)
                         + ": " + ng_lower_first(c.species) + ", класс: " + c.job;
                if (!god.empty())
                {
                    std::string tr = god;
                    for (const GodName& g : GOD_NAMES)
                        if (god == g.en || starts_with(god, std::string(g.en) + " "))
                        {
                            tr = g.ru;
                            break;
                        }
                    result += ", бог: " + tr;
                }
                return true;
            }
        }
    }
    return false;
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


// Реплика из русской базы: английское имя монстра в начале, дальше русский текст.
// Склоняем самое длинное начало, которое словарь узнаёт как имя.
std::string Translator::Impl::decline_leading_english_name(const std::string& text) const
{
    if (!has_cyrillic(text) || !has_ascii_letter(text))
        return text;
    size_t best = std::string::npos;
    std::string best_ru;
    for (size_t i = 1; i < text.size(); ++i)
    {
        if (text[i] != ' ')
            continue;
        const std::string prefix = text.substr(0, i);
        if (has_cyrillic(prefix) || !has_ascii_letter(prefix))
            continue;
        const std::string rest = text.substr(i);
        if (!has_cyrillic(rest))
            continue;
        NounPhrase np;
        if (!items.parse(prefix, np) || np.noun.gender == Gender::Player)
            continue;
        std::string form = np.form(Case::Nom);
        if (form.empty())
            continue;
        if (first_letter_upper(strip_tags(prefix)))
            form = capitalise(form);
        best = i;
        best_ru = form;
    }
    if (best == std::string::npos)
        return text;
    return best_ru + text.substr(best);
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
        return m->decline_leading_english_name(out);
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
