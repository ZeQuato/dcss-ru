# dcss-ru

Неофициальный русский перевод [Dungeon Crawl Stone Soup](https://crawl.develz.org/) 0.35.0 и лаунчер с окном, который ставит русскую версию рядом с официальной.

Состояние: рабочий скелет. Движок, хуки, инструменты и лаунчер работают, переведён небольшой демонстрационный набор строк. Описания берутся из перевода, который уже есть в DCSS.

## Быстрый старт для разработчика (Linux)

```
scripts/fetch-upstream.sh
make -C engine test
python3 -m unittest discover -s tools/tests
scripts/build-linux.sh console
python3 scripts/smoke.py dist/tree-linux-console/crawl-ref/source/crawl
```

Зависимости и остальные платформы: [docs/BUILD_AND_TEST.md](docs/BUILD_AND_TEST.md).

## Как добавить перевод

1. Поиграть с `DCSS_RU_LOG=/tmp/miss.log`.
2. `python3 tools/po_convert.py misslog2po /tmp/miss.log --po-dir translations/ru/po`
3. Заполнить `msgstr`, имена заменить захватами `{0}`, слова добавить в `translations/ru/grammar/nouns.tsv`.
4. `python3 tools/build_catalogs.py --src translations/ru --write`
5. `python3 tools/validate.py --src translations/ru --upstream upstream`

Правила языка: [glossary/style.md](glossary/style.md).

## Документы

- [Архитектура](docs/ARCHITECTURE.md), [интерфейсы](docs/INTERFACES.md)
- [Сборка и тесты](docs/BUILD_AND_TEST.md), [критерии приёмки](docs/ACCEPTANCE.md)
- [Роадмап](docs/ROADMAP.md), [риски](docs/RISKS.md), [что не закончено](docs/CONTINUATION.md)

## Структура

```
README.md                         этот файл
LICENSE                           GPL, копия LICENSE из DCSS 0.35.0
upstream.lock                     базовая версия DCSS и ревизия перевода
.gitignore, .gitattributes        правила git, LF во всех файлах
.github/workflows/ci.yml          проверки и матрица сборок
.github/workflows/upgrade.yml     поиск новой стабильной версии
.github/workflows/release.yml     черновик релиза по тегу
docs/ARCHITECTURE.md              устройство и решения
docs/INTERFACES.md                форматы и API
docs/BUILD_AND_TEST.md            команды и тест-план
docs/ACCEPTANCE.md                критерии приёмки
docs/ROADMAP.md                   задачи для команды
docs/RISKS.md                     риски, допущения, самопроверка
docs/CONTINUATION.md              заглушки и непроверенное
docs/RELEASE_NOTES.md             заготовка текста релиза
engine/Makefile                   сборка тестов движка без crawl
engine/ru_text.h, .cc             UTF-8, теги, числа
engine/ru_catalog.h, .cc          TextDB и шаблоны
engine/ru_grammar.h, .cc          формы и согласование
engine/ru_items.h, .cc            разбор имён
engine/ru_l10n.h, .cc             публичный API
engine/ru_hooks.h, .cc            связь с crawl
engine/tests/check.h              мини-каркас тестов
engine/tests/test_units.cc        модульные тесты
engine/tests/test_phrases.cc      прогон фикстур
engine/tests/fixtures/phrases.tsv фразы раздела 8.2 и пограничные случаи
patches/series                    порядок патчей
patches/README.md                 описание и состояние патчей
patches/0.35.0/*.patch            шесть патчей
translations/ru/po/*.po           переводы строк, источник
translations/ru/grammar/nouns.tsv словарь форм, источник
translations/ru/grammar/parts.tsv прилагательные, хвосты, пометки
translations/ru/strings/*.txt     runtime-каталоги, создаются инструментом
translations/ru/descript/         изменённые описания (пока пусто)
translations/ru/database/         справка, FAQ, речь (пока пусто)
glossary/glossary.tsv             термины
glossary/style.md                 стиль
reports/coverage.md               покрытие
scripts/common.sh                 общие функции
scripts/fetch-upstream.sh         исходники DCSS с проверкой sha256
scripts/prepare.sh                дерево сборки
scripts/build-linux.sh            сборка Linux
scripts/build-windows.sh          сборка Windows, UNVERIFIED
scripts/build-macos.sh            сборка macOS, UNVERIFIED
scripts/package.sh                zip для игрока
scripts/release.sh                исходники, ru_data, манифест, суммы
scripts/smoke.py                  игра в псевдотерминале
scripts/e2e_launcher.py           лаунчер от установки до удаления
tools/po.py, textdb.py            чтение и запись форматов
tools/ru_decline.py               склонение
tools/extract.py                  извлечение строк
tools/po_convert.py               PO, TextDB, лог пропусков
tools/build_catalogs.py           сборка каталогов
tools/validate.py                 проверка переводов
tools/coverage.py                 покрытие
tools/upgrade.py                  перенос на новую версию
tools/check_upstream.py           поиск новой версии
tools/make_manifest.py            manifest.json
tools/mkzip.py                    zip без внешней программы
tools/tests/test_tools.py         тесты инструментов
launcher/go.mod                   модуль Go
launcher/official.json            официальные пакеты и суммы
launcher/cmd/dcss-ru              окно и командная строка
launcher/cmd/dcss-ru-cli          только командная строка
launcher/internal/core            ядро
launcher/internal/cli             разбор команд
launcher/internal/model           состояние окна
launcher/internal/ui              окно Fyne
```

## Лицензия

GPL-2.0-or-later, как у DCSS. К каждому релизу приложены полные изменённые исходники. Проект не связан с командой DCSS. Онлайн-серверы не переводятся.
