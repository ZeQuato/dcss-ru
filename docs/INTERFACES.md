# Интерфейсы

Форматы в этом файле считаются стабильными. Несовместимое изменение требует новой версии: `format N` в `index.txt`, `schema` в `manifest.json` и `state.json`.

## 1. API движка для хуков

Заголовок `engine/ru_hooks.h`, пространство имён `ru`. Патчи вызывают только эти функции.

| Функция | Вход | Результат |
|---|---|---|
| `std::string hook_message(const std::string& full_text, bool is_debug)` | строка `message_line::full_text()` | перевод с теми же тегами и разделителями |
| `formatted_string hook_ui(const formatted_string&)` | текст виджета | перевод |
| `std::string hook_menu_entry(const std::string&)` | `MenuEntry::get_text()` | перевод, префикс клавиши цел |
| `std::string hook_text(const std::string&)` | строка без тегов | перевод |
| `std::string hook_caption(const std::string&)` | подпись с пробелами | перевод той же ширины |

Без перевода, без каталогов или при языке не `ru` возвращается вход без изменений. Исключений нет.

Движок без crawl: `engine/ru_l10n.h`. Класс `ru::Translator` (загрузка через `load(ReadFn)` или `load_dir`) и глобальные обёртки `translate_message`, `translate_ui`, `translate_menu_entry`, `translate_caption`, `translate_item_name`, `noun_form`, `init_from_dir`, `set_active`, `active`. `noun_form` возвращает пустую строку, если формы нет, остальные возвращают оригинал.

Движок рассчитан на один поток, как и вывод crawl.

## 2. Файлы данных

Движок ищет `strings/ru/index.txt` функцией crawl `datafile_path()`, то есть в том же `dat/`, что и игра. Кодировка UTF-8 без BOM, переводы строк LF (CRLF при чтении допускается).

`index.txt`:

```
format 1
messages messages-combat.txt
ui ui-status.txt
nouns nouns.txt
adjectives adjectives.txt
suffixes suffixes.txt
notes notes.txt
```

Первая значащая строка это версия формата. Дальше пары "вид файл". Неизвестный вид это ошибка записи, остальные файлы загружаются. Файл `VERSION` движок не читает, он для людей.

Все остальные файлы в формате TextDB:

```
# комментарий: '#' в первой колонке
%%%%
You hit {0}.

Ты бьёшь {0:acc}.
%%%%
```

Ключ занимает одну строку. В ключе и значении работают `\n` (перевод строки) и `\\`. Блоки Lua `{{ }}` и алиасы `<key>` из описаний игры здесь не действуют.

## 3. Ключи и шаблоны

### Ключ

- `{0}` .. `{9}`: захват любого непустого текста. `{0:num}`: только цифры.
- Два захвата вплотную запрещены. Повтор номера требует одинакового текста.
- Буквальные скобки: `{{` и `}}`.
- Крайние теги цвета и пробелы в ключ не пишутся, движок снимает их сам. Теги внутри пишутся так, как в логе пропусков: `Press <white>?<lightgrey> for help.`
- В сообщениях регистр первой буквы ключа не важен, в интерфейсе важен.
- Удары: ключ с точкой `You hit {0}.` покрывает и `!`, `!!`, `!!!`.

### Значение

| Запись | Результат | Пример |
|---|---|---|
| `{0}`, `{0:raw}` | захват как есть | числа, имя персонажа |
| `{0:nom}` `gen` `dat` `acc` `ins` `loc` | имя в падеже | `{0:acc}` -> орка |
| `{0:past:m\|f\|n\|pl}` | форма по роду и числу | `{0:past:напал\|напала\|напало\|напали}` |
| `{0:adj:m\|f\|n\|pl}` | то же для причастий и прилагательных | `{0:adj:убит\|убита\|убито\|убиты}` |
| `{0:verb:ед\|мн}` | настоящее время | `{0:verb:бьёт\|бьют}` |
| `{0:plur:one\|few\|many}` | форма по числу; захват это число или имя с числом | `{0:plur:монета\|монеты\|монет}` |
| `{0:tr}` | вложенный перевод из того же каталога | |

Обратная косая черта в таблице нужна только Markdown, в файлах пишется просто `|`. Формы не могут содержать `|`, `{`, `}`.

Если для захвата нет формы, шаблон считается неподходящим. Регистр первой буквы: заглавная в оригинале делает заглавной первую букву перевода. Теги вокруг имени внутри захвата сохраняются.

## 4. Словарь форм

### `translations/ru/grammar/nouns.tsv`

Колонки через табуляцию, первая незакомментированная строка это заголовок:

| Колонка | Значение |
|---|---|
| `en` | английское имя без артикля; артикль пишется, если он часть имени (`the Royal Jelly`) |
| `en_plural` | множественное число; пусто = по правилам, `-` = нет |
| `gender` | `m`, `f`, `n`, `pl` (только множественное), `you` (игрок) |
| `animacy` | `anim` или `inan`, влияет на винительный падеж |
| `decl` | склонение, см. ниже |
| `category` | для людей и отчётов |
| `note` | для людей |

Запись `decl`:

- `=` и 12 форм через `|`: шесть падежей единственного числа, затем шесть множественного, порядок nom, gen, dat, acc, ins, loc. `-` = формы нет. Обязательна для `pl` и `you`.
- `@база::, хвост`: формы записи `база` плюс хвост. Хвост это краткая запись или `=` и 12 форм. Так серия demonspawn берёт «отродье демона» из одной базовой строки: смена базового термина там меняет всю серию при сборке каталога. Род производной строки должен совпадать с родом базы.
- или слова с классами: `длинный:a меч:m!`, `пара:f сапог`. Главное слово ровно одно, слово без класса не меняется.

| Класс | Что | Пример |
|---|---|---|
| `m` | мужской род, в том числе на `-ь` и `-й` | `орк:m`, `тролль:m` |
| `f` | женский на `-а`, `-я` | `стрела:f` |
| `f3` | женский на `-ь` | `дверь:f3` |
| `n` | средний | `оружие:n` |
| `a` | прилагательное, лемма в мужском роде | `длинный:a` |
| `p` | притяжательное на `-ий` | `орочий:p` |

`!` после класса: ударное окончание (`меч:m!` -> мечом). `/` после слова: у `m` основа косвенных падежей (`свиток/свитк:m`), у `f` и `n` родительный множественного (`копьё/копий:n!`).

### `translations/ru/grammar/parts.tsv`

Колонки `kind`, `en`, `ru`, `note`.

| `kind` | `en` | `ru` |
|---|---|---|
| `adj` | прилагательное перед именем | `орочий:p`, `зелёный:a`, `его:0` (не склоняется) или `=` и 4 строки через `;` по 6 форм |
| `suffix` | текст после ` of ` | готовый хвост в родительном падеже |
| `note` | пометка в скобках | перевод в скобках |

### Runtime

`nouns.txt`: ключ, затем `<род> <одушевлённость>`, строка из 6 форм, строка из 6 форм, необязательно `plural: <английская форма>`. `adjectives.txt`: 4 строки (m, f, n, pl) по 6 форм, `*` в винительном означает "как родительный у одушевлённых, иначе как именительный".

## 5. PO

`translations/ru/po/messages.po` и `ui.po`.

```
#. src: You %s %s%s%s%s%s%s
#: crawl-ref/source/melee-attack.cc:3765
msgctxt "messages/combat"
msgid "You hit {0}."
msgstr "Ты бьёшь {0:acc}."
```

- `msgctxt` = `<домен>/<часть>`, домен `messages` или `ui`, часть из `[a-z0-9-]`. Даёт файл `<домен>-<часть>.txt`.
- `#. src:` это якорь: литерал C++, из которого рождается строка. `manual` или `misslog` = якоря нет. По якорю считается покрытие и отслеживается перенос версий.
- `msgid` уникален внутри домена, даже если части разные: движок объединяет все файлы домена.
- В игру попадают только записи с непустым `msgstr`, без `fuzzy` и не устаревшие.
- Новые строки из лога и извлечения кладутся в часть `inbox`.

Команды:

```
tools/extract.py --upstream upstream --out reference/en
tools/po_convert.py po2textdb FILE.po... --out-dir DIR
tools/po_convert.py textdb2po FILE.txt --context messages/combat -o FILE.po
tools/po_convert.py misslog2po miss.log --po-dir translations/ru/po
tools/build_catalogs.py --src translations/ru (--write | --check | --out DAT)
tools/validate.py --src translations/ru [--upstream upstream]
tools/coverage.py --src translations/ru --upstream upstream --out reports/coverage.md
tools/check_upstream.py --lock upstream.lock [--json FILE] [--download DIR]
tools/upgrade.py --from A --to B --from-dir OLD --to-dir NEW --src translations/ru \
                 --patches patches --out reports/upgrade-B.md [--write]
```

Код выхода: 0 успех, 1 ошибка; у `upgrade.py` 2, если не перенёсся хотя бы один патч.

### Описания и базы

`translations/ru/descript/*.txt` и `translations/ru/database/*.txt` в родном формате TextDB игры. Файл заменяет одноимённый upstream-файл целиком.

ASSUMPTION: 23 файла `dat/descript/ru` из upstream в репозиторий не копируются. Сборка берёт их из исходников 0.35.0, а у нас лежат только изменённые. Так обновления чужого перевода приходят сами. Чтобы править файл, скопируйте его из `upstream/crawl-ref/source/dat/descript/ru`.

## 6. Патчи и `upstream.lock`

- Unified diff, пути `a/crawl-ref/source/...` и `b/crawl-ref/source/...`, LF, контекст 3 строки, перед diff одна строка описания.
- Имя `NNNN-имя.patch`, каталог `patches/<версия>/`, порядок в `patches/series` (строки с `#` это комментарии).
- `prepare.sh` применяет `git apply --check --ignore-whitespace`, затем сам патч и проверяет, что файл изменился. При ошибке каталог результата не создаётся.
- `--3way` используется только в `upgrade.py`: там есть общие предки. При сборке нечёткое применение запрещено.

`upstream.lock`, строки `ключ=значение`: `version`, `tag`, `commit`, `tarball_url`, `tarball_sha256`, `ru_revision`.

## 7. `manifest.json`

Адрес: `https://github.com/ZeQuato/dcss-ru/releases/latest/download/manifest.json`. Собирает `tools/make_manifest.py`.

```json
{
  "schema": 1,
  "generated": "2026-12-30T00:00:00Z",
  "versions": [
    {
      "upstream": "0.35.0",
      "ru_revision": 1,
      "channel": "stable",
      "official": {"linux-tiles": {"url": "https://...", "sha256": "<64 hex>", "size": 33855992}},
      "ru_full": {"linux-tiles": {"url": "https://...", "sha256": "<64 hex>", "size": 1}},
      "ru_data": {"url": "https://...", "sha256": "<64 hex>", "size": 1},
      "source": {"url": "https://...", "sha256": "<64 hex>", "size": 1},
      "coverage": {"messages": 0.0, "ui": 0.0, "descript": 0.0}
    }
  ]
}
```

- Ключи платформ: `linux|windows|macos` + `-` + `tiles|console`.
- `schema`, `upstream`, `ru_revision`, `channel` обязательны. `source` обязателен при сборке: без него `make_manifest.py` завершается ошибкой (GPL).
- Лаунчер отбрасывает записи не `stable` или с версией не вида `X.Y.Z`, незнакомые поля игнорирует, незнакомую схему отвергает. Адреса только `https` (`http` разрешён для `127.0.0.1` в тестах).
- Имена файлов релиза `<upstream>-ru<N>`: `dcss-0.35.0-ru1-<платформа>-<режим>.zip`, `dcss-0.35.0-ru1-data.zip` (внутри `dat/`), `dcss-0.35.0-ru1-source.tar.xz`, `manifest.json`, `SHA256SUMS`.
- Официальные пакеты и суммы хранятся в `launcher/official.json`. ASSUMPTION: для Linux взяты compat-пакеты, они запускаются на более старых системах.

## 8. Лаунчер

### Граница ядра

```go
type Core interface {
    Refresh(ctx context.Context) ([]Status, error)
    List() ([]Status, error)
    Install(ctx context.Context, r InstallRequest, p Progress) (*Build, error)
    Launch(r LaunchRequest) error
    Rollback(upstream string, m Mode) error
    Uninstall(upstream string, m Mode, removeSaves bool) error
}
```

Подменяемые части: `Fetcher` (загрузка) и `Runner` (запуск процесса), обе в `core.Config`. Особые ошибки: `ErrNotInstalled`, `ErrNoPrevious`, `ErrUnavailable`, `ErrChecksum`, `ErrNoManifest`. Полные типы: `launcher/internal/core/core.go`.

Окно не обращается к ядру напрямую, только к `model.Model`. Модель вызывает `onChange(View)` из любой горутины, окно переносит отрисовку в свой поток через `fyne.Do`.

### Каталог

Linux `~/.local/share/dcss-ru` (или `$XDG_DATA_HOME/dcss-ru`), Windows `%LOCALAPPDATA%\dcss-ru`, macOS `~/Library/Application Support/dcss-ru`.

```
state.json                      установленные копии, schema 1
manifest.json                   последний удачно полученный манифест
cache/<sha256>                  проверенные загрузки
games/<версия>/<режим>/<копия>  ru<N> или data<N>, текущая и предыдущая
userdata/<версия>/              сохранения и init.txt, общие для копий версии
```

Установка идёт в `.staging-*` и появляется на месте переименованием. При любой ошибке текущая копия не меняется.

Запуск: `crawl -dir <userdata> -rc <userdata>/init.txt -extra-opt-last language=<ru|en>`.

### Командная строка

```
dcss-ru [--root DIR] [--manifest URL|ФАЙЛ] list
        install <версия> [--mode tiles|console] [--data-only]
        launch <версия> [--mode ...] [--lang ru|en]
        update
        rollback <версия> [--mode ...]
        uninstall <версия> [--mode ...] [--remove-saves]
```

`dcss-ru` без команды открывает окно. `dcss-ru-cli` то же без окна и cgo. Код выхода: 0 успех, 1 ошибка, 2 неверные аргументы. Вывод `list`: версия, режим, состояние через табуляцию.

### Окно

Версия (список), режим, язык игры, флажок "Только описания", строка состояния, кнопки "Играть", "Установить", "Обновить", "Откатить", "Удалить", "Проверить версии", "Отмена", индикатор и строка сообщений. Удаление спрашивает подтверждение, сохранения удаляются только по отдельному флажку.

## 9. Лог непереведённых строк

Включается переменной `DCSS_RU_LOG=<файл>`. Дописывается в конец, строка: `<домен>\t<причина>\t<текст>`, домен `message` или `ui`, текст с `\n` и `\\`. Повторы за один запуск не пишутся.

| Причина | Что делать |
|---|---|
| `nokey` | нет ключа: `po_convert.py misslog2po` |
| `noform` | шаблон есть, нет слова в `nouns.tsv` или `parts.tsv` |
| `toowide` | подпись панели не помещается |
