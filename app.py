import os
import psycopg2
import clickhouse_connect
PG_HOST = os.getenv("PG_HOST", "localhost")
PG_PORT = os.getenv("PG_PORT", "5432")
PG_DB = os.getenv("PG_DB", "books_db")
PG_USER = os.getenv("PG_USER", "user")
PG_PASS = os.getenv("PG_PASS", "password")
CH_HOST = os.getenv("CH_HOST", "localhost")
CH_PORT = int(os.getenv("CH_PORT", "8123"))
CH_DB = os.getenv("CH_DB", "analytics")
CH_USER = os.getenv("CH_USER", "user")
CH_PASS = os.getenv("CH_PASS", "password")

def get_pg_conn():
    return psycopg2.connect(
        host=PG_HOST, port=PG_PORT, dbname=PG_DB, user=PG_USER, password=PG_PASS
    )

def get_ch_client():
    return clickhouse_connect.get_client(
        host=CH_HOST, port=CH_PORT, username=CH_USER, password=CH_PASS, database=CH_DB
    )

def validate_book_data(title: str, author: str, genre: str, pages: int, rating: int):
    """Проверка корректности входных данных."""
    if not title.strip() or not author.strip() or not genre.strip():
        raise ValueError("Название, автор и жанр не могут быть пустыми.")
    if pages <= 0:
        raise ValueError("Количество страниц должно быть больше 0.")
    if not (1 <= rating <= 5):
        raise ValueError("Оценка должна быть от 1 до 5.")

def get_size_category(pages: int) -> str:
    """Преобразование данных для аналитики: категория объёма книги."""
    if pages < 200:
        return "Короткая"
    elif pages <= 500:
        return "Средняя"
    return "Длинная"

def init_clickhouse():
    """Создаёт аналитическую таблицу в ClickHouse, если её ещё нет."""
    client = get_ch_client()
    client.command("""
        CREATE TABLE IF NOT EXISTS reading_analytics (
            book_id UInt32,
            title String,
            author String,
            genre String,
            pages UInt32,
            rating UInt8,
            read_month String,
            size_category String
        ) ENGINE = MergeTree()
        ORDER BY (genre, read_month, book_id)
    """)

def add_book():
    try:
        title = input("Название книги: ").strip()
        author = input("Автор: ").strip()
        genre = input("Жанр: ").strip()
        pages = int(input("Количество страниц: "))
        rating = int(input("Оценка (1-5): "))
        validate_book_data(title, author, genre, pages, rating)
    except ValueError as e:
        print(f"Ошибка ввода: {e}")
        return

    with get_pg_conn() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO authors (name) VALUES (%s) ON CONFLICT (name) DO NOTHING;", (author,))
        cur.execute("SELECT id FROM authors WHERE name = %s;", (author,))
        author_id = cur.fetchone()[0]

        cur.execute("INSERT INTO genres (name) VALUES (%s) ON CONFLICT (name) DO NOTHING;", (genre,))
        cur.execute("SELECT id FROM genres WHERE name = %s;", (genre,))
        genre_id = cur.fetchone()[0]

        cur.execute(
            """
            INSERT INTO books (title, author_id, genre_id, pages, rating)
            VALUES (%s, %s, %s, %s, %s) RETURNING id;
            """,
            (title, author_id, genre_id, pages, rating),
        )
        book_id = cur.fetchone()[0]
        print(f"Книга добавлена с ID: {book_id}")

def list_books():
    with get_pg_conn() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT b.id, b.title, a.name, g.name, b.pages, b.rating, b.read_date
            FROM books b
            JOIN authors a ON b.author_id = a.id
            JOIN genres g ON b.genre_id = g.id
            ORDER BY b.id;
        """)
        rows = cur.fetchall()

    if not rows:
        print("Список книг пуст.")
        return

    print("\n--- Прочитанные книги ---")
    for r in rows:
        print(f"[{r[0]}] «{r[1]}» — {r[2]} ({r[3]}), {r[4]} стр., оценка: {r[5]}/5, дата: {r[6]}")
        
def update_book():
    try:
        book_id = int(input("ID книги для изменения: "))
        new_rating = int(input("Новая оценка (1-5): "))
        if not (1 <= new_rating <= 5):
            raise ValueError("Оценка должна быть от 1 до 5.")
    except ValueError as e:
        print(f"Ошибка ввода: {e}")
        return

    with get_pg_conn() as conn, conn.cursor() as cur:
        cur.execute("UPDATE books SET rating = %s WHERE id = %s;", (new_rating, book_id))
        if cur.rowcount == 0:
            print("Книга с таким ID не найдена.")
        else:
            print("Оценка обновлена.")

def delete_book():
    try:
        book_id = int(input("ID книги для удаления: "))
    except ValueError:
        print("ID должен быть числом.")
        return

    with get_pg_conn() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM books WHERE id = %s;", (book_id,))
        if cur.rowcount == 0:
            print("Книга с таким ID не найдена.")
        else:
            print("Книга удалена.")

def sync_and_show_analytics():
    init_clickhouse()

    with get_pg_conn() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT b.id, b.title, a.name, g.name, b.pages, b.rating, b.read_date
            FROM books b
            JOIN authors a ON b.author_id = a.id
            JOIN genres g ON b.genre_id = g.id;
        """)
        pg_rows = cur.fetchall()

    if not pg_rows:
        print("Нет данных для аналитики. Сначала добавьте хотя бы одну книгу.")
        return

    transformed_rows = [
        [
            r[0], r[1], r[2], r[3], r[4], r[5],
            r[6].strftime("%Y-%m"),
            get_size_category(r[4])
        ]
        for r in pg_rows
    ]

    client = get_ch_client()
    client.command("TRUNCATE TABLE reading_analytics")
    client.insert(
        "reading_analytics",
        transformed_rows,
        column_names=["book_id", "title", "author", "genre", "pages", "rating", "read_month", "size_category"]
    )
    print(f"\nВ ClickHouse перенесено записей: {len(transformed_rows)}")

    result = client.query("""
        SELECT
            genre,
            count() AS books_count,
            sum(pages) AS total_pages,
            round(avg(rating), 2) AS avg_rating
        FROM reading_analytics
        GROUP BY genre
        ORDER BY books_count DESC
    """)

    print("\n--- Аналитика по жанрам (из ClickHouse) ---")
    for row in result.result_rows:
        print(f"Жанр: {row[0]} | Книг: {row[1]} | Страниц: {row[2]} | Средняя оценка: {row[3]}")

def main():
    while True:
        print("\n=== Учёт прочитанных книг ===")
        print("1. Добавить книгу")
        print("2. Показать все книги")
        print("3. Изменить оценку книги")
        print("4. Удалить книгу")
        print("5. Обновить и показать аналитику (ClickHouse)")
        print("0. Выход")

        choice = input("Выберите действие: ").strip()
        if choice == "1":
            add_book()
        elif choice == "2":
            list_books()
        elif choice == "3":
            update_book()
        elif choice == "4":
            delete_book()
        elif choice == "5":
            sync_and_show_analytics()
        elif choice == "0":
            print("Выход.")
            break
        else:
            print("Неизвестная команда, попробуйте снова.")

if __name__ == "__main__":
    main()
