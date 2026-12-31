# Роадмап

Порядок сверху вниз. "Готово, когда" это проверяемое условие.

| # | Задача | Файлы | Зависит | Готово, когда |
|---|---|---|---|---|
| R1 | Первый запуск CI, `go mod tidy`, добавить `go.sum`, убрать шаг tidy из CI | `launcher/go.mod`, `launcher/go.sum`, `ci.yml` | нет | задания data-and-engine, linux, launcher зелёные |
| R2 | Главный редактор утверждает термины, тон и имена | `glossary/*`, `nouns.tsv` | нет | спорные термины имеют запись в глоссарии |
| R3 | Все монстры и предметы в словаре. Имена брать из `dat/mons/*.yaml` и `item-name.cc` | `nouns.tsv`, новый `tools/import_nouns.py` | R2 | в логе трёх партий нет `noform` для базовых имён |
| R4 | Автотест цвета, mute, `force_more_message`, `c_message` против чистой сборки | `scripts/smoke.py` | R1 | сценарий сравнивает две сборки |
| R5 | Список экранов без перевода. Прямой `cprintf` закрывать новыми патчами по группам: `newgame.cc`, `skill-menu.cc`, `directn.cc`, `outer-menu`, `tilereg-*` | `patches/0.35.0/0007+` | R1 | главное меню, создание персонажа, навыки, осмотр на русском |
| R6 | Имена: трупы, `X zombie`, `spectral X`, руны, артефакты, числа словами | `engine/ru_items.cc`, `phrases.tsv` | R3 | новые фикстуры проходят |
| R7 | Описания на "ты". В upstream ru около 1300 вхождений "вы/ваш" | `translations/ru/descript/*` | R2 | валидатор проверяет и описания |
| R8 | Сборка Windows, DLL в пакет | `build-windows.sh`, `package.sh` | R1 | zip запускается на чистой Windows |
| R9 | Сборка macOS, `.app`, подпись, каталог сохранений | `build-macos.sh`, `package.sh` | R1 | запускается на чистой системе |
| R10 | Перевод сообщений: сначала из лога, затем `reference/en/strings.pot` | `po/messages.po` | R3 | критерий этапа 7 |
| R11 | Перевод интерфейса и проверка ширины | `po/ui.po` | R5 | нет `toowide`, снимки 80x24 просмотрены |
| R12 | Лаунчер на живых CachyOS, Windows, macOS; значок, ярлык | `launcher/*` | R8, R9 | этап 6 закрыт |
| R13 | `dat/database/ru`: справка, FAQ, речь | `translations/ru/database/*` | R2 | файлы проходят валидатор |
| R14 | Валидатор: теги, алиасы и Lua в описаниях, термины глоссария | `tools/validate.py` | R7 | тест на каждый класс |
| R15 | Релиз из CI со всеми платформами, `coverage` в манифесте | `release.yml`, `make_manifest.py`, `coverage.py` | R8, R9 | черновик содержит 6 zip, лаунчеры, исходники |
| R16 | Подпись манифеста | `launcher/internal/core`, `release.yml` | R15 | подменённый манифест отвергается |
| R17 | Чистка кэша и копий, докачка | `launcher/internal/core` | R12 | кэш не растёт без предела |
| R18 | Перенос ключей наших описаний и свежих upstream `descript/ru` | `tools/upgrade.py` | R7 | отчёт и `_orphans/` включают описания |

## Перенос на новую стабильную версию

1. `upgrade.yml` создаёт issue с отчётом. Вручную:
   `python3 tools/check_upstream.py --lock upstream.lock --download dist/new`, затем
   `python3 tools/upgrade.py --from 0.35.0 --to X.Y.Z --from-dir upstream --to-dir dist/new --src translations/ru --patches patches --out reports/upgrade-X.Y.Z.md --write`
2. Починить патчи со статусом `FAIL`, просмотреть `3way`, сверить строки хуков в `docs/ARCHITECTURE.md`.
3. Взять `dist/new/upstream.lock`, заполнить `commit`, дополнить `launcher/official.json`.
4. Просмотреть fuzzy и шаблоны с потерянным якорем, снять `fuzzy`.
5. `build_catalogs.py --write`, `validate.py`, сборка, smoke, тег `X.Y.Z-ru1`.

До шага 5 игрокам доступен режим "только описания", если новая версия добавлена в манифест.
