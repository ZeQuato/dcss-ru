// SPDX-License-Identifier: GPL-2.0-or-later
// Модули движка на данных в памяти.
#include "check.h"

#include <cstdio>
#include <fstream>
#include <map>
#include <sstream>

#include "../ru_l10n.h"
#include "../ru_text.h"

using namespace ru;
using std::string;

static void test_text()
{
    CHECK_EQ(text_width("Жизнь:"), 6);
    CHECK_EQ(capitalise("орк"), string("Орк"));
    CHECK_EQ(capitalise("[<yellow>?</yellow>] помощь"), "[<yellow>?</yellow>] Помощь");
    CHECK_EQ(capitalise("ёж"), string("Ёж"));
    CHECK_EQ(capitalise("яд"), string("Яд"));
    CHECK_EQ(capitalise("3 орка"), string("3 Орка"));
    CHECK_EQ(unescape(escape("a\\n\nb")), string("a\\n\nb"));
    CHECK_EQ(strip_tags("<red>a</red><<b>"), string("a<<b>"));
    CHECK_EQ(tag_length("<<red>", 0), size_t(0));
    const int want[] = { 2, 0, 1, 1, 1, 2 };
    for (int n = 0; n < 6; ++n)
        CHECK_EQ(plural_index(n), want[n]);
    CHECK_EQ(plural_index(11), 2);
    CHECK_EQ(plural_index(12), 2);
    CHECK_EQ(plural_index(21), 0);
    CHECK_EQ(plural_index(22), 1);
    CHECK_EQ(plural_index(111), 2);
    CHECK_EQ(plural_index(101), 0);
}

static void test_catalog()
{
    const std::vector<Entry> e = parse_textdb(
        "мусор до первой записи\n%%%%\n# комментарий\none\n\nодин\n"
        "%%%%\ntwo\\nlines\n\nдве\nстроки\n\n%%%%\r\nthree\r\n\r\nтри\r\n%%%%\n");
    CHECK_EQ(e.size(), size_t(3));
    CHECK_EQ(e[0].value, string("один"));
    CHECK_EQ(e[1].key, string("two\nlines"));
    CHECK_EQ(e[1].value, string("две\nстроки"));
    CHECK_EQ(e[2].value, string("три"));

    std::vector<Piece> p;
    CHECK(parse_template("a {{x}} {0:past:a|b|c|d}", p, nullptr));
    CHECK_EQ(p.size(), size_t(2));
    CHECK_EQ(p[0].text, string("a {x} "));
    CHECK_EQ(p[1].args.size(), size_t(4));
    CHECK(!parse_template("{12}", p, nullptr));
    CHECK(!parse_template("a } b", p, nullptr));
    CHECK(!parse_template("a {0", p, nullptr));

    Catalog c;
    std::vector<std::string> errors;
    c.add({ {"x {0}", "{1:nom}"}, {"y {0}", "{0:bogus}"},
            {"z {0}", "{0:past:a|b}"}, {"{0}", "{0}"}, {"{0}{1} a", "{0}"},
            {"empty", ""} }, &errors);
    CHECK_EQ(errors.size(), size_t(5));
    CHECK_EQ(c.size(), size_t(0));
}

typedef std::map<string, string> Files;

static ReadFn reader(const Files& files)
{
    return [&files](const string& name, string& out)
    {
        const Files::const_iterator it = files.find(name);
        if (it == files.end())
            return false;
        out = it->second;
        return true;
    };
}

static Files sample()
{
    Files f;
    f["index.txt"] = "format 1\nmessages m.txt\nui u.txt\nnouns n.txt\n";
    f["m.txt"] =
        "%%%%\nYou hit {0}.\n\nТы бьёшь {0:acc}.\n"
        "%%%%\nYou hit {0} hard.\n\nТы сильно бьёшь {0:acc}.\n"
        "%%%%\n{0} attacked.\n\n{0:nom} {0:past:напал|напала|напало|напали}.\n"
        "%%%%\n{0:num} left.\n\nОсталось {0}.\n"
        "%%%%\nYou say {0}.\n\nТы: {0:tr}\n"
        "%%%%\nSame words\n\nсообщение\n"
        "%%%%\nOdd {{x}} key\n\nСкобки {{y}}\n";
    f["u.txt"] =
        "%%%%\nSame words\n\nинтерфейс\n%%%%\nHealth:\n\nЖизнь:\n"
        "%%%%\nXL:\n\nУровень:\n%%%%\nA\\nB\n\nБлок\\nцеликом\n";
    f["n.txt"] =
        "%%%%\norc\n\nm anim\nорк|орка|орку|орка|орком|орке\n"
        "орки|орков|оркам|орков|орками|орках\nplural: orcs\n"
        "%%%%\nmoon\n\nf inan\nлуна|луны|луне|луну|луной|луне\n-|-|-|-|-|-\n"
        "%%%%\nyou\n\nyou anim\nты|тебя|тебе|тебя|тобой|тебе\n-|-|-|-|-|-\n"
        "%%%%\nbroken\n\nq anim\n";
    return f;
}

static void test_translator()
{
    const Files f = sample();
    Translator t;
    CHECK(t.load(reader(f)));
    CHECK_EQ(t.errors().size(), size_t(1));     // запись broken

    // Приоритет более специфичного шаблона.
    CHECK_EQ(t.message("You hit the orc hard."), string("Ты сильно бьёшь орка."));
    // Инлайн-теги цвета внутри захватов {0}: падеж и согласование работают, теги на месте.
    CHECK_EQ(t.message("You hit the <red>orc</red>."),
             string("Ты бьёшь <red>орка</red>."));
    CHECK_EQ(t.message("You hit <darkgrey>the orc<lightgrey>."),
             string("Ты бьёшь <darkgrey>орка<lightgrey>."));
    CHECK_EQ(t.message("You hit 2 <red>orcs</red>."),
             string("Ты бьёшь <red>2 орков</red>."));
    CHECK_EQ(t.message("<red>The moon</red> attacked."),
             string("<red>Луна</red> напала."));
    CHECK_EQ(t.message("Orcs attacked."), string("Орки напали."));
    CHECK_EQ(t.message("The moon attacked."), string("Луна напала."));
    // Согласование по роду с "you" запрещено.
    CHECK_EQ(t.message("You attacked."), string("You attacked."));
    CHECK_EQ(t.message("5 left."), string("Осталось 5."));
    CHECK_EQ(t.message("Orcs left."), string("Orcs left."));
    CHECK_EQ(t.message("You say You hit the orc."), string("Ты: Ты бьёшь орка"));
    CHECK_EQ(t.message("Odd {x} key"), string("Скобки {y}"));
    // Нет нужной формы (множественное от "луна").
    CHECK_EQ(t.noun("moon", Case::Nom, true), string(""));
    CHECK_EQ(t.noun("the ORC", Case::Ins, false), string("орком"));
    CHECK_EQ(t.noun("nothing known", Case::Nom, false), string(""));

    // Домены не пересекаются; заглавная буква оригинала переносится.
    CHECK_EQ(t.message("Same words"), string("Сообщение"));
    CHECK_EQ(t.ui("Same words"), string("Интерфейс"));
    // Многострочный текст: целиком и построчно, отступы сохраняются.
    CHECK_EQ(t.ui("A\nB"), string("Блок\nцеликом"));
    CHECK_EQ(t.ui("<w>Same words</w>\n  zzz\n  Same words "),
             string("<w>Интерфейс</w>\n  zzz\n  Интерфейс "));
    // Меню: клавиша и выбор не меняются.
    CHECK_EQ(t.menu_entry(" a - Same words"), string(" a - Интерфейс"));
    CHECK_EQ(t.menu_entry(" a + an orc"), string(" a + орк"));
    CHECK_EQ(t.menu_entry("Same words"), string("Интерфейс"));
    CHECK_EQ(t.ui("a - an orc"), string("a - орк"));
    CHECK_EQ(t.ui("<w>Space - Same words"), string("<w>Space - Интерфейс"));
    CHECK_EQ(t.ui("a - zzz"), string("a - zzz"));
    CHECK_EQ(t.message("d - 2 orcs"), string("d - 2 орка"));
    // Подписи: ширина не меняется.
    CHECK_EQ(t.caption("Health: "), string("Жизнь:  "));
    CHECK_EQ(t.caption("XL: "), string("XL: "));

    // Крайние входы не падают и возвращаются как есть.
    const char* odd[] = { "", " ", "!", "!!!", ".", "<", "<<", "<red>", " x2",
                          "x2", "{", "}", "\n", "<lightgrey> </lightgrey>",
                          "'s ", "of ", " (", ")", "}", "\xD0" };
    for (size_t i = 0; i < sizeof(odd) / sizeof(*odd); ++i)
    {
        CHECK_EQ(t.message(odd[i]), string(odd[i]));
        CHECK_EQ(t.ui(odd[i]), string(odd[i]));
        CHECK_EQ(t.menu_entry(odd[i]), string(odd[i]));
    }

    Files bad = f;
    bad["index.txt"] = "format 99\n";
    Translator t2;
    CHECK(!t2.load(reader(bad)));
    Translator t3;
    CHECK(!t3.load(reader(Files())));
}

static void test_misslog()
{
    const char* path = "test-miss.log";
    std::remove(path);
    {
        const Files f = sample();
        Translator t;
        t.load(reader(f));
        t.set_miss_log(path);
        t.message("<red>Zork blorks.");
        t.message("Zork blorks.");          // повтор не пишется
        t.message("You hit the grue.");     // шаблон есть, формы нет
        t.message("Уже по-русски, ok.");
        t.caption("XL: ");
    }
    std::ifstream in(path);
    std::ostringstream all;
    all << in.rdbuf();
    CHECK_EQ(all.str(), string("message\tnokey\tZork blorks.\n"
                               "message\tnoform\tYou hit the grue.\n"
                               "ui\ttoowide\tXL:\n"));
    in.close();
    std::remove(path);
}

static void test_global()
{
    set_active(false);
    CHECK_EQ(translate_message("You hit the orc."), string("You hit the orc."));
    CHECK(!active());
}

int main()
{
    test_text();
    test_catalog();
    test_translator();
    test_misslog();
    test_global();
    return report("units");
}
