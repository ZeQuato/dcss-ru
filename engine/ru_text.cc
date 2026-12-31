// SPDX-License-Identifier: GPL-2.0-or-later
#include "ru_text.h"

namespace ru
{
static bool _upper(char c) { return c >= 'A' && c <= 'Z'; }
static bool _lower(char c) { return c >= 'a' && c <= 'z'; }
static bool _space(char c)
{
    return c == ' ' || c == '\t' || c == '\n' || c == '\r';
}

int text_width(const std::string& s)
{
    int n = 0;
    for (size_t i = 0; i < s.size(); ++i)
        if ((static_cast<unsigned char>(s[i]) & 0xC0) != 0x80)
            ++n;
    return n;
}

std::string trim(const std::string& s)
{
    size_t b = 0, e = s.size();
    while (b < e && _space(s[b]))
        ++b;
    while (e > b && _space(s[e - 1]))
        --e;
    return s.substr(b, e - b);
}

std::string ascii_lower(const std::string& s)
{
    std::string r(s);
    for (size_t i = 0; i < r.size(); ++i)
        if (_upper(r[i]))
            r[i] = static_cast<char>(r[i] - 'A' + 'a');
    return r;
}

std::vector<std::string> split(const std::string& s, char sep)
{
    std::vector<std::string> out;
    size_t from = 0;
    for (;;)
    {
        const size_t at = s.find(sep, from);
        if (at == std::string::npos)
        {
            out.push_back(s.substr(from));
            return out;
        }
        out.push_back(s.substr(from, at - from));
        from = at + 1;
    }
}

bool starts_with(const std::string& s, const std::string& prefix)
{
    return s.compare(0, prefix.size(), prefix) == 0;
}

bool ends_with(const std::string& s, const std::string& suffix)
{
    return s.size() >= suffix.size()
           && s.compare(s.size() - suffix.size(), suffix.size(), suffix) == 0;
}

bool is_number(const std::string& s)
{
    for (size_t i = 0; i < s.size(); ++i)
        if (s[i] < '0' || s[i] > '9')
            return false;
    return !s.empty();
}

bool has_ascii_letter(const std::string& s)
{
    for (size_t i = 0; i < s.size(); ++i)
        if (_upper(s[i]) || _lower(s[i]))
            return true;
    return false;
}

bool has_cyrillic(const std::string& s)
{
    for (size_t i = 0; i < s.size(); ++i)
    {
        const unsigned char c = static_cast<unsigned char>(s[i]);
        if (c >= 0xD0 && c <= 0xD3)
            return true;
    }
    return false;
}

std::string capitalise(const std::string& s)
{
    std::string r(s);
    for (size_t i = 0; i < r.size(); ++i)
    {
        if (const size_t n = tag_length(r, i))
        {
            i += n - 1;
            continue;
        }
        if (_upper(r[i]))
            return r;
        if (_lower(r[i]))
        {
            r[i] = static_cast<char>(r[i] - 'a' + 'A');
            return r;
        }
        const unsigned char a = static_cast<unsigned char>(r[i]);
        if (a != 0xD0 && a != 0xD1)
            continue;
        if (i + 1 >= r.size())
            return r;
        const unsigned char b = static_cast<unsigned char>(r[i + 1]);
        unsigned cp = ((a & 0x1Fu) << 6) | (b & 0x3Fu);
        if (cp >= 0x430 && cp <= 0x44F)      // а..я
            cp -= 0x20;
        else if (cp >= 0x450 && cp <= 0x45F) // ё и соседи
            cp -= 0x50;
        r[i] = static_cast<char>(0xC0 | (cp >> 6));
        r[i + 1] = static_cast<char>(0x80 | (cp & 0x3F));
        return r;
    }
    return r;
}

bool first_letter_upper(const std::string& s)
{
    for (size_t i = 0; i < s.size(); ++i)
    {
        if (_upper(s[i]))
            return true;
        if (_lower(s[i]))
            return false;
    }
    return false;
}

std::string escape(const std::string& s)
{
    std::string r;
    for (size_t i = 0; i < s.size(); ++i)
    {
        if (s[i] == '\\')
            r += "\\\\";
        else if (s[i] == '\n')
            r += "\\n";
        else
            r += s[i];
    }
    return r;
}

std::string unescape(const std::string& s)
{
    std::string r;
    for (size_t i = 0; i < s.size(); ++i)
    {
        if (s[i] == '\\' && i + 1 < s.size()
            && (s[i + 1] == 'n' || s[i + 1] == '\\'))
        {
            r += s[i + 1] == 'n' ? '\n' : '\\';
            ++i;
        }
        else
            r += s[i];
    }
    return r;
}

size_t tag_length(const std::string& s, size_t pos)
{
    if (pos + 2 >= s.size() || s[pos] != '<')
        return 0;
    size_t i = pos + 1;
    if (s[i] == '/')
        ++i;
    const size_t body = i;
    // Имена тегов: латиница, цифры, ':' (bg:red), '_' и '-'.
    while (i < s.size() && (_upper(s[i]) || _lower(s[i]) || s[i] == ':'
                            || s[i] == '_' || s[i] == '-'
                            || (s[i] >= '0' && s[i] <= '9')))
    {
        ++i;
    }
    if (i == body || i >= s.size() || s[i] != '>')
        return 0;
    return i + 1 - pos;
}

std::string strip_tags(const std::string& s)
{
    std::string r;
    for (size_t i = 0; i < s.size();)
    {
        if (s[i] == '<' && i + 1 < s.size() && s[i + 1] == '<')
        {
            r += "<<";
            i += 2;
        }
        else if (const size_t n = tag_length(s, i))
            i += n;
        else
            r += s[i++];
    }
    return r;
}

void peel_tags(const std::string& s, std::string& lead, std::string& core,
               std::string& tail)
{
    size_t b = 0;
    while (const size_t n = tag_length(s, b))
        b += n;
    size_t e = s.size();
    while (e > b && s[e - 1] == '>')
    {
        const size_t open = s.rfind('<', e - 1);
        if (open == std::string::npos || open < b
            || tag_length(s, open) != e - open
            || (open > b && s[open - 1] == '<'))
        {
            break;
        }
        e = open;
    }
    lead = s.substr(0, b);
    core = s.substr(b, e - b);
    tail = s.substr(e);
}

int plural_index(unsigned long n)
{
    const unsigned long d = n % 10, h = n % 100;
    if (d == 1 && h != 11)
        return 0;
    if (d >= 2 && d <= 4 && (h < 12 || h > 14))
        return 1;
    return 2;
}
}
