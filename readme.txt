# cronbackup
cronbackup -- Застосунок, який виконує бекап бази даних mysql (mariaDB) по розкладу
(crontab в linux або додайте .bat файл в event manager в windows).
Додатково застосунок виконує архівування бази в zip та вивантаження копії бекапу на FTPS сервер.
Автоматично виконується очищення застарілих архівів та надсилає звіт у telegram.

cronbackup_libux_5 -- Backup mysqlDB (or mariaDB) by crontab.
Ця версія застосунку для бекапів mysql старих версії 5.6 та 5.7

cronbackup_libux_10 -- Backup mysqlDB (or mariaDB) by crontab.
Для бекапу сучасних версій mysql 10+ можна використовувати застосунок cronbackup_libux_10

cronbackup_libux_20 -- Backup mysqlDB (or mariaDB) by crontab.
Покращена версія яка вміє оночасно робити бекап баз данних (і старих версій mysql 5.6 та 5.7, і сучасних mariadb 11.8). Також додана можливість робити бекапи для баз, що знаходяться на різних серверах.
Глобальні налаштування в файлі .env.
Налаштування доступу до серверів та баз даних у файлі backup_config.json


Гібридна функція: mariadb-dump для нових баз, Python для старих версій

Правильно вказуйте RUN_CMD для кожного сервера:
	• Коли скрипт бекапить MariaDB 11.8, у файлі .json має бути вказано: 
    "run_cmd": "mariadb-dump",
	• Коли цей же скрипт налаштовується на роботу з MySQL 5.7, обов'язково пропишіть у .json: 
    "run_cmd": "python-native",

Ручний запуск бекапу
sudo docker compose exec -it -w /app cronbackup /usr/local/bin/python backup_script.py
sudo docker compose exec -it cronbackup cat /app/backup_log.txt
sudo docker compose exec -it cronbackup cat /var/log/cron.log


