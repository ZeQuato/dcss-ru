// SPDX-License-Identifier: GPL-2.0-or-later
// Русская грамматика: словарь форм, именные группы, согласование.
#pragma once

#include <array>
#include <string>
#include <unordered_map>
#include <vector>

#include "ru_catalog.h"

namespace ru
{
enum class Case { Nom = 0, Gen, Dat, Acc, Ins, Loc };

// Player это местоимение "ты": род неизвестен, поэтому любое согласование
// по роду с ним считается ошибкой и даёт английский оригинал.
enum class Gender { M, F, N, Pl, Player };

bool parse_case(const std::string& name, Case& out);

struct Noun
{
    std::string lemma;
    Gender gender;
    bool animate;
    // 0-5 единственное число, 6-11 множественное, порядок как в Case.
    // Пустая строка = формы нет.
    std::array<std::string, 12> forms;
};

struct Adjective
{
    // [m, f, n, pl][Case]; "*" в винительном = зависит от одушевлённости.
    std::array<std::array<std::string, 6>, 4> forms;
};

// Именная группа, готовая к склонению.
struct NounPhrase
{
    Noun noun;
    bool plural;
    long count;                     // -1, если числа нет
    std::vector<Adjective> adjectives;
    std::string suffix;             // неизменяемый хвост: " пламени +2"

    NounPhrase() : plural(false), count(-1) {}

    // Пустая строка, если формы нет.
    std::string form(Case c) const;
    // Род для согласования глагола или прилагательного; Pl для множества.
    Gender agreement() const;
};

class NounTable
{
public:
    // Формат записей: docs/INTERFACES.md, раздел 4.
    void add_nouns(const std::vector<Entry>& entries,
                   std::vector<std::string>* errors);
    void add_adjectives(const std::vector<Entry>& entries,
                        std::vector<std::string>* errors);

    // Поиск без учёта регистра, без артиклей. plural выставляется, если
    // совпала английская форма множественного числа.
    const Noun* find(const std::string& english, bool& plural) const;
    const Adjective* find_adjective(const std::string& english) const;
    size_t size() const { return m_nouns.size(); }

private:
    std::unordered_map<std::string, Noun> m_nouns;
    std::unordered_map<std::string, std::string> m_plurals;
    std::unordered_map<std::string, Adjective> m_adjectives;
};

// Выбор формы из {m, f, n, pl}. false для Gender::Player.
bool agree(Gender g, const std::vector<std::string>& forms, std::string& out);
}
