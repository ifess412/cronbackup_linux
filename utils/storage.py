import os
import time
import logging
from datetime import datetime
from ftplib import FTP_TLS

import os
import logging
from datetime import datetime, timedelta

def clean_old_backups(db_name, backup_dir, days_to_keep):
    """Видаляє локальні файли, старіші за задану кількість днів."""
    deleted_files_count = 0
    now = datetime.now()
    cutoff_time = now - timedelta(days=int(days_to_keep))
    
    if not os.path.exists(backup_dir):
        return deleted_files_count

    # ВИПРАВЛЕНО: новий префікс згідно з вашим ім'ям файлу
    prefix = f"backup_{db_name}_"
    
    for filename in os.listdir(backup_dir):
        file_path = os.path.join(backup_dir, filename)
        
        if os.path.isfile(file_path) and filename.startswith(prefix):
            # Безпечніше парсити дату з імені, ніж вірити mtime операційної системи
            try:
                date_part = filename[len(prefix):].replace(".zip", "")
                file_date = datetime.strptime(date_part, "%Y-%m-%d_%H-%M")
                
                if file_date < cutoff_time:
                    os.remove(file_path)
                    deleted_files_count += 1
                    logging.info(f"[{db_name}] Автоочищення: видалено старий локальний файл {filename}")
            except ValueError:
                # Якщо файл не відповідає формату дати, пропускаємо його
                continue
            except Exception as e:
                logging.error(f"[{db_name}] Не вдалося видалити локальний файл {filename}: {e}")
                    
    return deleted_files_count

def clean_old_ftps_backups(ftps, db_name, days_to_keep):
    """Видаляє старі бекапи бази на FTPS-сервері на основі дати з імені файлу."""
    logging.info(f"[{db_name}] Перевірка старих бекапів на FTPS-сервері...")
    deleted_ftps_count = 0
    now = datetime.now()
    cutoff_time = now - timedelta(days=int(days_to_keep))
    
    try:
        files = ftps.nlst()
        # ВИПРАВЛЕНО: новий префікс згідно з вашим ім'ям файлу
        prefix = f"backup_{db_name}_"
        
        for file_path in files:
            filename = os.path.basename(file_path)
            
            if filename.startswith(prefix) and filename.endswith(".zip"):
                try:
                    # Зрізаємо префікс 'backup_cmtestdb1_'
                    date_part = filename[len(prefix):].replace(".zip", "")
                    # Парсимо '2026-07-23_00-58'
                    file_date = datetime.strptime(date_part, "%Y-%m-%d_%H-%M")
                    
                    if file_date < cutoff_time:
                        ftps.delete(file_path)
                        deleted_ftps_count += 1
                        logging.info(f"[{db_name}] FTPS-очищення: видалено старий файл {filename}")
                except ValueError:
                    continue
                except Exception as file_del_err:
                    logging.error(f"[{db_name}] Не вдалося видалити {filename} з FTPS: {file_del_err}")
                    
    except Exception as ftp_list_err:
        logging.error(f"[{db_name}] Помилка при отриманні списку файлів для очистки FTPS: {ftp_list_err}")
        
    return deleted_ftps_count

def upload_to_ftps_and_clean(local_file_path, db_name, ftp_config, days_to_keep):
    """Завантажує ZIP-архів на FTPS і запускає там очищення"""
    filename = os.path.basename(local_file_path)
    host = ftp_config.get('host')
    logging.info(f"Запуск завантаження {filename} на FTPS {host}...")
    deleted_ftp_count = 0
    try:
        ftps = FTP_TLS()
        ftps.connect(host, int(ftp_config.get('port', 21)), timeout=30)
        ftps.login(ftp_config.get('user'), ftp_config.get('pass'))
        ftps.prot_p()
        ftps.set_pasv(True)
        
        remote_dir = ftp_config.get('remote_dir')
        if remote_dir and remote_dir != "/":
            ftps.cwd(remote_dir)
            
        with open(local_file_path, 'rb') as file_to_upload:
            ftps.storbinary(f'STOR {filename}', file_to_upload)
            
        logging.info(f"Файл {filename} успішно завантажено на FTPS.")
        deleted_ftp_count = clean_old_ftps_backups(ftps, db_name, days_to_keep)
        ftps.quit()
        return True, "Успішно", deleted_ftp_count
    except Exception as ftp_err:
        error_msg = f"Помилка FTPS: {ftp_err}"
        logging.error(error_msg)
        return False, str(ftp_err), 0
