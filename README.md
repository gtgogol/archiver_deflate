# archiver_deflate

Учебный консольный архиватор с собственной реализацией DEFLATE (RFC 1951).

## Установка

```bash
python3.12 -m venv .venv
.venv/bin/pip install pytest ruff
```

Рантайм-зависимостей нет. Точка входа: `python -m archiver` из корня репозитория.

## Примеры

```bash
python -m archiver compress input.bin -o out.adf
python -m archiver decompress out.adf -o ./out
```

Без `-m` метод сжатия — `deflate`. Для несжатого контейнера: `-m store`.

```bash
python -m archiver compress input.bin -m store -o out.adf
python -m archiver info out.adf
```

Проверка:

```bash
scripts/check.sh
```

## Коды возврата

| Код | Когда |
|---|---|
| 0 | успех |
| 1 | неверные аргументы, нет команды, неизвестный флаг или метод |
| 2 | нет файла / нет прав / цель занята без `--force` / `-o` не того типа |
| 3 | чужая сигнатура, версия, метод, битое имя, обрыв, CRC32, размер, битый DEFLATE |
| 4 | сбой кодека, который не является битым входом |

Обычная ошибка — одна строка в stderr: `error: <описание>` (по-русски). При `ARCHIVER_DEBUG=1` к сообщению добавляется traceback.

## Бенчмарк

Входы по 1 048 576 байт: `repeats` (`a*n`), `random` (`Random(0)`), `mixed` (`abc` по кругу).

Команда:

```bash
.venv/bin/python bench.py
```

Результаты (размер сжатого потока / лучшее из 3 прогонов; `gzip -9` и `xz` — внешние утилиты):

| input | ours (bytes) | ours (s) | gzip -9 | gzip (s) | xz | xz (s) |
|---|---:|---:|---:|---:|---:|---:|
| repeats | 3798 | 1.618 | 1052 | 0.011 | 292 | 0.022 |
| random | 1048659 | 5.857 | 1048914 | 0.033 | 1048696 | 0.207 |
| mixed | 3832 | 1.589 | 1054 | 0.010 | 296 | 0.020 |
