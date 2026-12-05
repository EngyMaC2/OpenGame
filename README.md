# OpenGame Launcher

CLI-лаунчер (с опциональным простым GUI на Tkinter) для офлайн-запуска игр Steam,
которыми вы законно владеете. Лаунчер автоматизирует две открытые утилиты:

* **Steamless** — снимает обёртку SteamStub с `.exe`;
* **Goldberg Steam Emulator** — подменяет `steam_api.dll` / `steam_api64.dll` и
  создаёт локальную конфигурацию Steam;
* команда **`strip`** — объединяет оба шага и добавляет полный офлайн-набор:
  `offline.txt`, `disable_networking.txt`, `disable_overlay.txt`.

> ## ⚠️ Юридический дисклеймер
>
> Проект предназначен **только для игр, которыми пользователь законно владеет**
> (купленных в Steam или полученных официально). Обход технических средств
> защиты (DRM) может нарушать EULA игры, Steam Subscriber Agreement и местное
> законодательство (например, DMCA в США, ст. 1299 ГК РФ и аналогичные нормы).
> **Ответственность за использование полностью лежит на пользователе.**
> Авторы лаунчера не поставляют игры, не помогают получать их бесплатно и не
> обходят серверную проверку лицензии.
>
> **Denuvo не поддерживается.** Steamless работает со SteamStub, а не с Denuvo,
> VMProtect и другими системами. Лаунчер не содержит и не создаёт инструмент
> обхода Denuvo; такие игры нужно запускать только официально через Steam.
>
> Перед первым запуском сохраните резервную копию игры. Лаунчер делает бэкапы
> автоматически, но дополнительная копия не помешает.

---

## Запуск одним файлом

```bat
cd /d D:\OPENGAME
python OpenGame.py
```

Откроется окно со списком игр. Выберите игру и нажмите
**«Подготовить и запустить»** — лаунчер сам:

* найдёт `Steamless-master` и `goldberg_emulator-master` рядом с `OpenGame.py`;
* при необходимости обновит пути в `launcher\config.json`;
* сделает бэкап, установит Goldberg, запустит Steamless;
* запустит игру.

Кнопка **«Полная очистка»** делает то же самое и дополнительно создаёт
`steam_settings\disable_networking.txt` и `steam_settings\disable_overlay.txt`.
Если в `config.json` указан Steam API Check Bypass DLL, он тоже копируется.

Если игры ещё нет в списке, нажмите **«Добавить игру»** и укажите `.exe` и
Steam AppID — запись появится в `launcher\games.json` автоматически.

`OpenGame.py` — тонкая точка входа, весь код лежит в пакете `launcher`.
Если Tkinter недоступен, тот же сценарий работает в консольном меню:

```bat
python OpenGame.py --console
```

В консольном меню полная очистка находится в пункте **5 «Полная очистка
(strip)»**.

---

## Возможности

* Запуск одним файлом `python OpenGame.py`: окно выбора игры и кнопка
  **«Подготовить и запустить»**.
* Автопоиск папок `Steamless-master` и `goldberg_emulator-master` рядом с
  проектом; при необходимости `config.json` обновляется сам.
* Добавление игры через GUI: выбор `.exe`, название и AppID без ручного
  редактирования `games.json`.
* Рекурсивный поиск `Steamless.CLI.exe` внутри `Steamless-master` — путь может
  отличаться в зависимости от версии сборки (`bin\Release\net8.0`,
  `bin\Release\net6.0`, `bin\Debug\net6.0` и т. д.). Выбирается Release-сборка
  с более новым target framework.
* Автоматический поиск `steam_api64.dll` / `steam_api.dll` (и
  `steamclient64.dll` / `steamclient.dll`) внутри `goldberg_emulator-master`.
* Определение разрядности игры по PE-заголовку `.exe`, а при невозможности —
  по уже лежащим в папке DLL. 32-битные игры получают x86-файлы Goldberg,
  64-битные — x64.
* Бэкап оригинальных DLL, `.exe`, `steam_appid.txt`, offline/disable-файлов и
  bypass DLL перед любыми изменениями.
* Создание `steam_appid.txt`, папки `steam_settings` и пустого
  `steam_settings\offline.txt`.
* Команда `strip`: Steamless + Goldberg + `offline.txt` +
  `disable_networking.txt` + `disable_overlay.txt` за один запуск.
* Опциональный Steam API Check Bypass: если игра проверяет целостность DLL,
  укажите путь к proxy-DLL в `config.json`, и `strip --bypass` скопирует её
  рядом с `.exe`.
* Запуск Steamless с корректной обработкой кодов возврата: сообщение
  «файл не защищён» не считается фатальной ошибкой.
* Команды `prepare`, `strip`, `run`, `restore`, массовые `prepare-all`,
  `run-all`, `restore-all`, диагностика `doctor` и GUI `gui`.
* Логирование в консоль и в `launcher\logs\app.log` (ротация 5 МБ × 5 файлов).
* Тесты на `pytest` с `tmp_path` и моками `subprocess.run` — реальный
  Steamless в тестах не запускается.

---

## Требования

* Windows 10/11 (лаунчер запускает Windows-игры и Windows-утилиты).
* Python 3.10 или новее. На Windows удобно использовать `py -3.10`.
* Собранный **Steamless** (папка `D:\OPENGAME\Steamless-master`).
* Собранный **Goldberg Emulator** (папка
  `D:\OPENGAME\goldberg_emulator-master`).
* Установленная игра, которой вы владеете.
* Tkinter — только для GUI. В официальном Python для Windows он входит в
  комплект.

Лаунчер не требует сторонних Python-пакетов во время работы. `pytest` нужен
только для тестов.

---

## Структура проекта

```
D:\OPENGAME\
├─ OpenGame.py           # один файл для запуска приложения
├─ launcher\
│  ├─ __init__.py
│  ├─ __main__.py
│  ├─ app.py             # автозапуск, автопоиск путей, консольное меню
│  ├─ autodetect.py      # поиск Steamless-master и goldberg_emulator-master
│  ├─ cli.py             # argparse-команды
│  ├─ config.py          # config.json и games.json
│  ├─ errors.py          # понятные пользователю исключения
│  ├─ goldberg.py        # поиск DLL, установка эмулятора
│  ├─ gui.py             # лёгкий Tkinter GUI
│  ├─ logging_setup.py   # консоль + файл лога
│  ├─ runner.py          # prepare / strip / run / restore
│  ├─ steamless.py       # поиск и запуск Steamless
│  ├─ utils.py           # общие помощники
│  ├─ config.json        # глобальные настройки
│  ├─ games.json         # список игр
│  ├─ backups\           # бэкапы (создаётся автоматически)
│  └─ logs\              # app.log (создаётся автоматически)
├─ tests\
│  ├─ conftest.py
│  ├─ helpers.py
│  ├─ test_app.py
│  ├─ test_autodetect.py
│  ├─ test_cli.py
│  ├─ test_config.py
│  ├─ test_goldberg.py
│  ├─ test_runner.py
│  ├─ test_steamless.py
│  └─ test_strip.py
├─ requirements.txt
├─ pyproject.toml
└─ README.md
```

`launcher` — это Python-пакет. Команды `python -m launcher ...` нужно выполнять
из корня `D:\OPENGAME`, иначе Python не найдёт пакет. Если запускаете из другой
папки, добавьте корень в `PYTHONPATH`:

```bat
set PYTHONPATH=D:\OPENGAME
python -m launcher list
```

---

## Установка

```bat
cd /d D:\OPENGAME

:: (необязательно) виртуальное окружение
py -3.10 -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
```

Для работы достаточно стандартной библиотеки. `pip install` нужен только чтобы
поставить `pytest` для тестов.

Запустите приложение:

```bat
python OpenGame.py
```

Проверьте, что утилиты собраны:

```bat
python -m launcher doctor
```

`doctor` покажет, какие пути найдены, где лежит `Steamless.CLI.exe` и какие DLL
Goldberg обнаружены.

---

## Настройка `launcher\config.json`

Файл создаётся автоматически при первом запуске, но его можно заполнить
вручную. Значения по умолчанию:

```json
{
  "steamless_dir": "D:\\OPENGAME\\Steamless-master",
  "goldberg_dir": "D:\\OPENGAME\\goldberg_emulator-master",
  "backup_dir": "D:\\OPENGAME\\launcher\\backups",
  "log_dir": "D:\\OPENGAME\\launcher\\logs",
  "games_file": "games.json",
  "steamless_timeout": 180,
  "steam_api_bypass_dll": "",
  "steam_api_bypass_name": "version.dll"
}
```

При запуске `OpenGame.py` лаунчер проверяет эти пути. Если папка не найдена или
в ней нет нужных файлов, он ищет каталоги с `steamless`/`goldberg` в имени рядом
с `OpenGame.py` (до трёх уровней вложенности) и обновляет `config.json`. Поэтому
в типичном случае `D:\OPENGAME\Steamless-master` и
`D:\OPENGAME\goldberg_emulator-master` ничего заполнять не нужно.

| Параметр | Обязателен | Описание |
|---|---|---|
| `steamless_dir` | да | Папка, внутри которой рекурсивно ищется `Steamless.CLI.exe`. |
| `goldberg_dir` | да | Папка, внутри которой ищутся `steam_api*.dll` и `steamclient*.dll`. |
| `backup_dir` | да | Куда складывать бэкапы. Может быть внутри `launcher`. |
| `log_dir` | да | Куда писать `app.log`. |
| `games_file` | нет | Путь к `games.json`. По умолчанию рядом с `config.json`. |
| `steamless_timeout` | нет | Таймаут Steamless в секундах (по умолчанию 180). |
| `steam_api_bypass_dll` | нет | Путь к пользовательской proxy-DLL Steam API Check Bypass. Пусто — bypass не используется. |
| `steam_api_bypass_name` | нет | Имя, под которым proxy-DLL копируется в игру (по умолчанию `version.dll`). |

`steam_api_bypass_dll` нужен только для «капризных» игр, которые проверяют
размер или хеш `steam_api64.dll`. Утилиту обхода нужно подготовить отдельно;
лаунчер только копирует указанный DLL в папку игры и возвращает его в бэкап при
`restore`. Имя не может совпадать с `steam_api*.dll` или `steamclient*.dll`,
чтобы не перезаписать Goldberg.

Особенности:

* В JSON обратные слэши нужно удваивать: `D:\\OPENGAME\\...`.
* Относительные пути разрешаются относительно папки, где лежит `config.json`.
* Поддерживаются переменные окружения: `%OPENGAME_TOOLS%` и `${OPENGAME_TOOLS}`.
* Неизвестные ключи игнорируются, отсутствующие — берутся из значений по
  умолчанию.

---

## Настройка `launcher\games.json`

Формат — объект с массивом `games` (также поддерживается просто массив верхнего
уровня):

```json
{
  "games": [
    {
      "name": "Example Game",
      "game_dir": "D:\\Games\\Example Game",
      "exe": "ExampleGame.exe",
      "app_id": 480,
      "engine": "unity",
      "use_steamless": true,
      "use_goldberg": true
    },
    {
      "name": "Another Game",
      "game_dir": "D:\\Games\\Another Game",
      "exe": "bin\\AnotherGame.exe",
      "app_id": 1234560,
      "engine": "unreal",
      "use_steamless": false,
      "use_goldberg": true
    }
  ]
}
```

| Поле | Обязательно | Описание |
|---|---|---|
| `name` | да | Уникальное имя игры. По нему работают все команды. |
| `game_dir` | да | Папка с игрой. Может быть абсолютной или относительной. |
| `exe` | да | Имя `.exe` внутри `game_dir`. Можно указать подпапку: `bin\\Game.exe`. Абсолютные пути и `..` запрещены. |
| `app_id` | да | Числовой Steam AppID. Его видно в URL страницы игры в Steam. |
| `engine` | нет | `unity`, `unreal`, `godot`, `gamemaker`, `other`, `unknown`. Справочная информация. |
| `use_steamless` | нет | Запускать ли Steamless (по умолчанию `true`). |
| `use_goldberg` | нет | Устанавливать ли Goldberg и создавать локальный конфиг (по умолчанию `true`). |

Имена игр должны быть уникальны без учёта регистра. Регистр в командах тоже не
важен: `prepare "test game"` найдёт `Test Game`.

Если `use_steamless` выключен, `.exe` не трогается. Если выключен
`use_goldberg`, DLL и файлы конфигурации Steam не создаются.

---

## Быстрый старт

1. Соберите Steamless (Release):

   ```bat
   cd /d D:\OPENGAME\Steamless-master
   dotnet build Steamless.CLI\Steamless.CLI.csproj -c Release
   ```

2. Соберите Goldberg под x64 и/или x86. В его папке `release` должны появиться
   `steam_api64.dll`, `steamclient64.dll` (и/или 32-битные версии).

3. Запустите приложение:

   ```bat
   cd /d D:\OPENGAME
   python OpenGame.py
   ```

4. Если список игр пуст, нажмите **«Добавить игру»**, выберите `.exe` и укажите
   Steam AppID. Запись сохранится в `launcher\games.json`.

5. Выберите игру и нажмите **«Подготовить и запустить»**. Лаунчер сам сделает
   бэкап, установит Goldberg, запустит Steamless и откроет игру.

6. При необходимости проверьте окружение и список из консоли:

   ```bat
   python -m launcher doctor
   python -m launcher list
   ```

7. Ручной сценарий через CLI тоже доступен:

   ```bat
   python -m launcher prepare "Example Game"
   python -m launcher run "Example Game"
   ```

   Для полного офлайн-набора с `disable_networking.txt` и
   `disable_overlay.txt`:

   ```bat
   python -m launcher strip "Example Game"
   python -m launcher run "Example Game"
   ```

Если что-то пошло не так — верните оригиналы:

```bat
python -m launcher restore "Example Game"
```

---

## Команды

Все команды выполняются из `D:\OPENGAME`.

### `list`

Показывает игры, AppID, движок, статус подготовки и включённые утилиты.

```bat
python -m launcher list
python -m launcher -v list
```

`-v` дополнительно печатает папки игр.

### `prepare <имя>`

Полная подготовка игры. Имя можно писать без кавычек, если оно состоит из
нескольких слов:

```bat
python -m launcher prepare "Example Game"
python -m launcher prepare Example Game
python -m launcher prepare "Example Game" --force
python -m launcher prepare "Example Game" --full-offline
python -m launcher prepare "Example Game" --bypass
```

`--force` повторно запускает Steamless, даже если манифест говорит, что `.exe`
уже распакован. `--full-offline` сразу создаёт `disable_networking.txt` и
`disable_overlay.txt` (то же, что `strip`, без отдельной команды). `--bypass`
копирует Steam API Check Bypass DLL из `config.json`.

Что происходит по шагам:

1. Проверяется `game_dir` и наличие `.exe` (регистр имени не важен).
2. Оригинальный `.exe` копируется в
   `backups\<slug>\original\<имя>.exe` и переименовывается в
   `<имя>.exe.bak` в папке игры.
3. Определяется разрядность, находятся нужные DLL Goldberg.
4. Оригинальные `steam_api*.dll`, `steam_appid.txt` и
   `steam_settings\offline.txt` (если были) копируются в бэкап.
5. DLL Goldberg копируются в папку игры.
6. Создаются `steam_appid.txt` с AppID и `steam_settings\offline.txt`.
7. Если `use_steamless=true`, находится `Steamless.CLI.exe` и запускается на
   `<имя>.exe.bak`. Файл `*.unpacked.exe` или `*_unpacked.exe` становится
   основным `.exe`. Ненулевой код возврата Steamless не считается ошибкой:
   скорее всего, файл не защищён SteamStub.
8. В `backups\<slug>\manifest.json` записывается состояние: какие файлы
   созданы, какие сохранены, распакован ли `.exe`.

Если Steamless не найден, `prepare` завершится понятной ошибкой **до** изменения
файлов игры. Если Steamless запустился, но не создал выходной файл (например,
`.exe` не защищён SteamStub), подготовка продолжится: в логе будет
предупреждение, а основным останется оригинальный `.exe`.

### `strip <имя>`

Полная офлайн-очистка игры от зависимостей Steam. Команда делает всё, что
`prepare`, и дополнительно включает жёсткий офлайн-режим:

1. Steamless снимает SteamStub с `.exe` (если `use_steamless=true`).
2. Goldberg заменяет `steam_api64.dll` / `steam_api.dll` и `steamclient*.dll`.
3. Создаются `steam_appid.txt` и папка `steam_settings` с файлами:
   * `offline.txt` — офлайн-режим Goldberg;
   * `disable_networking.txt` — отключает сетевые функции эмулятора;
   * `disable_overlay.txt` — отключает оверлей.
4. Если указан `--bypass`, копируется Steam API Check Bypass DLL из
   `steam_api_bypass_dll` (по умолчанию под именем `version.dll`).
5. Всё, что было заменено или создано, фиксируется в `manifest.json`; `restore`
   вернёт оригиналы и удалит созданные файлы.

```bat
python -m launcher strip "Example Game"
python -m launcher strip "Example Game" --force
python -m launcher strip "Example Game" --bypass
```

`--force` повторно запускает Steamless. `--bypass` требует, чтобы
`steam_api_bypass_dll` в `config.json` указывал на существующий DLL. Если
`use_goldberg=false`, команда завершится ошибкой: без эмулятора офлайн-флаги не
имеют смысла.

Denuvo, VMProtect и подобные системы `strip` не обходит. Для игр с Denuvo
используйте только официальный запуск через Steam.

После `strip` закройте Steam и запустите игру через
`python -m launcher run "Example Game"` или напрямую `.exe`. Если игра проверяет
целостность `steam_api64.dll` и отказывается стартовать, укажите совместимый
Steam API Check Bypass DLL в `steam_api_bypass_dll` и повторите
`strip --bypass`. Полностью «невидимой» для любых проверок лаунчер быть не может:
некоторые игры требуют дополнительные файлы Goldberg в `steam_settings`.

### `run <имя>`

Запускает игру, только если она подготовлена. Рабочая директория — `game_dir`,
в окружение добавляются `SteamAppId` и `SteamGameId`.

```bat
python -m launcher run "Example Game"
python -m launcher run "Example Game" --wait
```

Без `--wait` лаунчер сразу возвращает управление и печатает PID. С `--wait`
он ждёт завершения игры и показывает код возврата.

### `restore <имя>`

Возвращает оригинальные DLL и `.exe`, удаляет созданные лаунчером файлы,
предварительно сохраняя их копии в `backups`.

```bat
python -m launcher restore "Example Game"
```

После `restore` манифест помечается как неактивный. Повторный `prepare`
снова подготовит игру.

### Массовые команды

```bat
python -m launcher prepare-all
python -m launcher prepare-all --force
python -m launcher run-all
python -m launcher run-all --wait
python -m launcher restore-all
```

Ошибка на одной игре не останавливает обработку остальных. В конце печатается
сводка «успешно / с ошибками». Код возврата `1`, если хотя бы одна игра не
обработалась.

### `doctor`

Проверяет `config.json`, наличие папок, `Steamless.CLI.exe`, DLL Goldberg для
x64/x86, читаемость `games.json` и статус игр.

```bat
python -m launcher doctor
```

Коды возврата: `0` — критичных проблем нет, `1` — что-то не найдено.

### `gui`

Простой Tkinter-интерфейс: список игр, кнопка **«Подготовить и запустить»**,
а также «Запустить», «Подготовить», «Полная очистка», «Восстановить»,
«Добавить игру» и панель лога. «Полная очистка» вызывает `strip` и создаёт
`disable_networking.txt` / `disable_overlay.txt`; если в `config.json` задан
bypass DLL, он тоже копируется. Кнопка «Добавить игру» открывает выбор `.exe`,
спрашивает название и AppID и сама дописывает запись в `games.json`.

```bat
python OpenGame.py
```

То же окно можно открыть через CLI:

```bat
python -m launcher gui
```

GUI выполняет операции в фоновом потоке, поэтому окно не зависает. Если Tkinter
не установлен или нет дисплея, `OpenGame.py` автоматически переходит в
консольное меню (`python OpenGame.py --console`).

### Глобальные параметры

```bat
python -m launcher --config D:\path\to\config.json list
python -m launcher -v prepare "Example Game"
python -m launcher --version
```

`--config` должен идти **до** названия команды.

---

## Бэкапы и восстановление

Для каждой игры создаётся папка:

```
backups\<slug>\
├─ manifest.json
├─ original\
│  ├─ Game.exe
│  ├─ steam_api64.dll
│  ├─ steam_appid.txt              (если был до подготовки)
│  ├─ steam_settings\offline.txt   (если был до подготовки)
│  ├─ steam_settings\disable_networking.txt  (если был)
│  ├─ steam_settings\disable_overlay.txt     (если был)
│  └─ version.dll                  (если был; имя зависит от bypass)
└─ replaced\
   └─ 20261205-162000-prepare\
      └─ ...                        (что было заменено/удалено позже)
```

`slug` — безопасное имя вида `Example_Game-1a2b3c4d`, чтобы разные игры не
пересекались.

При `restore`:

* оригинальные DLL и `.exe` копируются обратно;
* текущий (модифицированный) `.exe` и другие заменяемые файлы сначала
  сохраняются в `replaced\...`;
* созданные лаунчером `steam_appid.txt`, `steam_settings\offline.txt`,
  `disable_networking.txt`, `disable_overlay.txt` и bypass DLL перемещаются в
  бэкап, пустая папка `steam_settings` удаляется (если в ней нет
  пользовательских файлов);
* `.exe.bak` удаляется только если оригинал уже лежит в `original\`;
* `manifest.json` получает `"prepared": false` и отметку `restored_at`.

Бэкапы автоматически не удаляются. Когда убедитесь, что игра работает, их можно
удалить вручную.

---

## Логирование

* Консоль: уровень `INFO`, с `-v` — `DEBUG`.
* Файл: `launcher\logs\app.log`, UTF-8, уровень `DEBUG`, ротация при 5 МБ,
  хранится 5 файлов.
* Формат: `дата | уровень | модуль | сообщение`.

Пример:

```
2026-12-05 16:20:01 | INFO     | launcher.runner | === Подготовка игры 'Example Game' ===
2026-12-05 16:20:01 | INFO     | launcher.goldberg | Установлен Goldberg steam_api64.dll (архитектура x64).
2026-12-05 16:20:02 | INFO     | launcher.steamless | Steamless создал распакованный файл: ...\Game.unpacked.exe
```

Если папка логов недоступна для записи, лаунчер предупредит и продолжит работу
только с консольным выводом.

---

## Тесты

```bat
cd /d D:\OPENGAME
python -m pytest -q
```

Что проверяется:

* создание и слияние `config.json`, относительные пути, переменные окружения;
* чтение `games.json`, валидация полей, поиск игры без учёта регистра;
* поиск Release-сборки Steamless и обоих вариантов имени выходного файла;
* поиск DLL Goldberg, определение x86/x64 по PE-заголовку;
* бэкап и замена DLL, создание `steam_appid.txt` и `offline.txt`;
* `strip`: `disable_networking.txt`, `disable_overlay.txt`, опциональный bypass
  DLL и восстановление всех созданных файлов;
* полный цикл `prepare` → `run` → `restore`, идемпотентность, `--force`,
  ошибки отсутствующих путей;
* CLI-команды и коды возврата.

Тесты используют `tmp_path` и подменяют `subprocess.run`, поэтому реальный
Steamless не запускается и игры не изменяются.

---

## Диагностика проблем

### «Папка Steamless не найдена» / «не найден Steamless.CLI.exe»

* Проверьте `steamless_dir` в `config.json`.
* Соберите CLI-проект: `dotnet build Steamless.CLI\Steamless.CLI.csproj -c Release`.
* Убедитесь, что файл действительно называется `Steamless.CLI.exe` (регистр не
  важен).
* Запустите `python -m launcher doctor`.

### «В папке Goldberg не найден steam_api64.dll»

* Соберите Goldberg в конфигурации Release под нужную разрядность.
* В папке `release` (или другой подпапке) должны быть `steam_api64.dll`,
  `steamclient64.dll` и/или 32-битные версии.
* Проверьте `goldberg_dir`.
* `doctor` покажет, что именно найдено для x64 и x86.

### `PermissionError` / «Нет прав на запись»

* Закройте игру и Steam.
* Не запускайте подготовку для игры, которая сейчас работает.
* Антивирус или Defender могут блокировать запись DLL — проверьте журнал
  защиты. Не отключайте антивирус без понимания рисков.
* Игры в `Program Files` могут требовать прав администратора. Лучше держать
  игры в отдельной папке, например `D:\Games`.

### Steamless вернул ненулевой код

Это нормально, если `.exe` не защищён SteamStub или уже распакован. Лаунчер
логирует предупреждение и продолжает. Если игра не запускается, проверьте
`launcher\logs\app.log` и вывод Steamless.

### Игра не запускается после `prepare`

* Проверьте, что установлены зависимости игры (Visual C++ Redistributable,
  DirectX и т. п.).
* Убедитесь, что разрядность Goldberg совпадает с игрой (`doctor`, поле
  `architecture` в манифесте).
* Некоторые игры требуют дополнительные файлы Goldberg в `steam_settings`
  (`configs.app.ini`, `steam_interfaces.txt` и др.) — их нужно добавлять
  вручную.
* Denuvo и другие DRM не поддерживаются.
* Запустите с `--wait`, чтобы увидеть код возврата, и посмотрите лог.

### Игра не запускается после `strip`

* Сначала проверьте те же пункты, что и для `prepare`.
* Убедитесь, что в `steam_settings` лежат `offline.txt`,
  `disable_networking.txt`, `disable_overlay.txt`.
* Если игра проверяет хеш `steam_api64.dll`, настройте
  `steam_api_bypass_dll` и повторите `strip --bypass`.
* `doctor` покажет, найден ли bypass DLL.
* Полного сокрытия следов Steam не гарантируется: некоторые игры требуют
  дополнительные файлы Goldberg или правки `steam_settings`.

### «Игра не подготовлена»

Сначала выполните `prepare`. После `restore` статус снова становится
«не подготовлена».

### `python -m launcher` не находит модуль

Запускайте из `D:\OPENGAME` либо задайте `PYTHONPATH=D:\OPENGAME`.

### Неверный AppID

AppID — число из URL страницы игры в Steam:
`https://store.steampowered.com/app/1234560/`. Исправьте `games.json` и
повторите `prepare`. Старый `steam_appid.txt` будет перезаписан, а его
предыдущая версия попадёт в бэкап.

---

## Ограничения

* **Denuvo не поддерживается.** Также не поддерживаются VMProtect, Arxan и
  другие DRM, не являющиеся SteamStub.
* Steamless умеет снимать только SteamStub; некоторые новые варианты могут
  быть не поддержаны версией Steamless.
* Goldberg не гарантирует работу онлайн-функций, мультиплеера, Steam Cloud,
  достижений на серверах Steam и покупок. Это офлайн-эмуляция.
* Лаунчер не скачивает игры, не подбирает AppID и не обходит серверную
  авторизацию.
* Автоматической установки DLC нет: конфигурация Goldberg при необходимости
  правится вручную.
* Проект рассчитан на Windows, потому что игры и утилиты — Windows-бинарники.

---

## Безопасность и ответственность

* Лаунчер не удаляет файлы игры безвозвратно: перед заменой или удалением
  делается копия в `backup_dir`.
* Не передавайте папку `backups` третьим лицам: в ней лежат копии файлов игры.
* Используйте только официальные сборки Steamless и Goldberg из их репозиториев.
* Проект предоставляется «как есть», без гарантий. Все риски, включая потерю
  данных и нарушение EULA, несёт пользователь.
* Ещё раз: **используйте только для игр, которые вы законно купили.**
