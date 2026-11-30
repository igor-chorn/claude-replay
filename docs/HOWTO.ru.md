# HOWTO

Все команды выполняются из корня репозитория, если не сказано иное.
`<run-id>` — имя каталога запуска в `logs/`, например `20261130T100743Z-A1`.

## Как посмотреть дамп

Дамп — один файл на запуск: `logs/<run-id>/flows.mitm`. В нём всё, что прошло
через прокси: каждый запрос и каждый ответ целиком, в том виде, в каком они
шли по сети. Других копий нет.

Список дампов:

```bash
ls -lh logs/*/flows.mitm
```

Список потоков в дампе (`-n` — не поднимать прокси, `-r` — читать файл):

```bash
uv run mitmdump -nr logs/<run-id>/flows.mitm
```

На каждый поток печатаются две строки: метод с URL и статус с размером ответа.

Только нужные потоки — фильтр последним аргументом:

```bash
uv run mitmdump -nr logs/<run-id>/flows.mitm "~u /v1/messages"
uv run mitmdump -nr logs/<run-id>/flows.mitm "~d api.anthropic.com & ~m POST"
uv run mitmdump -nr logs/<run-id>/flows.mitm "~c 400"
```

| Фильтр | Отбирает по |
|---|---|
| `~u <regex>` | URL |
| `~d <regex>` | домену |
| `~m <метод>` | методу |
| `~c <код>` | статусу ответа |

Сколько показывать — `--flow-detail N`:

| N | Что печатается |
|---|---|
| 0 | ничего |
| 1 | строка запроса и статус (по умолчанию) |
| 2 | то же и заголовки запроса и ответа |
| 3 | то же и тела; длинное тело обрезается с пометкой `(cut off)` |
| 4 | то же и тела целиком |

```bash
uv run mitmdump -nr logs/<run-id>/flows.mitm --flow-detail 2 "~u /v1/messages"
uv run mitmdump -nr logs/<run-id>/flows.mitm --flow-detail 4 "~u /v1/messages" | less
```

**Начиная с уровня 2 на экран выводится токен из заголовка `authorization`.**
Этот вывод никуда не копируйте и не сохраняйте вне `logs/`.

Тела на уровнях 3 и 4 показаны в читаемом виде: сжатие снято, JSON
отформатирован. Это не те байты, что лежат в дампе. Точные байты — в разделе
«Как сохранить тела в файлы».

То же в браузере, с поиском и переключением вида тела:

```bash
uv run mitmweb -n -r logs/<run-id>/flows.mitm
```

## Как увидеть ответ модели

Ответ на `/v1/messages` — поток событий SSE. В дампе он лежит сжатым gzip,
как пришёл от сервера; mitmproxy распаковывает его при показе.

Весь обмен, ответ — в самом конце вывода:

```bash
uv run mitmdump -nr logs/<run-id>/flows.mitm --flow-detail 4 "~u /v1/messages" | tail -n 40
```

Только поток событий ответа, без запроса и заголовков:

```bash
uv run python -c '
import sys
from mitmproxy import io
for f in io.FlowReader(open(sys.argv[1], "rb")).stream():
    if f.request.path.startswith("/v1/messages"):
        print(f.response.text)
' logs/<run-id>/flows.mitm
```

Только текст, который написала модель (та же команда, плюс сборка текста из
событий):

```bash
uv run python -c '
import sys
from mitmproxy import io
for f in io.FlowReader(open(sys.argv[1], "rb")).stream():
    if f.request.path.startswith("/v1/messages"):
        print(f.response.text)
' logs/<run-id>/flows.mitm \
  | grep "^data: " | cut -c7- \
  | jq -rj 'select(.type == "content_block_delta") | .delta.text // empty'; echo
```

Для сверки — тот же текст глазами самого CLI:

```bash
jq -r 'select(.type == "result").result' logs/<run-id>/steps/01/stdout.jsonl
```

## Как сохранить тела в файлы

Команда кладёт рядом с дампом тело запроса и тело ответа каждого обращения к
`/v1/messages`, байт в байт как в дампе:

```bash
uv run python -c '
import pathlib, sys
from mitmproxy import io
out = pathlib.Path(sys.argv[1]).parent
for n, f in enumerate(io.FlowReader(open(sys.argv[1], "rb")).stream(), 1):
    if f.request.path.startswith("/v1/messages"):
        (out / f"flow{n}.request.json").write_bytes(f.request.raw_content)
        (out / f"flow{n}.response.sse.gz").write_bytes(f.response.raw_content)
' logs/<run-id>/flows.mitm
```

`n` — номер потока, тот же, что в первой колонке `inventory`. Посмотреть:

```bash
jq . logs/<run-id>/flow<n>.request.json | less
gunzip -c logs/<run-id>/flow<n>.response.sse.gz
```

Отдельный маленький дамп только с обращениями к модели (его так же читают
`mitmdump -nr` и `mitmweb`):

```bash
uv run mitmdump -nr logs/<run-id>/flows.mitm -w logs/<run-id>/inference.mitm "~u /v1/messages"
```

Все эти файлы содержат токен или полный текст запроса. Держите их внутри
`logs/`.

## Обзор запуска без секретов

```bash
uv run tools/inventory logs/<run-id>
```

Печатает таблицу потоков с классами, имена заголовков, сводку по
`/v1/messages`, сверку с выводом CLI и разбор журнала прокси: сбои
TLS-рукопожатия (трафик, который в дамп не попал) и все нестандартные строки.
Значений заголовков и текста тел в выводе нет. Код выхода 0 — проблем нет,
1 — есть, они перечислены в конце в разделе `Problems`.

## Категории, кейсы и сценарии

- **Категория** — вид взаимодействия: A (простой диалог без инструментов), B, …
- **Кейс** — один промпт внутри категории: A1, A2, …
- **Сценарий** — несколько кейсов в одном сеансе, например `A1-A5`. Первый
  кейс начинает новый сеанс, каждый следующий продолжает его через `--resume`.
- **Запуск** — одна запись кейса или сценария: один каталог в `logs/`.

Тексты промптов и состав сценариев заданы в `cases/<категория>.toml`
(сейчас это `cases/A.toml`). Эти файлы — часть плана, их ведёт планирующий чат.
В командной строке текст промпта не набирают: `run_case` берёт его из файла
по имени.

Что определено:

```bash
uv run tools/run_case --list
```

Файлы проверяются при каждом вызове `run_case`. При ошибке он называет файл и
ключ и ничего не запускает.

## Как записать запрос

Каждый запуск `claude -p` — реальный запрос к API.

### Одной командой

```bash
uv run tools/run_case A1
uv run tools/inventory logs/<run-id>
```

`run_case` сам поднимает mitmdump, запускает `claude` в пустом каталоге вне
репозитория с минимальным окружением и останавливает прокси. Имя каталога
запуска он печатает в конце: время и имя кейса или сценария.

- Сценарий записывается так же, по имени: `uv run tools/run_case A1-A2`.
- Пробный запуск со своим текстом: `uv run tools/run_case --prompt "..."`.
  Несколько `--prompt` — один сеанс. Имя каталога кончается на `adhoc`; такая
  запись доказательством не считается. Совмещать `--prompt` с именем нельзя.
- Порт по умолчанию 8080; если занят — `--port N`.
- Модель: `--model <имя>`.

Что остаётся в `logs/<run-id>/`:

| Файл | Содержимое |
|---|---|
| `flows.mitm` | дамп mitmproxy: все запросы и ответы целиком |
| `manifest.json` | категория, сценарий, кейсы и их промпты, файл кейсов с sha256, версии, флаги, время, коды выхода, вид авторизации |
| `steps/NN/stdout.jsonl` | вывод CLI для кейса номер NN по порядку, формат stream-json; ответ модели — в событии `result` |
| `steps/NN/stderr.txt` | stderr CLI для того же кейса |
| `mitmdump.log` | журнал прокси |

### По шагам, в двух терминалах

Терминал 1 — прокси. Команда ничего не печатает, журнал идёт в файл:

```bash
mkdir -p logs/manual/steps/01
uv run mitmdump --listen-host 127.0.0.1 --listen-port 8080 \
    --set stream_large_bodies=1 --set store_streamed_bodies=true \
    -w logs/manual/flows.mitm > logs/manual/mitmdump.log 2>&1
```

`stream_large_bodies=1` — передавать тела сразу, по мере поступления, а не
копить (иначе Claude Code обрывает «молчащий» поток). `store_streamed_bodies=true`
— при этом всё равно сохранять их в дамп.

Терминал 2 — запрос:

```bash
OUT="$PWD/logs/manual/steps/01"
TOOLS="$PWD/tools"
mkdir -p /tmp/claude-replay-scratch/manual && cd /tmp/claude-replay-scratch/manual
env -i HOME="$HOME" PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin" \
    "$TOOLS/viamitm" -p 8080 -- \
    claude -p "Say hello." --output-format stream-json --verbose \
    > "$OUT/stdout.jsonl" 2> "$OUT/stderr.txt"
```

Когда команда завершится, остановите прокси в первом терминале через Ctrl-C:
без этого `flows.mitm` не будет дописан. Затем:

```bash
jq -r 'select(.type == "result").result' logs/manual/steps/01/stdout.jsonl
uv run tools/inventory logs/manual
```

На что обратить внимание:

- Каталог запуска `claude` должен быть вне репозитория: Claude Code читает
  `CLAUDE.md` из всех родительских каталогов, и текст попадёт в запрос.
- `env -i` не даёт окружению терминала протечь в записываемый сеанс.
- `viamitm` задаёт `HTTPS_PROXY`, `HTTP_PROXY` и `NODE_EXTRA_CA_CERTS` только
  для запускаемой команды.
- `inventory` для ручной записи вернёт код 1 с единственной проблемой
  `manifest.json is missing`: манифест пишет только `run_case`.

## Тесты

```bash
uv run pytest
```

Работают офлайн, на синтетических данных, API не трогают.

## Чего нельзя

Каталог `logs/` содержит токены, идентификаторы аккаунта и полные тела
запросов. Он исключён из git; не копируйте из него ничего в код, коммиты и
отчёты.
