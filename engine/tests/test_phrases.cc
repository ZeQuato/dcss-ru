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
    const char* const god_cases[][2] = {
        {"Trog forbids you from casting or memorising spells, training magic skills or using magical staves or other wizardly items.",
         "Трог запрещает применять или запоминать заклинания, обучаться магическим навыкам или использовать магические посохи или другие волшебные предметы."},
        {"Trog's wrath lasts for a relatively long duration.",
         "Трог: гнев длится относительно долго."},
        {"Zin dislikes it when you attack allies or you attack neutral beings.",
         "Зин не одобряет, когда ты атакуешь союзников или ты атакуешь нейтральных существ."},
        {"Trog likes it when you unknown action.",
         "Trog likes it when you unknown action."},
        {"You found it on level 1 of the Dungeon.",
         "Найдено на 1 этаже Подземелья."},
        {"You found it in the Ecumenical Temple.",
         "Найдено в Вселенском Храме."},
        {"Your spell failure would improve by up to 24% (press '!' for details).",
         "Риск срыва заклинаний снизился бы до 24% (нажми «!», чтобы увидеть подробности)."},
    };
    for (const auto& c : god_cases)
        CHECK_CASE(t.ui(c[0]), std::string(c[1]), std::string("описание бога: ") + c[0]);
    return report("phrases");
}
