#!/usr/bin/env python3
import os
import sys
import json
import logging
from logging.handlers import RotatingFileHandler
import subprocess
import mysql.connector
import time
from datetime import datetime
from dotenv import load_dotenv

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from utils.telegram import send_tg_message
from utils.archiver import compress_file_to_zip
from utils.storage import clean_old_backups, upload_to_ftps_and_clean

LOG_FILE = os.path.join(SCRIPT_DIR, "backup_log.txt")

# Налаштовуємо ротацію: макс. 5 МБ на файл, зберігати 3 попередні файли
file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=5 * 1024 * 1024,  # 5 МБ (у байтах)
    backupCount=3,             # Кількість старих файлів (backup_log.txt.1, .2, .3)
    encoding="utf-8"
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        file_handler,                     # Запис у файл із ротацією
        logging.StreamHandler(sys.stdout) # Вивід у журнал контейнера (docker logs)
    ]
)


# Завантажуємо глобальні налаштування для Telegram та FTP (вони лишаються в .env)
load_dotenv(os.path.join(SCRIPT_DIR, '.env'))

TG_BOT_ON = os.getenv("TG_BOT_ON")
TG_BOT_TOKEN = os.getenv("TG_BOT_TOKEN")
TG_CHAT_ID = os.getenv("TG_CHAT_ID")

FTP_HOST = os.getenv("FTP_HOST")
FTP_PORT = os.getenv("FTP_PORT", "21")
FTP_USER = os.getenv("FTP_USER")
FTP_PASS = os.getenv("FTP_PASS")
FTP_REMOTE_DIR = os.getenv("FTP_REMOTE_DIR", "/")

BACKUP_DIR = os.getenv("BACKUP_DIR", os.path.join(SCRIPT_DIR, "backups"))
DAYS_TO_KEEP = int(os.getenv("DAYS_TO_KEEP", 30))

def backup_single_database(db_name, server):
    """Гібридна функція: mariadb-dump для нових баз, Python для старих версій"""
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    backup_file = os.path.join(BACKUP_DIR, f"backup_{db_name}_{timestamp}.sql")
    
    host = server["db_host"]
    port = int(server["db_port"])
    user = server["db_user"]
    password = server["db_pass"]
    run_cmd = server.get("run_cmd", "mariadb-dump")
    ssl_mode = server.get("db_ssl_mode", "ENABLED")

    try:
        # === РЕЖИМ 1: НАДІЙНИЙ СИСТЕМНИЙ MARIADB-DUMP ===
        if run_cmd == "mariadb-dump":
            logging.info(f"[{server['name']}] Старт бекапу через системний mariadb-dump...")
            dump_command = [
                "mariadb-dump",
                f"--host={host}",
                f"--port={port}",
                f"--user={user}", 
                f"--password={password}",
                "--single-transaction",
                "--routines",
                "--triggers",
                "--no-tablespaces"
            ]
            if ssl_mode.upper() == "DISABLED":
                dump_command.append("--skip-ssl")
                
            dump_command.append(db_name)
            
            with open(backup_file, "w", encoding="utf-8") as output_file:
                subprocess.run(dump_command, stdout=output_file, stderr=subprocess.PIPE, text=True, check=True)

        # === РЕЖИМ 2: УНІВЕРСАЛЬНИЙ НАТИВНИЙ PYTHON ДЛЯ СТАРИХ ВЕРСІЙ ===
        else:
            logging.info(f"[{server['name']}] Старт нативного Python-бекапу для старої MySQL...")
            config = {
                'host': host, 'port': port, 'user': user, 'password': password, 'database': db_name, 'charset': 'utf8mb4'
            }
            if ssl_mode.upper() == "DISABLED":
                config['ssl_disabled'] = True

            conn = mysql.connector.connect(**config)
            cursor = conn.cursor(buffered=False)
            
            with open(backup_file, "w", encoding="utf-8") as f:
                f.write("SET FOREIGN_KEY_CHECKS=0;\n\n")
                cursor.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
                tables = [row[0] for row in cursor.fetchall()]
                
                for table in tables:
                    f.write(f"DROP TABLE IF EXISTS `{table}`;\n")
                    struct_cursor = conn.cursor()
                    struct_cursor.execute(f"SHOW CREATE TABLE `{table}`")
                    f.write(f"{struct_cursor.fetchone()[1]};\n\n")
                    struct_cursor.close()
                    
                    data_cursor = conn.cursor()
                    data_cursor.execute(f"SELECT * FROM `{table}`")
                    while True:
                        rows = data_cursor.fetchmany(1000)
                        if not rows:
                            break
                        f.write(f"INSERT INTO `{table}` VALUES \n")
                        insert_rows = []
                        for row in rows:
                            escaped_vals = []
                            for val in row:
                                if val is None:
                                    escaped_vals.append("NULL")
                                elif isinstance(val, (int, float)):
                                    escaped_vals.append(str(val))
                                else:
                                    clean_str = str(val).replace("'", "''").replace("\\", "\\\\")
                                    escaped_vals.append(f"'{clean_str}'")
                            insert_rows.append("(" + ", ".join(escaped_vals) + ")")
                        f.write(",\n".join(insert_rows) + ";\n\n")
                    data_cursor.close()
                f.write("SET FOREIGN_KEY_CHECKS=1;\n")
            cursor.close()
            conn.close()

        # === ТУТ ЗАЛИШАЄТЬСЯ ВАШ НЕЗМІННИЙ КОД СТИСНЕННЯ ZIP ТА ВІДПРАВКИ НА FTP ===
        compressed_file_path = compress_file_to_zip(backup_file)
        file_size_mb = os.path.getsize(compressed_file_path) / (1024 * 1024)
        
        ftp_status_text = "Вимкнено"
        deleted_ftp_count = 0
        if all([FTP_HOST, FTP_USER, FTP_PASS]):
            ftp_config = {'host': FTP_HOST, 'port': FTP_PORT, 'user': FTP_USER, 'pass': FTP_PASS, 'remote_dir': FTP_REMOTE_DIR}
            ftp_success, ftp_details, deleted_ftp_count = upload_to_ftps_and_clean(compressed_file_path, db_name, ftp_config, DAYS_TO_KEEP)
            ftp_status_text = "<b>✅ Вивантажено</b>" if ftp_success else f"<b>❌ Помилка:</b> <code>{ftp_details}</code>"

        deleted_local_count = clean_old_backups(db_name, BACKUP_DIR, DAYS_TO_KEEP)
        
        success_info = (
            f"<b>✅ БЕКАП УСПІШНИЙ</b>\n\n"
            f"<b>Назва:</b> {server['name']}\n"
            f"<b>Метод:</b> {run_cmd}\n"
            f"<b>Сервер:</b> {host}:{port}\n"
            f"<b>База:</b> {db_name}\n"
            f"<b>Розмір ZIP:</b> {file_size_mb:.2f} MB\n"
            f"<b>Файл:</b> <code>{os.path.basename(compressed_file_path)}</code>\n"
            f"<b>FTPS Сховище:</b> {ftp_status_text}\n"
            f"<b>Видалено старих локально:</b> {deleted_local_count}\n"
            f"<b>Видалено старих на FTPS:</b> {deleted_ftp_count}"
        )
        send_tg_message(success_info, TG_BOT_ON, TG_BOT_TOKEN, TG_CHAT_ID)

    except subprocess.CalledProcessError as sub_err:
        error_msg = sub_err.stderr.strip() if sub_err.stderr else "Помилка CLI утиліти"
        error_info = f"<b>❌ ПОМИЛКА БЕКАПУ УТИЛІТИ!</b>\n\n<b>Сервер:</b> {server['name']}\n<b>Помилка:</b> {error_msg}"
        logging.error(f"[{server['name']}] Помилка mariadb-dump: {error_msg}")
        send_tg_message(error_info, TG_BOT_ON, TG_BOT_TOKEN, TG_CHAT_ID)

    except Exception as general_err:
        error_info = f"<b>⚠️ ЗАГАЛЬНА ПОМИЛКА РАННЕРА!</b>\n\n<b>Сервер:</b> {server['name']}\n<b>Деталі:</b> {general_err}"
        logging.critical(f"[{server['name']}] Збій: {general_err}")
        send_tg_message(error_info, TG_BOT_ON, TG_BOT_TOKEN, TG_CHAT_ID)

    finally:
        if os.path.exists(backup_file):
            os.remove(backup_file)


if __name__ == "__main__":
    try:
        # Перевіряємо тільки Telegram-токен, оскільки налаштування БД тепер динамічні
        if not all([TG_BOT_TOKEN, TG_CHAT_ID]):
            raise ValueError("Параметри сповіщень Telegram відсутні у файлі .env")
        
        os.makedirs(BACKUP_DIR, exist_ok=True)
        
        # Завантажуємо список серверів із нашого JSON
        json_path = os.path.join(SCRIPT_DIR, "servers.json")
        if not os.path.exists(json_path):
            raise FileNotFoundError(f"Файл конфігурації не знайдено: {json_path}")

        # Отримуємо значення затримки (за замовчуванням 5 секунд)
        try:
            BACKUP_DELAY = float(os.getenv("BACKUP_DELAY", 5))
        except ValueError:
            logging.warning("Некоректне значення BACKUP_DELAY у .env. Використовується значення за замовчуванням: 5 сек.")
            BACKUP_DELAY = 5.0
            
        with open(json_path, "r", encoding="utf-8") as f:
            servers_list = json.load(f)
        
        logging.info(f"--- ЗАПУСК ГЛОБАЛЬНОГО ПЛАНУ БЕКАПІВ (Знайдено серверів: {len(servers_list)}) ---")
        
        # Почергово обходимо кожен сервер і кожну базу на ньому
        for s_idx, server in enumerate(servers_list):
            logging.info(f"--- Обробка сервера: {server['name']} ({server['db_host']}) ---")
            
            for db_idx, current_db in enumerate(server["databases"]):
                backup_single_database(current_db, server)
                
                # Перевіряємо, чи це не остання база на останньому сервері
                is_last_server = (s_idx == len(servers_list) - 1)
                is_last_db = (db_idx == len(server["databases"]) - 1)
                
                if not (is_last_server and is_last_db) and BACKUP_DELAY > 0:
                    logging.info(f"Очікування {BACKUP_DELAY} секунд перед наступним бекапом...")
                    time.sleep(BACKUP_DELAY)
                
        logging.info("--- ВСІ СЕРВЕРИ ОБРОБЛЕНО ---")

    except Exception as init_err:
        logging.critical(f"Помилка ініціалізації циклу бекапів: {init_err}")
        send_tg_message(
            f"<b>⚠️ КРИТИЧНА ПОМИЛКА РАННЕРА:</b>\n{init_err}",
            os.getenv("TG_BOT_ON"), os.getenv("TG_BOT_TOKEN"), os.getenv("TG_CHAT_ID")
        )
