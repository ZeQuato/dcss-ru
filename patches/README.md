# Патчи

Порядок применения в `series`, файлы в каталоге версии upstream. Формат и правила: `docs/INTERFACES.md`, раздел 6.

| Патч | Что делает |
|---|---|
| 0001-engine-build | файлы движка в `Makefile.obj` и проектах MSVC, установка `dat/strings` |
| 0002-message-hook | перевод сообщений при показе |
| 0003-ui-text-hook | текст виджетов `ui::Text` |
| 0004-menu-hook | пункты меню, ширина колонок, поиск на двух языках |
| 0005-status-hook | панель статуса: подписи, оружие, колчан, титул, вид, место |
| 0006-default-language | русский по умолчанию |
| 0007-skill-menu-hook | экран навыков (skill-menu.cc) и PrecisionMenu (TextItem::_wrap_text) |

Проверено: все семь проходят `git apply --check --ignore-whitespace` на теге 0.35.0 (commit `c5371359e89cfeca8e81a352f17019da98ac79e1`) и на официальном архиве исходников.

Ключ `--ignore-whitespace` нужен из-за 0001: файлы `MSVC/*.vcxproj*` в upstream с CRLF, а патчи хранятся с LF.

UNVERIFIED: часть 0001 для MSVC применяется, но сборка в Visual Studio не запускалась. Проверить: проект открывается, шесть файлов `ru_*.cc` компилируются.

Как изменить патч: подготовить дерево `scripts/prepare.sh dist/work`, положить рядом чистую копию файла, получить diff с путями `a/crawl-ref/...` и `b/crawl-ref/...`, заменить файл патча, снова выполнить `scripts/prepare.sh`.
- `0008-wrapcprint-utf8.patch` - фикс `wrapcprint_skipping` в `cio.cc`: сравнение экранной ширины `strwidth(line)` вместо байтовой длины UTF-8.
