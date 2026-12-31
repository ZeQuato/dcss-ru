// SPDX-License-Identifier: GPL-2.0-or-later
#include "ru_items.h"

#include <cstdlib>

#include "ru_text.h"

namespace ru
{
static const int MAX_DEPTH = 4;

void ItemNamer::add_suffixes(const std::vector<Entry>& entries)
{
    for (size_t i = 0; i < entries.size(); ++i)
        m_suffixes[ascii_lower(entries[i].key)] = entries[i].value;
}

void ItemNamer::add_notes(const std::vector<Entry>& entries)
{
    for (size_t i = 0; i < entries.size(); ++i)
        m_notes[ascii_lower(entries[i].key)] = entries[i].value;
}

bool ItemNamer::parse(const std::string& english, NounPhrase& out) const
{
    return _parse(trim(strip_tags(english)), out, 0);
}

// Пометка без букв, например "(3/5)", копируется как есть.
static bool _neutral_note(const std::string& s)
{
    return !has_ascii_letter(s);
}

bool ItemNamer::_parse(const std::string& text, NounPhrase& out,
                       int depth) const
{
    if (text.empty() || depth > MAX_DEPTH)
        return false;

    // Надпись игрока {..} не переводится, пометки (..) идут через словарь.
    std::string body = text, tail;
    if (body[body.size() - 1] == '}')
    {
        const size_t at = body.rfind(" {");
        if (at == std::string::npos)
            return false;
        // TODO(team): фигурные скобки содержат и надпись игрока, и свойства
        // артефакта ("rF+ Str+3"). Решить, нужны ли русские сокращения.
        tail = body.substr(at);
        body = body.substr(0, at);
    }
    while (!body.empty() && body[body.size() - 1] == ')')
    {
        const size_t at = body.rfind(" (");
        if (at == std::string::npos)
            return false;
        const std::string note = body.substr(at + 1);
        const auto it = m_notes.find(ascii_lower(note));
        if (it != m_notes.end())
            tail = " " + it->second + tail;
        else if (_neutral_note(note))
            tail = " " + note + tail;
        else if (starts_with(ascii_lower(note), "(gained ") && note.size() > 9
                 && is_number(note.substr(8, note.size() - 9)))
            tail = " (получено " + note.substr(8, note.size() - 9) + ")" + tail;
        else
            return false;
        body = body.substr(0, at);
    }

    if (!_parse_core(body, out, depth))
        return false;
    out.suffix += tail;
    return true;
}

bool ItemNamer::_parse_core(const std::string& text, NounPhrase& out,
                            int depth) const
{
    // 1. Имя целиком. Раньше артиклей: "The Royal Jelly" может быть в словаре.
    bool plural = false;
    if (const Noun* n = m_nouns.find(text, plural))
    {
        out.noun = *n;
        out.plural = plural;
        return true;
    }

    // 2. Артикли и притяжательные местоимения.
    static const char* const articles[] = { "the ", "a ", "an " };
    const std::string low = ascii_lower(text);
    for (int i = 0; i < 3; ++i)
        if (starts_with(low, articles[i]))
            return _parse_core(text.substr(std::string(articles[i]).size()),
                               out, depth);

    // 3. Владелец: "the orc's arrow" = "стрела орка".
    size_t poss = low.find("'s "), skip = 3;
    if (poss == std::string::npos)
    {
        poss = low.find("s' ");
        skip = 3;
        if (poss != std::string::npos)
            ++poss, skip = 2;       // s остаётся частью имени владельца
    }
    if (poss != std::string::npos)
    {
        NounPhrase owner, thing;
        if (!_parse(text.substr(0, poss), owner, depth + 1)
            || !_parse(text.substr(poss + skip), thing, depth + 1))
        {
            return false;
        }
        const std::string gen = owner.form(Case::Gen);
        if (gen.empty() || owner.noun.gender == Gender::Player)
            return false;
        out = thing;
        out.suffix += " " + gen;
        return true;
    }

    // 4. Количество.
    const size_t space = text.find(' ');
    const std::string first = text.substr(0, space);
    if (space != std::string::npos && is_number(first) && out.count < 0
        && first.size() < 9)
    {
        out.count = std::atol(first.c_str());
        return _parse_core(text.substr(space + 1), out, depth);
    }

    // 5. Зачарование +N / -N уходит в конец: "длинный меч +2".
    if (space != std::string::npos && first.size() > 1
        && (first[0] == '+' || first[0] == '-') && is_number(first.substr(1)))
    {
        if (!_parse_core(text.substr(space + 1), out, depth))
            return false;
        out.suffix += " " + first;
        return true;
    }

    // 5b. Неопознанные свитки: "scroll labelled X" -> "свиток с надписью X".
    const size_t labelled = low.find(" labelled ");
    if (labelled != std::string::npos)
    {
        const std::string label = trim(text.substr(labelled + 10));
        if (!label.empty() && _parse_core(text.substr(0, labelled), out, depth))
        {
            out.suffix = " с надписью " + label + out.suffix;
            return true;
        }
    }

    // 6. "X of Y": известный хвост или существительное в родительном.
    const size_t of = low.find(" of ");
    if (of != std::string::npos)
    {
        const std::string what = text.substr(of + 4);
        std::string gen;
        const auto it = m_suffixes.find(ascii_lower(what));
        if (it != m_suffixes.end())
            gen = it->second;
        else
        {
            NounPhrase dep;
            if (!_parse(what, dep, depth + 1))
                return false;
            gen = dep.form(Case::Gen);
        }
        if (gen.empty() || !_parse_core(text.substr(0, of), out, depth))
            return false;
        out.suffix = " " + gen + out.suffix;
        return true;
    }

    // 7. Прилагательное: самое длинное совпадение слева, затем остаток.
    for (size_t at = text.rfind(' '); at != std::string::npos && at > 0;
         at = text.rfind(' ', at - 1))
    {
        const Adjective* a = m_nouns.find_adjective(text.substr(0, at));
        if (!a)
            continue;
        NounPhrase rest = out;
        if (!_parse_core(text.substr(at + 1), rest, depth))
            continue;
        rest.adjectives.insert(rest.adjectives.begin(), *a);
        out = rest;
        return true;
    }

    // 8. Трупы и скелеты: "a ball python corpse" -> "труп королевского питона".
    static const struct { const char* suf; const char* base; bool pl; } body_parts[] = {
        { " corpse", "corpse", false },
        { " corpses", "corpse", true },
        { " skeleton", "skeleton", false },
        { " skeletons", "skeleton", true },
    };
    for (int i = 0; i < 4; ++i)
    {
        const std::string suf(body_parts[i].suf);
        if (ends_with(low, suf) && text.size() > suf.size())
        {
            bool dummy_pl = false;
            const Noun* base = m_nouns.find(body_parts[i].base, dummy_pl);
            NounPhrase mon;
            if (base && _parse(text.substr(0, text.size() - suf.size()),
                               mon, depth + 1)
                && mon.noun.gender != Gender::Player)
            {
                const std::string gen = mon.form(Case::Gen);
                if (!gen.empty())
                {
                    out.noun = *base;
                    out.plural = body_parts[i].pl;
                    out.suffix = " " + gen + out.suffix;
                    return true;
                }
            }
        }
    }

    // TODO(team): производные монстры ("orc zombie", "spectral orc"), трупы,
    // руны, именованные артефакты и числа словами ("two scrolls").
    return false;
}
}
