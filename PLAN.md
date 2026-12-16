# PLAN.md — план реализации

## 1. Цель

Собрать учебный архиватор по [AGENTS.md](AGENTS.md): CLI, распаковка, один файл, байты без текстовых кодировок, исходное имя, свой DEFLATE (RFC 1951). Стек — Python 3.12, pytest, ruff. Формат контейнера не выдумывать заново: он в AGENTS.md §5.

План дробит §9 AGENTS.md. Решения по методу, `-m`, кодам Хаффмана, пределу размера, коду 3, моку прав и формату `error:` записаны в AGENTS.md. Остаточные риски — в §5 этого файла.

Соответствие §9 AGENTS.md: этапы 0–1 → этап store; 2–3 → этап bitio и CRC32; 4 → этап Хаффман; 5 → этап LZ77; 6 → этап DEFLATE-блоков; 9 → этап бенчмарк. Этап 8 закрывает хвост ошибок. Этап 10 — `info`, после Definition of Done основной части. LZMA нет.

Цикл для этапов с логикой (контейнер, bitio, CRC32, Хаффман, LZ77, блоки DEFLATE, распаковка):

1. Написать тесты из списка этапа.
2. Red: `pytest` этого файла падает (ошибка импорта или утверждение). `skip` / `xfail` не ставить.
3. Green: код модуля, пока не зелёные тесты этого этапа и все предыдущие.
4. Рефакторинг только на зелёных тестах. Байты §5 AGENTS.md не трогать.

Тесты CLI (коды, stderr) — в том же этапе, можно после разбора аргументов. Один модуль за шаг. Коммит только по просьбе.

Общая проверка после каждого этапа:

```bash
scripts/check.sh
```

## 2. Таблица этапов

| № | Этап | Модули | Сначала тесты | Готово, когда | Зависит от |
|---|---|---|---|---|---|
| 0 | каркас, pytest, ruff, `scripts/check.sh` | `archiver/__init__.py` | `tests/test_smoke.py`, `tests/test_policy.py` | `check.sh` → 0 | — | ✅ |
| 1 | store-архиватор | `container.py`, `checksum.py`, `cli.py`, `__main__.py` | `test_container.py`, затем CLI и round-trip | compress/decompress `-m store`, байты и имя сходятся | 0 | ✅ |
| 2 | bitio | `bitio.py` | `test_bitio.py` | LSB в байте, MSB у кода, align | 0 | ✅ |
| 3 | CRC32 | `checksum.py` | `test_crc32.py` | векторы §5, поле crc в заголовке | 1 | ✅ |
| 4 | Хаффман | `huffman.py` | `test_huffman.py` | канонические коды, длины ≤ 15, round-trip символов | 2 | ✅ |
| 5 | LZ77 | `lz77.py` | `test_lz77.py` | матч 3..258, дистанция ≤ 32768, перекрытие | 0 | ✅ |
| 6 | DEFLATE | `deflate.py`, связка в `cli.py` | stored, затем fixed, затем dynamic, compat, fuzz | gunzip ест наш поток; наш декодер ест поток zlib; без `-m` тот же deflate | 1–5 | ✅ |
| 8 | ошибки CLI | `cli.py`, `container.py` | `test_cli_errors.py` | коды 1/2/3, строка `error: …`, мусорный файл не остаётся | 1, 6 | ✅ |
| 9 | бенчмарк и README | `bench.py`, `README.md` | прогон замера | таблица против `gzip -9` и `xz` | 6 | ✅ |
| 10 | info | `cli.py` | `tests/test_info.py` | печатает поля заголовка, поток не распаковывает; чужая сигнатура — код 3; нет файла — код 2 | 9 | ✅ |

`archiver info` не делаем: на DoD не влияет. Этапа 7 нет: LZMA снят, номера 8 и 9 оставлены как были.

## 3. Этапы

Команда проверки ниже — минимум этапа. Перед тем как считать этап закрытым, ещё раз `scripts/check.sh`.

### Этап 0. Каркас

**Статус: готово**

**Тесты**

- [x] `tests/test_smoke.py::test_package_imports` — `import archiver` проходит.
- [x] `tests/test_policy.py::test_no_compression_imports` — в `archiver/**/*.py` нет импорта `zlib`, `gzip`, `bz2`, `lzma`.

**Сделать**

- [x] Каталоги `archiver/`, `tests/`. `pyproject.toml` не создавать. Запуск из корня: `python -m archiver`.
- [x] `scripts/check.sh`:

```bash
#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest
```

- [x] Окружение:

```bash
python3.12 -m venv .venv
.venv/bin/pip install pytest ruff
chmod +x scripts/check.sh
```

**DoD:** `scripts/check.sh` завершается с кодом 0. Рантайм-зависимостей нет. ✅

```bash
scripts/check.sh
```

### Этап 1. Контейнер, store, CLI

**Статус: готово**

Рабочий архиватор без сжатия. Данные — байты. Файл целиком в память допустим, в `container.py` комментарий: `shortcut: весь файл в памяти, блоками с этапа DEFLATE-блоков`.

CRC: контейнер пишет и проверяет `checksum.crc32`. Своя функция по полиному из AGENTS.md §5, без `zlib`. Векторы закрепляет этап CRC32. Если на этапе store функция уже верная, red этапа CRC32 может не случиться — тесты этапа CRC32 всё равно добавить.

Сжатие — только DEFLATE. `store` остаётся методом контейнера без сжатия. На этапе store deflate ещё нет, поэтому тесты compress передают `-m store`. Отсутствие `-m` здесь не проверять: с этапа DEFLATE-блоков это метод deflate, архив создаётся.

#### 1a. Контейнер (test-first)

Файл `tests/test_container.py`.

- `test_store_header_hi` — имя `a`, метод store, данные `b"Hi"`. Байты заголовка: magic `41 44 46 31`, version `01`, method `00`, name_len `01 00`, имя `61`, orig_size `02 00 00 00 00 00 00 00`, дальше 4 байта crc и payload `48 69`. Длина файла `23`. crc в тесте равен `checksum.crc32(b"Hi")`, не зашитому числу.
- `test_orig_size_little_endian` — 300 байт `b"x"` → orig_size начинается с `2c 01`.
- `test_empty_payload` — `b""`, имя `a`: orig_size из нулей, payload пустой, чтение возвращает `b""` и имя `a`.
- `test_name_utf8_cyrillic` — имя `файл.txt` (UTF-8 `d184d0b0d0b9d0bb2e747874`, 12 байт), name_len `0c 00`, чтение возвращает ту же строку.
- `test_name_with_space` — имя `my file.bin` сохраняется.
- `test_store_payload_is_raw` — вход `b"\x00\xff"` , payload этих двух байт, без encode.
- `test_bad_magic` — байт 0 заменён на `00` → ошибка чтения.
- `test_bad_version` — version `99` → ошибка.
- `test_unknown_method_byte` — method `9` → ошибка.
- `test_truncated_header` — обрезка до 10 байт → ошибка.
- `test_crc_field_mismatch` — crc в файле заменён на `00 00 00 00` при ненулевых данных → ошибка, наружу данные не отдаются.
- `test_sanitize_dotdot` — `../../etc/passwd` → `passwd`.
- `test_sanitize_backslash` — `..\..\x` → `x`; `..\..\x.txt` → `x.txt`.
- `test_sanitize_absolute` — `/etc/passwd` → `passwd`.
- `test_sanitize_drive` — `C:\foo\bar.txt` → `bar.txt`.
- `test_sanitize_only_dotdot` — `..`, `.`, пустая строка → ошибка.
- `test_sanitize_nul` — `a\x00b` → ошибка.

**Реализация:** запись/чтение заголовка по AGENTS.md §5, метод store, очистка имени по AGENTS.md §6. Временный файл и проверка пути — здесь же, на уровне функции распаковки в каталог.

**Рефакторинг:** общий разбор заголовка для read, без второй копии формата.

#### 1b. CLI store

Файл `tests/test_cli.py`. Вызов `cli.main` в `tmp_path`, без сети.

- `test_compress_and_decompress_store` — файл `sub/a.txt` = `b"Hi"`. `compress … -m store -o out.adf` → код 0. `decompress out.adf -o dir` → код 0, `dir/a.txt` == `b"Hi"`.
- `test_default_archive_name` — без `-o`, cwd = `tmp_path`, код 0. Четыре входа, архив в текущем каталоге: `dir/a.txt` → `a.adf`; `a.tar.gz` → `a.tar.adf`; `README` → `README.adf`; `.bashrc` → `.bashrc.adf`.
- `test_default_decompress_dir` — без `-o` файл появляется в cwd под именем из архива.
- `test_missing_input` — путь передан, файла нет (`compress missing.bin`) → код 2, stderr одна строка `error: …`, справки нет, подстроки `Traceback` нет.
- `test_no_force_keeps_target` — цель `b"OLD"`, compress без `--force` → код 2, строка `error: …`, цель остаётся `b"OLD"`.
- `test_force_overwrites` — с `--force` код 0, цель меняется.
- `test_unknown_method` — `-m lzma` и `-m nope` → код 1, строка `error: …`, файла нет.
- `test_bad_magic_cli` — архив с чужим magic → код 3, строка `error: …`, в каталоге `-o` нет файла результата и нет временного файла.
- `test_restore_cyrillic_name` — исходное имя `файл.txt` после распаковки то же.

**Реализация:** `cli.main`, `__main__.py`, коды §4. Стек только при `ARCHIVER_DEBUG=1` (утверждение на флаг — этап 8).

#### 1c. Round-trip store

Файл `tests/test_roundtrip.py`, параметр `-m store`. Ожидание одно: байты после распаковки равны входу, имя — basename.

| Тест | Вход |
|---|---|
| `test_empty` | `b""` |
| `test_one_byte` | `b"\xff"` |
| `test_sizes[255,256,257]` | `b"q" * n` |
| `test_repeats` | `b"a" * 100_000` |
| `test_random` | `random.Random(0).randbytes(4096)` |
| `test_utf8_bytes` | `"Привет".encode()` = `d09fd180d0b8d0b2d0b5d182` |
| `test_cp1251_bytes` | `cff0e8e2e5f2` |
| `test_png_sig` | `b"\x89PNG\r\n\x1a\n"` + 100 случайных байт, внутри есть `0x00` |
| `test_mz_sig` | `b"MZ"` + 64 байта |
| `test_zip_sig` | `b"PK\x03\x04"` + 64 байта |
| `test_over_window` | длины 32768 и 32769 |
| `test_over_1mb` | длина 1_048_577, байт `b"\x00"` |

Размер архива store для этих кейсов: `20 + len(имени в UTF-8) + len(данных)`.

`tests/test_fuzz.py::test_store_random_lengths` — `random.Random(1)`, 20 длин из `range(0, 4096)` и набор `{0,1,255,256,257,32768,32769}`: round-trip store. Пакет hypothesis не ставить (AGENTS.md §2).

**DoD:** `-m store` гоняет перечисленное; чужой magic не создаёт файл; без `--force` цель не меняется. Ошибки в формате `error: …`. Поведение без `-m` фиксирует этап DEFLATE-блоков.

```bash
.venv/bin/pytest tests/test_container.py tests/test_cli.py tests/test_roundtrip.py tests/test_fuzz.py -q
```

### Этап 2. bitio

**Статус: готово**

`tests/test_bitio.py`. Порядок: в байте младший бит первый (RFC 1951 §3.1.1). Код Хаффмана пишется со старшего бита кода. Целые extra-биты — с младшего.

- `test_write_bits_lsb_byte` — биты `1,0,1,1,0,0,0,1` → `b"\x8d"`.
- `test_read_bits_lsb_byte` — из `b"\x8d"` те же 8 бит.
- `test_nine_ones_span_bytes` — девять бит `1` → `b"\xff\x01"`.
- `test_align_pads_high_bits` — один бит `1`, затем align → `b"\x01"`. Следующий бит `1` → `b"\x01\x01"`.
- `test_align_on_boundary` — 8 бит и align → по-прежнему 1 байт.
- `test_write_code_msb_first` — `write_code(0b110, 3)`, align → `b"\x03"`.
- `test_write_uint_lsb_first` — `write_uint(0b110, 3)`, align → `b"\x06"`.
- `test_roundtrip_mixed` — `write_code(0x71, 8)`, `write_uint(5, 3)`, `write_bit(1)`, align; чтение теми же вызовами возвращает `0x71`, `5`, `1`.
- `test_read_past_end` — `read_bit` на пустом буфере → ошибка.

**Реализация:** писатель и читатель с общим счётчиком бита в байте.

**DoD:** файл зелёный, предыдущие тесты зелёные.

```bash
.venv/bin/pytest tests/test_bitio.py -q
```

### Этап 3. CRC32

**Статус: готово**

`tests/test_crc32.py`.

- `test_empty` — `crc32(b"") == 0x00000000`.
- `test_123456789` — `crc32(b"123456789") == 0xCBF43926`.
- `test_hi_header_field` — store-архив имени `a` и данных `b"Hi"`: crc в заголовке little-endian `0e 0e 17 4d` (`0x4D170E0E`).
- `test_append_matches_whole` — `crc32(b"1234" + b"56789") == crc32(b"123456789")`. Достаточно равенства одному вызову на целых данных (поточный API не обязателен).

**Реализация:** поправить `checksum.crc32`, если векторы красные. Контейнер продолжает вызывать её, свою копию полинома не держит.

**DoD:** три вектора и заголовок `Hi` зелёные.

```bash
.venv/bin/pytest tests/test_crc32.py tests/test_container.py -q
```

### Этап 4. Хаффман

**Статус: готово**

`tests/test_huffman.py`. Коды по RFC 1951 §3.2.2 из длин. При равной длине битовый шаблон фиксирует канонический алгоритм, не порядок в куче.

- `test_canonical_from_lengths` — длины `{0:2, 1:1, 2:3, 3:3}` → коды `{0: 0b10, 1: 0b0, 2: 0b110, 3: 0b111}`.
- `test_frequencies_unique_tree` — частоты `{0:1, 1:1, 2:2}` → длины `{0:2, 1:2, 2:1}` и коды `{0: 0b10, 1: 0b11, 2: 0b0}`.
- `test_one_symbol` — частоты `{65: 3}` → длина 1, код 0. `decode(encode([65,65,65]))` → `[65,65,65]`.
- `test_equal_frequencies` — частоты `{0:1, 1:1, 2:1, 3:1}` → все длины 2. Коды `{0: 0b00, 1: 0b01, 2: 0b10, 3: 0b11}`. Round-trip списка `[0,1,2,3,3,2,1,0]`.
- `test_length_capped_at_15` — частоты Фибоначчи `1, 1, 2, 3, 5, 8, …` на 20 символах (символ `i` — частота F(i+1), F(1)=1, F(2)=1). Сначала наивное дерево: максимальная длина > 15. После укорочения по AGENTS.md §5: каждая длина ≤ 15, сумма `2^-len` по символам с ненулевой длиной ≤ 1, `decode(encode(...))` возвращает последовательность (каждый символ хотя бы раз). Точные длины после укорочения не зашивать. Отказа при длине > 15 нет.
- `test_length_capped_at_7` — алфавит длин кодов, 19 символов, те же частоты Фибоначчи, лимит 7. Наивное дерево даёт длину > 7. После укорочения каждая длина ≤ 7, сумма `2^-len` ≤ 1, round-trip символов. Отказа нет.
- `test_roundtrip_symbols` — символы `0..255` и `256`, частоты убывают с номером. `decode(encode(data)) == data`.

**Реализация:** длины по частотам, лимиты 15 и 7, канонические коды, кодирование и декодирование последовательности символов.

**DoD:** список выше зелёный. Укорочение по AGENTS.md §5, отказа нет.

```bash
.venv/bin/pytest tests/test_huffman.py -q
```

### Этап 5. LZ77

**Статус: готово**

`tests/test_lz77.py`. Поиск на позиции: самая длинная ссылка в окне 32768, длина 3..258, дистанция 1..32768. Жадный поиск, без lazy. Реализация — хеш 3 байт и цепочки (AGENTS.md §5). Тест проверяет результат поиска, не устройство таблицы. При двух матчах одной длины дистанция не зафиксирована: ниже у каждого входа один строго самый длинный матч.

- `test_match_abc` — `b"abcabc"`, позиция 3 → дистанция 3, длина 3.
- `test_min_length` — `b"abcab"`, позиция 3 → нет матча (длина 2).
- `test_overlap_run` — `b"aaaa"`, позиция 1 → дистанция 1, длина 3.
- `test_overlap_period2` — `b"ababab"`, позиция 2 → дистанция 2, длина 4.
- `test_max_length_258` — `b"a" * 400`, позиция 1 → дистанция 1, длина 258.
- `test_max_distance` — `b"XYZ"` + `b"\x11" * 32765` + `b"XYZ"` (старт второго `XYZ` на индексе 32768). Позиция 32768 → дистанция 32768, длина 3.
- `test_beyond_window` — `b"XYZ"` + `b"\x11" * 32766` + `b"XYZ"` (индекс 32769). Позиция 32769 → нет матча.
- `test_no_match` — `b"\x00\x01\x02\x03\x04"`, любая позиция → нет матча.
- `test_longest_not_shorter` — `b"abcabcd"`, позиция 3 → длина 3, не 1.

**Реализация:** `find_longest_match(data, pos) -> (distance, length) | None`.

**DoD:** все девять зелёные.

```bash
.venv/bin/pytest tests/test_lz77.py -q
```

### Этап 6. DEFLATE

**Статус: готово**

Подряд три красно-зелёных шага в одном модуле `deflate.py`, затем CLI. Пустой вход кодера — один финальный stored-блок длины 0 (AGENTS.md §5). Эвристика кодера: если сжатый блок не короче stored, писать stored. С этапа DEFLATE-блоков кодек идёт блоками, комментарий `shortcut: весь файл в памяти, блоками с этапа DEFLATE-блоков` с пути сжатия убрать. Окно LZ77 — 32 КБ.

Чтение типа блока с начала потока (биты LSB): финальный stored `1,0,0`; fixed `1,1,0`; dynamic `1,0,1`.

#### 6a. Stored

`tests/test_deflate_stored.py`.

- `test_empty_exact` — `b""` → `b"\x01\x00\x00\xff\xff"`.
- `test_hi_exact` — `b"Hi"` → `b"\x01\x02\x00\xfd\xffHi"`.
- `test_split_65536` — 65536 байт `b"z"`: первый stored-блок с LEN 65535, второй несёт 1 байт, декодер возвращает исходные байты.
- `test_btype_11` — поток с BTYPE 11 → ошибка декодера. На уровне CLI это код 3 и строка `error: …`, выходного файла нет (тест CLI — этап 8).
- `test_stored_bad_nlen` — финальный stored-блок, NLEN не равен побитовому дополнению LEN → ошибка декодера. CLI: код 3, выходного файла нет.
- `test_zlib_reads_stored` — для `b""`, `b"Hi"`, `b"z" * 70000`: `zlib.decompress(stream, wbits=-15)` равен входу. Импорт `zlib` только в тесте.

#### 6b. Fixed

`tests/test_deflate_fixed.py`. Вызов писателя fixed, не эвристики.

- `test_fixed_literal_A` — один финальный fixed-блок символа `A` (65) и EOB → `b"\x73\x04\x00"`. Первые биты `1,1,0`.
- `test_fixed_roundtrip` — `b"a" * 50` и `b"\x00\xff"`: свой декодер и `zlib.decompress(..., wbits=-15)` дают вход.
- `test_fixed_match` — `b"abc" * 20`: поток содержит ссылку LZ77 (не только литералы), декодер и zlib возвращают вход.
- `test_bad_length_code` — недопустимый код длины → ошибка декодера. CLI: код 3, выходного файла нет.
- `test_distance_past_output` — дистанция больше уже выведенных данных → ошибка декодера. CLI: код 3, выходного файла нет.

#### 6c. Dynamic

`tests/test_deflate_dynamic.py`.

- `test_dynamic_btype` — 3000 байт алфавита `b"abcde"` по кругу, один финальный dynamic-блок: первые биты `1,0,1`.
- `test_dynamic_roundtrip` — тот же вход и вход из всех байт `0..255` по разу: свой декодер и zlib возвращают вход.
- `test_lengths_fit_15` — после укорочения в алфавите кодов блока нет длины > 15. Лимит 7 для алфавита длин кодов — `test_length_capped_at_7` этапа Хаффман.

#### 6d. Метод в CLI, совместимость, корпус

`tests/test_deflate_compat.py` и параметры в `tests/test_roundtrip.py`, `tests/test_fuzz.py`.

- `test_gzip_wrapper` — для `b""`, `b"Hello"`, `b"a" * 10000`: gzip = `1f 8b 08 00 00 00 00 00 00 ff` + сырой DEFLATE + CRC32 LE + размер mod 2^32 LE. `zlib.decompress(blob, wbits=31)` равен входу.
- `test_decode_zlib_stream` — поток `zlib.compressobj(wbits=-15)` для `b""`, `b"A"`, `b"a" * 100`, `random.Random(2).randbytes(100)`, `b"abc" * 10000`. Наш декодер возвращает вход.
- `test_cli_m_deflate` — `compress -m deflate`: в заголовке method `01`, распаковка даёт те же байты.
- `test_compress_without_method` — тот же файл без `-m`: код 0, method `01`, байты и имя те же, что у `-m deflate`.
- Round-trip и fuzz этапа store повторить с `-m deflate` (те же входы, те же ожидания по байтам и имени).
- `test_random_size_bound` — `random.Random(0).randbytes(65536)` и `b"\x00" * 1_048_577` через `-m deflate`. `len(архив) ≤ len(данные) + 5 * ceil(len(данные) / 65535) + (20 + len(имени в UTF-8)) + 64`. Для 65536 потолок: `65536 + 5 * 2 + заголовок + 64`. Для 1_048_577: `ceil(1048577/65535) = 17`.
- `test_fibonacci_frequencies_roundtrip` — не меньше 20 различных байт, число вхождений i-го значения — Фибоначчи `1, 1, 2, 3, 5, …`. `compress` без `-m` и `decompress` возвращают те же байты. Свой декодер и `zlib.decompress(..., wbits=-15)` тоже.

Round-trip случайных байт обязателен вместе с этим пределом.

**Рефакторинг:** общий разбор блока (BFINAL/BTYPE) для трёх типов; писатели stored/fixed/dynamic остаются раздельными, их тесты вызывают их прямо.

**DoD:** три типа по отдельности, gzip-обёртка, чужой поток zlib, `-m deflate` и вызов без `-m` пишут method 1, предел размера зелёный, корпус этапа store зелёный и для deflate. `ruff` чистый.

```bash
.venv/bin/pytest tests/test_deflate_stored.py tests/test_deflate_fixed.py tests/test_deflate_dynamic.py tests/test_deflate_compat.py tests/test_roundtrip.py tests/test_fuzz.py -q
```

### Этап 8. Ошибки и границы CLI

**Статус: готово**

`tests/test_cli_errors.py`. Реализация — добить ветки, уже покрытые тесты этапа store не переписывать. Ошибка вызова (нет команды, не передан обязательный путь, неизвестный флаг): код 1, две строки справки и одна строка `error: …`. Путь передан, файла нет или он не читается: код 2, одна строка `error: …`, без справки. Остальные ошибки — одна строка `error: <описание>`, подстроки `Traceback` нет. При неудачной распаковке в каталоге `-o` нет ни результата, ни временного файла.

- `test_no_args` — без команды → код 1, две строки справки и строка `error: …`. Не требовать текст про флаг `-m`.
- `test_compress_missing_path` — `compress` без пути → код 1, в stderr две строки справки и строка `error: …`.
- `test_decompress_missing_path` — `decompress` без пути → код 1, в stderr две строки справки и строка `error: …`.
- `test_unknown_method_name` — `-m nope` → код 1, строка `error: …`.
- `test_permission_denied` — `unittest.mock` заставляет открытие входа бросить `PermissionError`. Код 2, строка `error: …`, архив не создан. chmod не использовать.
- `test_two_inputs` — два позиционных файла у compress → код 1.
- `test_decompress_o_is_file` — `-o` указывает на файл → код 2.
- `test_truncated_archive` — архив обрезан на половине payload → код 3, выходного файла нет.
- `test_bad_version_cli` — version `99` → код 3, выходного файла нет.
- `test_bad_method_byte_cli` — method `9` → код 3, выходного файла нет.
- `test_bad_crc_cli` — crc обнулён → код 3, выходного файла нет.
- `test_flipped_payload` — один байт сжатых данных инвертирован, crc старый → код 3, выходного файла нет.
- `test_stored_bad_nlen_cli` — stored-блок, LEN не равен побитовому дополнению NLEN → код 3, выходного файла нет.
- `test_bad_length_code_cli` — недопустимый код длины → код 3, выходного файла нет.
- `test_distance_past_output_cli` — дистанция больше уже выведенных данных → код 3, выходного файла нет.
- `test_path_traversal_archive` — имя `../../etc/passwd`, `-o dir` → код 0, создан `dir/passwd` с верными байтами, `dir/etc` нет, вне `dir` ничего не появилось.
- `test_path_backslash_txt` — имя `..\..\x.txt`, `-o dir` → код 0, создан `dir/x.txt`, вне `dir` ничего нет.
- `test_name_dotdot` — имя `..` → код 3, файлов нет.
- `test_empty_name` — сохранённое имя пустое (`name_len` 0 или ноль байт имени) → код 3, файлов нет.
- `test_nul_name` — в имени есть байт NUL → код 3, файлов нет.
- `test_decompress_no_force` — в каталоге `-o` уже есть файл с именем из архива и байтами `b"OLD"`, без `--force` → код 2, байты остались `b"OLD"`.
- `test_decompress_force` — тот же файл, с `--force` → код 0, байты заменены данными архива.
- `test_decompress_force_corrupt` — тот же файл, архив с чужой сигнатурой, с `--force` → код 3, байты остались `b"OLD"`, временных файлов нет.
- `test_btype_11_cli` — архив method 1, payload с BTYPE 11 → код 3, строка `error: …`, файла нет.
- `test_debug_traceback` — та же ошибка magic при `ARCHIVER_DEBUG=1`: код 3, строка `error: …` и в stderr есть `Traceback`.

**DoD:** список зелёный, `test_cli.py` этапа store зелёный.

```bash
.venv/bin/pytest tests/test_cli_errors.py tests/test_cli.py -q
```

### Этап 9. Бенчмарк и README

**Статус: готово**

Без новых зависимостей. `bench.py` (или тест, который не входит в обычный `pytest` по умолчанию — маркер, чтобы `check.sh` не гонял большие файлы каждый раз).

Три входа, каждый 1_048_576 байт: `b"a" * n`, `random.Random(0).randbytes(n)`, смесь `b"abc" * (n // 3)`. Для каждого — свой DEFLATE (`-m deflate`), `gzip -9`, `xz`. В README таблица: вход, размер архива, время. Команда замера — в README.

README также: установка из AGENTS.md §2, примеры

```bash
python -m archiver compress input.bin -o out.adf
python -m archiver decompress out.adf -o ./out
```

и таблица кодов 0–4, формат строки `error: …`.

**DoD:** пункты ТЗ из AGENTS.md §1 и §10: тесты и ruff зелёные, gunzip/zlib из этапа DEFLATE-блоков, README с примерами и бенчмарком. Модуля LZMA нет. `-m lzma` — код 1 и `error: …`.

```bash
scripts/check.sh
.venv/bin/python bench.py
```

### Этап 10. info

**Статус: готово**

После Definition of Done основной части (AGENTS.md §10). На этот DoD не влияет. Читает заголовок и длину файла, поток не распаковывает.

`tests/test_info.py`.

- `test_info_known_archive` — store-архив, имя `a`, данные `b"Hi"`. Код 0. В stdout есть имя `a`, исходный размер `2`, сжатый размер `2` (длина payload), коэффициент `1` (исходный / сжатый), CRC32 hex `4d170e0e`.
- `test_info_does_not_inflate` — заголовок method `1` верный, payload оборван или заменён мусором. Код 0: имя, исходный размер и CRC32 из заголовка, сжатый размер — длина оставшегося payload. `decompress` того же файла — код 3.
- `test_info_bad_magic` — сигнатура заменена → код 3, stderr `error: …`.
- `test_info_missing_file` — путь передан, файла нет → код 2, одна строка `error: …`, без справки.

**DoD:** четыре теста зелёные. Декодер для `info` не вызывается.

```bash
.venv/bin/pytest tests/test_info.py -q
```

### Тесты на уточнённый контракт

Индекс тестов из решений по противоречиям. Писать до или вместе с реализацией названного этапа (test-first). Отметок выполнения нет.

| Решение | Тест | Этап | Ожидание |
|---|---|---|---|
| 1 | `test_missing_input` | store, CLI | путь передан, файла нет → код 2, одна строка `error:` |
| 1 | `test_compress_missing_path` | ошибки CLI | `compress` без пути → код 1, две строки справки и `error:` |
| 1 | `test_decompress_missing_path` | ошибки CLI | `decompress` без пути → код 1, две строки справки и `error:` |
| 2 | `test_path_traversal_archive` | ошибки CLI | `../../etc/passwd` → код 0, `dir/passwd`, вне `dir` пусто |
| 2 | `test_path_backslash_txt` | ошибки CLI | `..\..\x.txt` → код 0, `dir/x.txt` |
| 2 | `test_name_dotdot` | ошибки CLI | `..` → код 3, файлов нет |
| 2 | `test_empty_name` | ошибки CLI | `""` → код 3, файлов нет |
| 2 | `test_nul_name` | ошибки CLI | NUL в имени → код 3, файлов нет |
| 3 | `test_length_capped_at_15` | Хаффман | Фибоначчи, 20 символов: наивная длина > 15, после укорочения ≤ 15, сумма `2^-len` ≤ 1, round-trip |
| 3 | `test_length_capped_at_7` | Хаффман | 19 символов, лимит 7: наивная длина > 7, после укорочения ≤ 7, сумма ≤ 1, round-trip |
| 3 | `test_fibonacci_frequencies_roundtrip` | DEFLATE-блоков | те же частоты в байтах файла, compress/decompress возвращают вход |
| 5 | `test_flipped_payload` | ошибки CLI | изменённый байт сжатых данных → код 3, выходного файла нет |
| 5 | `test_truncated_archive` | ошибки CLI | обрезанный архив → код 3, выходного файла нет |
| 5 | `test_bad_magic_cli` | store, CLI | неверная сигнатура → код 3, выходного файла нет |
| 5 | `test_stored_bad_nlen` / `test_stored_bad_nlen_cli` | DEFLATE-блоков, ошибки CLI | LEN не равен дополнению NLEN → код 3, файла нет |
| 5 | `test_bad_length_code` / `test_bad_length_code_cli` | DEFLATE-блоков, ошибки CLI | недопустимый код длины → код 3, файла нет |
| 5 | `test_distance_past_output` / `test_distance_past_output_cli` | DEFLATE-блоков, ошибки CLI | дистанция больше выведенных данных → код 3, файла нет |
| 6 | `test_default_archive_name` | store, CLI | `dir/a.txt` → `a.adf`; `a.tar.gz` → `a.tar.adf`; `README` → `README.adf`; `.bashrc` → `.bashrc.adf` |
| 7 | `test_info_known_archive` | info | имя, исходный и сжатый размер, коэффициент, CRC32; поток не распакован |
| 7 | `test_info_bad_magic` | info | повреждённая сигнатура → код 3 |
| 7 | `test_info_missing_file` | info | путь передан, файла нет → код 2 |
| 8 | `test_decompress_no_force` | ошибки CLI | файл уже есть, без `--force` → код 2, байты прежние |
| 8 | `test_decompress_force` | ошибки CLI | с `--force` файл перезаписан |
| 8 | `test_decompress_force_corrupt` | ошибки CLI | порча и `--force` → код 3, старый файл на месте, временных файлов нет |

## 4. Матрица покрытия ТЗ

| Пункт ТЗ | Этапы | Тесты |
|---|---|---|
| 1. CLI | 0, 1b, 6d, 8 | `test_compress_and_decompress_store`, `test_cli_m_deflate`, `test_compress_without_method`, `test_no_args`, `test_unknown_method_name` |
| 2. Распаковка | 1b, 1c, 6 | `test_compress_and_decompress_store`, `test_empty`, `test_*_roundtrip`, `test_decode_zlib_stream` |
| 3. Текст и байты | 1a, 1c, 6d | `test_store_payload_is_raw`, `test_utf8_bytes`, `test_cp1251_bytes`, `test_png_sig`, `test_mz_sig`, `test_zip_sig` |
| 4. Один файл | 1b, 8 | `test_compress_and_decompress_store`, `test_two_inputs` |
| 5. Имя файла | 1a, 1b, 8 | `test_name_utf8_cyrillic`, `test_name_with_space`, `test_restore_cyrillic_name`, `test_default_archive_name`, `test_sanitize_*`, `test_path_traversal_archive` |
| 6. Свой DEFLATE | 2–6 | `test_bitio.py`, `test_huffman.py`, `test_lz77.py`, `test_deflate_stored/fixed/dynamic.py`, `test_gzip_wrapper`, `test_no_compression_imports` |

Обязательные группы, не как пункты ТЗ:

| Группа | Где |
|---|---|
| bitio LSB / align / код MSB | этап 2 |
| CRC32 `0x00000000`, `0xCBF43926` | этап 3 |
| Хаффман: частоты, канонические коды, укорочение до 15 и до 7, один символ, равные частоты | этап 4 |
| LZ77: матч, 3..258, дистанция 32768, перекрытие | этап 5 |
| Блоки stored / fixed / dynamic по отдельности | этап 6a–6c |
| Контейнер: заголовок, UTF-8, пробел, magic/version/crc | этапы 1a и 3 |
| Round-trip корпуса, включая > 32 КБ и > 1 МБ | этапы 1c и 6d |
| Порча, обрезка, нет файла, нет `--force` | этапы 1b и 8 |
| gzip и чужой поток zlib | этап 6d |
| Случайные длины (без hypothesis) | `test_fuzz.py`, этапы 1c и 6d |
| Предел размера DEFLATE | `test_random_size_bound`, этап 6d |
| Нет прав | `test_permission_denied`, мок `PermissionError`, этап 8 |
| Формат `error: …`; без `-m` — deflate | этапы 1b, 6d и 8 |

LZMA не входит в ТЗ и в план.

## 5. Открытые вопросы и риски

Открытых вопросов нет. Зафиксировано в AGENTS.md:

1. Сжатие только DEFLATE. LZMA нет. `store` — метод без сжатия.
2. Без `-m` compress архивирует указанный файл методом deflate (код 0). Код 1 — ошибка вызова: нет команды, не передан обязательный путь, неизвестный флаг; две строки справки и строка `error:`. Путь передан, файла нет или он не читается — код 2, одна строка `error:`.
3. Длины Хаффмана сверх лимита укорачиваются (zlib `gen_bitlen` или эквивалент). Лит/длины и дистанции — не длиннее 15, алфавит длин кодов — не длиннее 7. Отказа нет. После укорочения сумма `2^-len` ≤ 1.
4. `размер_архива ≤ исходный + 5 × ⌈исходный / 65535⌉ + размер_заголовка + 64`.
5. Чужая сигнатура, версия, обрыв, CRC32, размер и битый поток DEFLATE (BTYPE=11, недопустимый код длины или дистанции, дистанция больше выведенных данных, LEN не равен дополнению NLEN) — код 3. Код 4 — сбой кодека, который не является битым входом.
6. Нет прав — мок `PermissionError`, код 2.
7. Ошибка — строка `error: <описание>`.

Риски: этап store держит файл в памяти (комментарий `shortcut: весь файл в памяти, блоками с этапа DEFLATE-блоков`). `hypothesis` нельзя — только `random.Random` с фиксированным seed. Симлинк в каталоге распаковки AGENTS.md не разбирает, в план не входит. Равная длина двух матчей LZ77 не нормирована. Точный русский текст после `error: ` (кроме фразы про `-m`) не зашит: тест проверяет префикс `error: `.
