// SPDX-License-Identifier: GPL-2.0-or-later
#include "ru_grammar.h"

#include "ru_text.h"

namespace ru
{
bool parse_case(const std::string& name, Case& out)
{
    static const char* const names[] = { "nom", "gen", "dat", "acc", "ins",
                                         "loc" };
    for (int i = 0; i < 6; ++i)
        if (name == names[i])
        {
            out = static_cast<Case>(i);
            return true;
        }
    return false;
}

bool agree(Gender g, const std::vector<std::string>& forms, std::string& out)
{
    if (g == Gender::Player || forms.size() != 4)
        return false;
    out = forms[static_cast<int>(g)];
    return true;
}

Gender NounPhrase::agreement() const
{
    if (noun.gender == Gender::Player || noun.gender == Gender::Pl)
        return noun.gender;
    if (count >= 0)
        return plural_index(count) == 0 ? noun.gender : Gender::Pl;
    return plural ? Gender::Pl : noun.gender;
}

std::string NounPhrase::form(Case c) const
{
    const bool direct = c == Case::Nom || c == Case::Acc;
    bool pl = plural || noun.gender == Gender::Pl;
    Case noun_case = c;
    Case adj_case = c;
    bool adj_pl = pl;

    if (count >= 0)
    {
        const int idx = plural_index(count);
        pl = adj_pl = idx != 0 || noun.gender == Gender::Pl;
        if (idx != 0 && direct)
        {
            // 3 свитка, 5 свитков; одушевлённые: "вижу 3 орков".
            adj_case = noun_case = Case::Gen;
            const bool animate_few = c == Case::Acc && noun.animate
                                     && count < 5;
            pl = idx == 2 || animate_few || noun.gender == Gender::Pl;
        }
    }

    const std::string& word = noun.forms[(pl ? 6 : 0)
                                         + static_cast<int>(noun_case)];
    if (word.empty())
        return "";

    std::string out;
    if (count >= 0)
        out = std::to_string(count) + " ";
    const int row = adj_pl ? 3 : static_cast<int>(noun.gender);
    if (!adjectives.empty() && noun.gender == Gender::Player)
        return "";
    for (size_t i = 0; i < adjectives.size(); ++i)
    {
        const std::array<std::string, 6>& f = adjectives[i].forms[row];
        std::string a = f[static_cast<int>(adj_case)];
        if (a == "*")
            a = f[static_cast<int>(noun.animate ? Case::Gen : Case::Nom)];
        if (a.empty())
            return "";
        out += a + " ";
    }
    return out + word + suffix;
}

static bool _parse_gender(const std::string& s, Gender& g)
{
    if (s == "m") g = Gender::M;
    else if (s == "f") g = Gender::F;
    else if (s == "n") g = Gender::N;
    else if (s == "pl") g = Gender::Pl;
    else if (s == "you") g = Gender::Player;
    else return false;
    return true;
}

static bool _six(const std::string& line, std::vector<std::string>& out)
{
    out = split(trim(line), '|');
    for (size_t i = 0; i < out.size(); ++i)
        if (out[i] == "-")
            out[i].clear();
    return out.size() == 6;
}

void NounTable::add_nouns(const std::vector<Entry>& entries,
                          std::vector<std::string>* errors)
{
    for (size_t i = 0; i < entries.size(); ++i)
    {
        const std::vector<std::string> lines = split(entries[i].value, '\n');
        const std::vector<std::string> head = split(trim(lines[0]), ' ');
        std::vector<std::string> sg, pl;
        Noun n;
        if (lines.size() < 3 || head.size() != 2
            || !_parse_gender(head[0], n.gender)
            || (head[1] != "anim" && head[1] != "inan")
            || !_six(lines[1], sg) || !_six(lines[2], pl))
        {
            if (errors)
                errors->push_back(entries[i].key + ": bad noun record");
            continue;
        }
        n.animate = head[1] == "anim";
        for (int k = 0; k < 6; ++k)
        {
            n.forms[k] = sg[k];
            n.forms[k + 6] = pl[k];
        }
        n.lemma = sg[0].empty() ? pl[0] : sg[0];
        const std::string key = ascii_lower(entries[i].key);
        m_nouns[key] = n;
        for (size_t l = 3; l < lines.size(); ++l)
            if (starts_with(lines[l], "plural: "))
                m_plurals[ascii_lower(trim(lines[l].substr(8)))] = key;
    }
}

void NounTable::add_adjectives(const std::vector<Entry>& entries,
                               std::vector<std::string>* errors)
{
    for (size_t i = 0; i < entries.size(); ++i)
    {
        const std::vector<std::string> lines = split(entries[i].value, '\n');
        Adjective a;
        bool ok = lines.size() == 4;
        for (int g = 0; ok && g < 4; ++g)
        {
            std::vector<std::string> six;
            ok = _six(lines[g], six);
            for (int k = 0; ok && k < 6; ++k)
                a.forms[g][k] = six[k];
        }
        if (ok)
            m_adjectives[ascii_lower(entries[i].key)] = a;
        else if (errors)
            errors->push_back(entries[i].key + ": bad adjective record");
    }
}

const Noun* NounTable::find(const std::string& english, bool& plural) const
{
    const std::string key = ascii_lower(trim(english));
    auto it = m_nouns.find(key);
    plural = false;
    if (it == m_nouns.end())
    {
        const auto p = m_plurals.find(key);
        if (p == m_plurals.end())
            return nullptr;
        plural = true;
        it = m_nouns.find(p->second);
    }
    return &it->second;
}

const Adjective* NounTable::find_adjective(const std::string& english) const
{
    const auto it = m_adjectives.find(ascii_lower(trim(english)));
    return it == m_adjectives.end() ? nullptr : &it->second;
}
}
