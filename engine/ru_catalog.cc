// SPDX-License-Identifier: GPL-2.0-or-later
#include "ru_catalog.h"

#include <algorithm>

#include "ru_text.h"

namespace ru
{
static const int MAX_CAPTURES = 10;
static const int MAX_ATTEMPTS = 256;    // защита от взрыва перебора

std::vector<Entry> parse_textdb(const std::string& text)
{
    std::vector<Entry> out;
    std::vector<std::string> lines = split(text, '\n');
    bool in_entry = false, have_key = false;
    std::string key, value;

    const auto flush = [&]()
    {
        if (have_key)
        {
            const size_t b = value.find_first_not_of('\n');
            const size_t e = value.find_last_not_of('\n');
            Entry entry;
            entry.key = unescape(key);
            entry.value = b == std::string::npos
                ? "" : unescape(value.substr(b, e - b + 1));
            out.push_back(entry);
        }
        have_key = false;
        key.clear();
        value.clear();
    };

    for (size_t i = 0; i < lines.size(); ++i)
    {
        std::string line = lines[i];
        if (!line.empty() && line[line.size() - 1] == '\r')
            line.erase(line.size() - 1);
        if (!line.empty() && line[0] == '#')
            continue;
        if (starts_with(line, "%%%%"))
        {
            flush();
            in_entry = true;
        }
        else if (!in_entry)
            continue;
        else if (!have_key)
        {
            if (!line.empty())
            {
                key = line;
                have_key = true;
            }
        }
        else
            value += line + "\n";
    }
    flush();
    return out;
}

bool parse_template(const std::string& s, std::vector<Piece>& out,
                    std::string* error)
{
    out.clear();
    std::string lit;
    const auto fail = [&](const char* why)
    {
        if (error)
            *error = why;
        return false;
    };
    const auto push_lit = [&]()
    {
        if (lit.empty())
            return;
        Piece p;
        p.capture = -1;
        p.text = lit;
        out.push_back(p);
        lit.clear();
    };

    for (size_t i = 0; i < s.size(); ++i)
    {
        const char c = s[i];
        if ((c == '{' || c == '}') && i + 1 < s.size() && s[i + 1] == c)
        {
            lit += c;
            ++i;
        }
        else if (c == '}')
            return fail("unbalanced }");
        else if (c == '{')
        {
            const size_t end = s.find('}', i);
            if (end == std::string::npos)
                return fail("unbalanced {");
            const std::string body = s.substr(i + 1, end - i - 1);
            const size_t colon = body.find(':');
            const std::string index = body.substr(0, colon);
            if (index.size() != 1 || !is_number(index))
                return fail("capture must be {0}..{9}");
            push_lit();
            Piece p;
            p.capture = index[0] - '0';
            if (colon != std::string::npos)
            {
                const std::string rest = body.substr(colon + 1);
                const size_t colon2 = rest.find(':');
                p.text = rest.substr(0, colon2);
                if (colon2 != std::string::npos)
                    p.args = split(rest.substr(colon2 + 1), '|');
            }
            out.push_back(p);
            i = end;
        }
        else
            lit += c;
    }
    push_lit();
    return true;
}

Catalog::Catalog(bool first_ci) : m_first_ci(first_ci) {}

std::string Catalog::_norm(const std::string& s) const
{
    if (!m_first_ci || s.empty())
        return s;
    return ascii_lower(s.substr(0, 1)) + s.substr(1);
}

// Известен ли модификатор и верно ли число форм.
static bool _check_value(const std::vector<Piece>& value,
                         const std::vector<Piece>& pattern, std::string* error)
{
    for (size_t i = 0; i < value.size(); ++i)
    {
        const Piece& p = value[i];
        if (p.capture < 0)
            continue;
        bool known = false;
        for (size_t j = 0; j < pattern.size(); ++j)
            known = known || pattern[j].capture == p.capture;
        if (!known)
        {
            *error = "value uses a capture missing in key";
            return false;
        }
        size_t want;
        if (p.text.empty() || p.text == "raw" || p.text == "tr"
            || p.text == "nom" || p.text == "gen" || p.text == "dat"
            || p.text == "acc" || p.text == "ins" || p.text == "loc")
        {
            want = 0;
        }
        else if (p.text == "past" || p.text == "adj")
            want = 4;
        else if (p.text == "plur")
            want = 3;
        else if (p.text == "verb")
            want = 2;
        else
        {
            *error = "unknown modifier '" + p.text + "'";
            return false;
        }
        if (p.args.size() != want)
        {
            *error = "wrong number of forms for '" + p.text + "'";
            return false;
        }
    }
    return true;
}

void Catalog::add(const std::vector<Entry>& entries,
                  std::vector<std::string>* errors)
{
    for (size_t i = 0; i < entries.size(); ++i)
    {
        const Entry& e = entries[i];
        if (e.value.empty())
            continue;   // пустой перевод = нет перевода
        Template t;
        t.key = e.key;
        t.literal_length = 0;
        std::string error;
        bool ok = parse_template(e.key, t.pattern, &error)
                  && parse_template(e.value, t.value, &error)
                  && _check_value(t.value, t.pattern, &error);
        bool has_capture = false;
        for (size_t j = 0; ok && j < t.pattern.size(); ++j)
        {
            Piece& p = t.pattern[j];
            if (p.capture >= 0)
            {
                has_capture = true;
                if (!p.text.empty() && p.text != "num")
                {
                    error = "key capture allows only {N} or {N:num}";
                    ok = false;
                }
                if (j && t.pattern[j - 1].capture >= 0)
                {
                    error = "adjacent captures in key";
                    ok = false;
                }
                continue;
            }
            if (j == 0)
                p.text = _norm(p.text);
            t.literal_length += p.text.size();
            if (p.text.size() > t.longest_literal.size())
                t.longest_literal = p.text;
        }
        if (ok && has_capture && t.literal_length == 0)
        {
            error = "key has no literal text";
            ok = false;
        }
        if (!ok)
        {
            if (errors)
                errors->push_back(e.key + ": " + error);
            continue;
        }
        if (has_capture)
            m_templates.push_back(t);
        else
            m_exact[t.pattern.empty() ? "" : t.pattern[0].text] = t;
    }
    std::stable_sort(m_templates.begin(), m_templates.end(),
        [](const Template& a, const Template& b)
        {
            if (a.literal_length != b.literal_length)
                return a.literal_length > b.literal_length;
            if (a.pattern.size() != b.pattern.size())
                return a.pattern.size() < b.pattern.size();
            return a.key < b.key;
        });
}

const Template* Catalog::find_exact(const std::string& text) const
{
    const auto it = m_exact.find(_norm(text));
    return it == m_exact.end() ? nullptr : &it->second;
}

struct Matcher
{
    const Template& t;
    const std::string& text;
    const MatchFn& fn;
    Captures caps;
    std::vector<bool> set;
    int attempts;

    Matcher(const Template& _t, const std::string& _text, const MatchFn& _fn)
        : t(_t), text(_text), fn(_fn), caps(MAX_CAPTURES),
          set(MAX_CAPTURES, false), attempts(0)
    {
    }

    bool run(size_t i, size_t pos)
    {
        if (i == t.pattern.size())
            return pos == text.size() && ++attempts <= MAX_ATTEMPTS
                   && fn(t, caps);
        const Piece& p = t.pattern[i];
        if (p.capture < 0)
        {
            return text.compare(pos, p.text.size(), p.text) == 0
                   && run(i + 1, pos + p.text.size());
        }

        const bool was_set = set[p.capture];
        const std::string old = caps[p.capture];
        const auto take = [&](size_t end)
        {
            const std::string got = text.substr(pos, end - pos);
            if (got.empty() || (p.text == "num" && !is_number(got))
                || (was_set && got != old))
            {
                return false;
            }
            caps[p.capture] = got;
            set[p.capture] = true;
            if (run(i + 1, end))
                return true;
            caps[p.capture] = old;
            set[p.capture] = was_set;
            return false;
        };

        if (i + 1 == t.pattern.size())
            return take(text.size());
        const std::string& next = t.pattern[i + 1].text;
        for (size_t at = text.find(next, pos + 1);
             at != std::string::npos && attempts <= MAX_ATTEMPTS;
             at = text.find(next, at + 1))
        {
            if (take(at))
                return true;
        }
        return false;
    }
};

bool Catalog::match(const std::string& text, const MatchFn& fn) const
{
    const std::string norm = _norm(text);
    for (size_t i = 0; i < m_templates.size(); ++i)
    {
        const Template& t = m_templates[i];
        // Если шаблон начинается с захвата, регистр первой буквы сохраняем.
        const std::string& subject = t.pattern[0].capture < 0 ? norm : text;
        if (subject.size() <= t.literal_length
            || subject.find(t.longest_literal) == std::string::npos)
        {
            continue;
        }
        Matcher m(t, subject, fn);
        if (m.run(0, 0))
            return true;
    }
    return false;
}
}
