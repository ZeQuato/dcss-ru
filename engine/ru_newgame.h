// SPDX-License-Identifier: GPL-2.0-or-later
// Составные строки создания персонажа. Подключается из ru_l10n.cc.
// Имя, введённое игроком, сохраняется без изменений.
#pragma once

namespace ru
{
struct NewgameTerm { const char* en; const char* ru; char gender; };
const NewgameTerm NG_SPECIES[] = {
    {"Human", "Человек", 'm'},
    {"Deep Elf", "Глубинный эльф", 'm'},
    {"Kobold", "Кобольд", 'm'},
    {"Mummy", "Мумия", 'f'},
    {"Naga", "Нага", 'f'},
    {"Oni", "Они", 'm'},
    {"Troll", "Тролль", 'm'},
    {"Red Draconian", "Красный драконид", 'm'},
    {"White Draconian", "Белый драконид", 'm'},
    {"Green Draconian", "Зелёный драконид", 'm'},
    {"Yellow Draconian", "Жёлтый драконид", 'm'},
    {"Grey Draconian", "Серый драконид", 'm'},
    {"Black Draconian", "Чёрный драконид", 'm'},
    {"Purple Draconian", "Фиолетовый драконид", 'm'},
    {"Pale Draconian", "Бледный драконид", 'm'},
    {"Draconian", "Драконид", 'm'},
    {"Demigod", "Полубог", 'm'},
    {"Spriggan", "Спригган", 'm'},
    {"Minotaur", "Минотавр", 'm'},
    {"Demonspawn", "Полудемон", 'm'},
    {"Tengu", "Тэнгу", 'm'},
    {"Merfolk", "Мерфолк", 'm'},
    {"Felid", "Кошка", 'f'},
    {"Octopode", "Октопод", 'm'},
    {"Djinni", "Джинн", 'm'},
    {"Gargoyle", "Горгулья", 'f'},
    {"Formicid", "Формицид", 'm'},
    {"Vine Stalker", "Лозовый сталкер", 'm'},
    {"Barachi", "Барахим", 'm'},
    {"Gnoll", "Гнолл", 'm'},
    {"Mountain Dwarf", "Горный дварф", 'm'},
    {"Coglin", "Коглин", 'm'},
    {"Poltergeist", "Полтергейст", 'm'},
    {"Revenant", "Ревант", 'm'},
    {"Gale Centaur", "Штормовой кентавр", 'm'},
};
const NewgameTerm NG_JOBS[] = {
    {"Fighter", "Боец", 'm'},
    {"Hedge Wizard", "Волшебник", 'm'},
    {"Gladiator", "Гладиатор", 'm'},
    {"Necromancer", "Некромант", 'm'},
    {"Brigand", "Разбойник", 'm'},
    {"Berserker", "Берсерк", 'm'},
    {"Hunter", "Охотник", 'm'},
    {"Conjurer", "Колдун", 'm'},
    {"Enchanter", "Чародей", 'm'},
    {"Fire Elementalist", "Маг огня", 'm'},
    {"Ice Elementalist", "Маг льда", 'm'},
    {"Summoner", "Призыватель", 'm'},
    {"Air Elementalist", "Маг воздуха", 'm'},
    {"Earth Elementalist", "Маг земли", 'm'},
    {"Alchemist", "Алхимик", 'm'},
    {"Chaos Knight", "Рыцарь хаоса", 'm'},
    {"Shapeshifter", "Перевёртыш", 'm'},
    {"Stalker", "Сталкер", 'm'},
    {"Monk", "Монах", 'm'},
    {"Warper", "Сновальщик", 'm'},
    {"Wanderer", "Странник", 'm'},
    {"Artificer", "Ремесленник", 'm'},
    {"Hexslinger", "Наговорщик", 'm'},
    {"Delver", "Диггер", 'm'},
    {"Cinder Acolyte", "Служитель пепла", 'm'},
    {"Reaver", "Налётчик", 'm'},
    {"Forgewright", "Созидатель", 'm'},
    {"Mystic", "Мистик", 'm'},
};

inline std::string ng_lower_first(std::string s)
{
    if (s.size() >= 2)
    {
        const unsigned char a = s[0], b = s[1];
        if (a == 0xD0 && b >= 0x90 && b <= 0xAF)
        {
            if (b <= 0x9F)
                s[1] = static_cast<char>(b + 0x20);
            else
            {
                s[0] = static_cast<char>(0xD1);
                s[1] = static_cast<char>(b - 0x20);
            }
        }
    }
    return s;
}

struct NewgameChar
{
    std::string species, job;
    char gender = 'm';
};

template <size_t N, class Lookup>
bool ng_find(const NewgameTerm (&terms)[N], const std::string& s,
             std::string& out, char& gender, Lookup& lookup)
{
    for (const NewgameTerm& t : terms)
        if (s == t.en)
        {
            out = lookup(t);
            gender = t.gender;
            return true;
        }
    return false;
}

template <class Lookup>
bool ng_parse(const std::string& s, NewgameChar& c, Lookup& lookup, bool partial)
{
    c = NewgameChar();
    char g;
    for (const NewgameTerm& sp : NG_SPECIES)
    {
        const std::string prefix = std::string(sp.en) + " ";
        if (starts_with(s, prefix)
            && ng_find(NG_JOBS, s.substr(prefix.size()), c.job, g, lookup))
        {
            c.species = lookup(sp);
            c.gender = sp.gender;
            return true;
        }
    }
    if (!partial)
        return false;
    if (ng_find(NG_SPECIES, s, c.species, c.gender, lookup))
        return true;
    return ng_find(NG_JOBS, s, c.job, c.gender, lookup);
}

template <class Lookup>
bool ng_previous(const std::string& s, std::string& out, Lookup& lookup)
{
    if (s == "Recommended character") { out = "Рекомендуемый персонаж"; return true; }
    if (s == "Random character") { out = "Случайный персонаж"; return true; }
    NewgameChar c;
    if (ng_parse(s, c, lookup, false))
    {
        out = c.species + ", " + c.job;
        return true;
    }
    for (int i = 0; i < 2; ++i)
    {
        const std::string prefix = i == 0 ? "Random " : "Recommended ";
        if (!starts_with(s, prefix))
            continue;
        const std::string rest = s.substr(prefix.size());
        std::string t;
        char g = 'm';
        if (ng_find(NG_SPECIES, rest, t, g, lookup))
        {
            out = t + (i == 0 ? ", случайный класс" : ", рекомендуемый класс");
            return true;
        }
        if (ng_find(NG_JOBS, rest, t, g, lookup))
        {
            out = t + (i == 0 ? ", случайный вид" : ", рекомендуемый вид");
            return true;
        }
    }
    return false;
}

inline std::string ng_combination(const NewgameChar& c)
{
    if (!c.species.empty() && !c.job.empty())
        return ng_lower_first(c.species) + ", класс: " + c.job;
    return ng_lower_first(c.species.empty() ? c.job : c.species);
}

// "Ivan the Deep Elf Hedge Wizard" -> "Ivan (глубинный эльф, класс: Волшебник)".
template <class Lookup>
bool ng_named(const std::string& s, std::string& out, Lookup& lookup,
              bool previous)
{
    size_t at = s.rfind(" the ");
    while (at != std::string::npos && at > 0)
    {
        const std::string rest = s.substr(at + 5);
        std::string t;
        NewgameChar c;
        bool ok = false;
        if (ng_parse(rest, c, lookup, !previous))
        {
            t = ng_combination(c);
            ok = true;
        }
        else if (previous && ng_previous(rest, t, lookup))
        {
            t = ng_lower_first(t);
            ok = true;
        }
        if (ok)
        {
            out = s.substr(0, at) + " (" + t + ")";
            return true;
        }
        at = s.rfind(" the ", at - 1);
    }
    return false;
}
}
