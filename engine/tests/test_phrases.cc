// SPDX-License-Identifier: GPL-2.0-or-later
// Фикстуры phrases.tsv на настоящих каталогах translations/ru/strings.
// Запуск: test_phrases <каталог strings> <phrases.tsv>
#include "check.h"

#include <fstream>

#include "../ru_l10n.h"
#include "../ru_text.h"

int main(int argc, char** argv)
{
    if (argc != 3)
    {
        std::cerr << "usage: test_phrases STRINGS_DIR PHRASES_TSV\n";
        return 2;
    }
    ru::Translator t;
    CHECK(t.load_dir(argv[1]));
    for (size_t i = 0; i < t.errors().size(); ++i)
        CHECK_CASE(t.errors()[i], std::string(), "ошибка каталога");

    std::ifstream in(argv[2]);
    CHECK(in.good());
    std::string line;
    while (std::getline(in, line))
    {
        if (line.empty() || line[0] == '#')
            continue;
        const std::vector<std::string> col = ru::split(line, '\t');
        if (col.size() != 3)
        {
            CHECK_CASE(line, std::string("3 колонки"), "формат фикстуры");
            continue;
        }
        CHECK_CASE(t.message(col[0]), col[1], col[2] + ": " + col[0]);
    }
    return report("phrases");
}
