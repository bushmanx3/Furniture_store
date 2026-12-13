"""Точка входа в настольное приложение «Мебельный магазин»."""
import sys
from pathlib import Path
from PyQt6.QtWidgets import QApplication, QMessageBox
from store import Store
from ui.app import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Мебельный магазин')
    app.setStyle('Fusion')
    style_file = Path(__file__).resolve().parent / 'styles.qss'
    app.setStyleSheet(style_file.read_text(encoding='utf-8'))
    try:
        store = Store()
    except Exception as exc:
        QMessageBox.critical(None, 'Подключение к PostgreSQL',
            'Не удалось подключиться к базе furniture_store или отсутствуют таблицы.\n\n'
            'Проверьте PostgreSQL, файл .env и выполнение sql/01_schema.sql, '
            'sql/02_permissions.sql.\n\n' + str(exc))
        return 1
    window = MainWindow(store)
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
