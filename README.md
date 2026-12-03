# Metadata Scanner

Учебный проект: сканер метаданных. Программа читает базу данных SQLite и файлы CSV/Parquet и сохраняет описание данных в файл catalog.json. Сами данные она не меняет.

В catalog.json попадает: названия таблиц и файлов, колонки с типами, количество строк, примеры значений и немного статистики (пустые и уникальные значения, минимум и максимум). Если колонка похожа на email, телефон или пароль, она помечается.

## Как запустить

Нужен Python 3.10 или новее.

1. Скачать проект:

git clone https://github.com/Marina2355/metadata-scanner.git
cd metadata-scanner

2. Включить виртуальное окружение (папка venv уже лежит в проекте).

Windows (PowerShell):
venv\Scripts\Activate.ps1

Mac / Linux:
source venv/bin/activate

Если venv не заработал (другая система или версия Python), можно создать новое окружение командой python -m venv venv и включить его так же.

Если PowerShell ругается на запрет скриптов, один раз выполнить:
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

3. Установить библиотеки:

pip install -r requirements.txt

4. Запустить:

python main.py

Все команды надо выполнять в папке, где лежит main.py. В консоли будут сообщения о ходе работы (какой источник подключаем, какая таблица обрабатывается). В конце появится файл catalog.json.

## Тесты

python -m pytest

Тестов три, все проходят: поиск email и телефонов, статистика по CSV, подключение к базе chinook.db.

## Данные

В папке data лежат тестовые данные: база chinook.db (SQLite), файлы employees.csv и transactions.csv, а также customers.parquet. Какие источники сканировать, указано в config.json. Чтобы добавить свой файл, нужно дописать его туда и запустить программу заново.

Скрипт scripts/generate_data.py нужен, чтобы заново создать тестовые CSV и Parquet.

## Что где лежит

data - тестовые данные
scripts - скрипт для генерации данных
src - код (коннекторы и profiler.py со статистикой)
tests - тесты
config.json - настройки источников
main.py - главный файл, запускает всё
catalog.json - результат работы

Docker не нужен.

## Если не работает

Ошибка «can’t open file main.py» - вы в другой папке, перейдите туда, где лежит main.py.
Ошибка «No module named ...» - не включено окружение или не поставлены библиотеки (шаг 3).
Тест падает с «no such table» - проверьте, что в data лежит chinook.db.
