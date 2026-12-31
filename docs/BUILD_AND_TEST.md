# Сборка и тесты

Все команды выполняются из корня репозитория. Если файлы разложены из единого текста или залиты через API, права на запуск теряются, верните их один раз (в CI скрипты вызываются через bash):

```
chmod +x scripts/*.sh scripts/*.py tools/*.py
git add --chmod=+x scripts/*.sh scripts/*.py tools/*.py
```

## 1. Зависимости

### Debian 13, Debian 12, Ubuntu (сборочный компьютер)

```
sudo apt install git curl xz-utils ca-certificates build-essential pkg-config \
  libncursesw5-dev bison flex libsqlite3-dev libz-dev \
  python3 python3-yaml python-is-python3 gettext
# игра в режиме tiles
sudo apt install libsdl2-dev libsdl2-image-dev libsdl2-mixer-dev libfreetype6-dev libpng-dev
# окно лаунчера; Go 1.22 или новее
sudo apt install libgl-dev libegl-dev libx11-dev libxcursor-dev libxrandr-dev \
  libxinerama-dev libxi-dev libxxf86vm-dev libxkbcommon-dev libwayland-dev
```

Пакет `build-essential` ставит недостающий `g++`. Программа `zip` не нужна, архивы делает `tools/mkzip.py`. Lua 5.1 и PCRE входят в архив исходников DCSS.

### CachyOS (Arch). UNVERIFIED: список не проверялся

```
sudo pacman -S --needed base-devel git curl python python-yaml gettext bison flex ncurses sqlite \
  sdl2 sdl2_image sdl2_mixer freetype2 libpng go libglvnd libx11 libxcursor libxrandr \
  libxinerama libxi libxxf86vm libxkbcommon wayland
```

## 2. Сборка игры

### Linux

```
scripts/fetch-upstream.sh             # исходники 0.35.0, проверка sha256
scripts/build-linux.sh console        # dist/tree-linux-console/crawl-ref/source/crawl
scripts/build-linux.sh tiles          # dist/tree-linux-tiles/crawl-ref/source/crawl
```

Скрипт сам вызывает `scripts/prepare.sh <дерево>`, если дерева нет. После правки перевода пересобирать игру не нужно:

```
python3 tools/build_catalogs.py --src translations/ru --out dist/tree-linux-console/crawl-ref/source/dat
```

После правки `engine/` или `patches/` удалите дерево в `dist/` и соберите заново.

### Windows. UNVERIFIED

MSYS2, окно MINGW64:

```
pacman -S --needed git make bison flex perl python python-yaml curl mingw-w64-x86_64-gcc mingw-w64-x86_64-pkgconf
scripts/fetch-upstream.sh
scripts/build-windows.sh tiles
```

Запасной путь, Visual Studio: `scripts/prepare.sh dist/tree-msvc`, затем инструкция MSVC из `crawl-ref/INSTALL.md`. Файлы движка уже внесены в проект.

### macOS. UNVERIFIED

```
xcode-select --install
python3 -m pip install pyyaml
scripts/fetch-upstream.sh
scripts/build-macos.sh tiles
```

## 3. Сборка лаунчера

```
cd launcher
go mod tidy                                   # один раз, создаёт go.sum
go build -o ../dist/dcss-ru ./cmd/dcss-ru     # окно, нужен cgo
CGO_ENABLED=0 go build -o ../dist/dcss-ru-cli ./cmd/dcss-ru-cli
```

## 4. Релиз

```
scripts/package.sh linux console dist/tree-linux-console
scripts/package.sh linux tiles dist/tree-linux-tiles
scripts/release.sh                            # dist/release: исходники, данные, manifest.json, SHA256SUMS
```

В CI: тег `0.35.0-ru1`, равный `upstream.lock`, создаёт черновик релиза.

## 5. Тест-план

| Тест | Команда | Ожидается |
|---|---|---|
| Модули движка | `make -C engine test` | `units: 125 проверок, ошибок 0` |
| Фразы 8.2 и пограничные | та же команда | `phrases: 58 проверок, ошибок 0` |
| Каталоги актуальны | `python3 tools/build_catalogs.py --src translations/ru --check` | код 0 |
| Валидация переводов | `python3 tools/validate.py --src translations/ru --upstream upstream` | `ошибок: 0` |
| Инструменты, перенос версии, prepare | `python3 -m unittest discover -s tools/tests -v` | `Ran 26 tests`, `OK`; без gettext тесты переноса пропускаются |
| Ядро, модель, командная строка | `cd launcher && go test ./internal/core ./internal/model` | `ok` дважды |
| Настоящие официальные пакеты | `DCSS_RU_REAL_PACKAGES=<каталог> go test -run Real -v ./internal/core` | найдены бинарник и `dat/` для трёх ОС |
| Окно | `cd launcher && go test ./internal/ui` | `ok`, экран не нужен |
| Игра в псевдотерминале | `python3 scripts/smoke.py dist/tree-linux-console/crawl-ref/source/crawl` | 8 строк `ok` |
| Лаунчер целиком | `python3 scripts/e2e_launcher.py dist/dcss-ru-cli dist/release --official` | `e2e: ok` |

Числа проверок растут вместе с фикстурами, важен ноль ошибок.

### Что проверяют фикстуры

`engine/tests/fixtures/phrases.tsv`, три колонки: английский, русский, цель. Там все строки раздела 8.2, частицы буфера с тегами, повторы, уникальные монстры, `something`, числа, отрицание, надписи игрока, неизвестные слова и фразы из лога настоящей партии. Одинаковые первые две колонки означают "должен остаться английский". Новая ошибка перевода сначала попадает сюда.

### Что проверяет smoke

Первый запуск: панель, сообщение и описание на русском, сохранение и нормальный выход. Второй запуск того же персонажа с `language=en`: в потоке вывода нет ни одной русской буквы, то есть история в сохранении английская.

### Лог пропусков

```
DCSS_RU_LOG=/tmp/miss.log dist/tree-linux-console/crawl-ref/source/crawl -dir /tmp/dcss-test
sort /tmp/miss.log | cut -f1,2 | uniq -c
```

## 6. CI

| Файл | Когда | Что делает |
|---|---|---|
| `ci.yml` | push в main, pull request | данные, движок, сборки Linux в Debian 12 и smoke, Windows и macOS без блокировки, лаунчер на трёх ОС |
| `upgrade.yml` | раз в сутки | новая стабильная версия: перенос патчей и строк, отчёт, issue |
| `release.yml` | тег `*-ru*` | сборка, smoke, черновик релиза |

UNVERIFIED: сами workflow на GitHub не запускались, проверен только синтаксис YAML и команды, которые они вызывают на Linux.

### Эталонные партии (golden-тесты)

Проверка регрессий на фиксированных сидах и сценариях (console 80x24, `language=ru` и `language=en`):

```bash
python3 scripts/golden.py dist/tree-linux-console/crawl-ref/source/crawl
```

Обновление эталонов в `tests/golden/` выполняется только явным флагом `--update` после проверки diff:

```bash
python3 scripts/golden.py dist/tree-linux-console/crawl-ref/source/crawl --update
```
