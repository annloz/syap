Система учёта прочитанных книг



Консольное приложение на Python для учёта прочитанных книг с хранением данных в PostgreSQL, аналитикой в ClickHouse, запуском в Docker и CI/CD на GitHub Actions.



Стек технологий

Python 3.11 - консольное приложение (CRUD + перенос данных в аналитику)

PostgreSQL 16 - основная реляционная БД (3 связанные таблицы: authors, genres, books, индекс idx\_books\_title для ускорения поиска книг по названию)

ClickHouse - аналитическая БД (таблица reading\_analytics, отчёт по жанрам)

Docker / Docker Compose - контейнеризация всех компонентов

GitHub Actions - автоматическое тестирование и сборка образа



Запуск проекта

1\. Убедиться, что запущен Docker Desktop.

2\. Собрать и запустить базы данных:

&#x20;  `bash

&#x20;  docker-compose up -d --build postgres clickhouse

