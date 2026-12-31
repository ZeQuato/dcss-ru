// SPDX-License-Identifier: GPL-2.0-or-later
// Разбор английских имён (монстры и предметы) в русскую именную группу.
#pragma once

#include <string>
#include <unordered_map>

#include "ru_grammar.h"

namespace ru
{
class ItemNamer
{
public:
    explicit ItemNamer(const NounTable& nouns) : m_nouns(nouns) {}

    // suffixes: "flaming" -> "пламени" (из "sword of flaming").
    void add_suffixes(const std::vector<Entry>& entries);
    // notes: "(worn)" -> "(надето)", пометки после имени.
    void add_notes(const std::vector<Entry>& entries);

    // "a +2 long sword of flaming", "the orc's arrow", "3 scrolls of identify",
    // "your orcish plate armour {inscription}". false = разобрать не удалось,
    // вызывающий обязан показать английский текст.
    bool parse(const std::string& english, NounPhrase& out) const;

private:
    bool _parse(const std::string& text, NounPhrase& out, int depth) const;
    bool _parse_core(const std::string& text, NounPhrase& out, int depth) const;

    const NounTable& m_nouns;
    std::unordered_map<std::string, std::string> m_suffixes;
    std::unordered_map<std::string, std::string> m_notes;
};
}
