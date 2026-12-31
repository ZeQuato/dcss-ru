// SPDX-License-Identifier: GPL-2.0-or-later
// Runtime-каталоги в формате TextDB (%%%%) и сопоставление шаблонов.
#pragma once

#include <functional>
#include <string>
#include <unordered_map>
#include <vector>

namespace ru
{
struct Entry
{
    std::string key;    // уже раскрыт (\n, \\)
    std::string value;  // уже раскрыт, без крайних пустых строк
};

// Разбор текста TextDB. Строки с '#' в первой колонке это комментарии.
std::vector<Entry> parse_textdb(const std::string& text);

// Кусок шаблона: литерал либо ссылка на захват.
struct Piece
{
    int capture;                    // -1 для литерала
    std::string text;               // литерал либо имя модификатора
    std::vector<std::string> args;  // формы после второго двоеточия, по '|'
};

// Разбор "Ты бьёшь {0:acc}." Экранирование: {{ и }}. false = синтаксис неверен.
bool parse_template(const std::string& s, std::vector<Piece>& out,
                    std::string* error);

struct Template
{
    std::string key;
    std::vector<Piece> pattern;
    std::vector<Piece> value;
    size_t literal_length;
    std::string longest_literal;    // быстрый отсев
};

typedef std::vector<std::string> Captures;
// Вернуть true, чтобы принять вариант разбора и остановить перебор.
typedef std::function<bool(const Template&, const Captures&)> MatchFn;

class Catalog
{
public:
    // first_ci: первая буква ключа сравнивается без учёта регистра (сообщения).
    explicit Catalog(bool first_ci = false);

    // Добавить записи. Ошибочные пропускаются, описание идёт в errors.
    void add(const std::vector<Entry>& entries,
             std::vector<std::string>* errors);

    // Точное совпадение; nullptr, если нет. Указатель живёт до add().
    const Template* find_exact(const std::string& text) const;

    // Перебор шаблонов: длинные литералы раньше, при равенстве меньше захватов,
    // затем порядок ключей. Внутри шаблона захваты растут слева направо.
    bool match(const std::string& text, const MatchFn& fn) const;

    size_t size() const { return m_exact.size() + m_templates.size(); }

private:
    std::string _norm(const std::string& s) const;

    bool m_first_ci;
    std::unordered_map<std::string, Template> m_exact;
    std::vector<Template> m_templates;
};
}
