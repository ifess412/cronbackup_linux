FROM python:3.12-slim

# Встановлюємо cron та mariadb-client для роботи mariadb-dump
RUN apt-get update && apt-get install -y --no-install-recommends \
    cron \
    mariadb-client \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Інсталюємо стабільні бібліотеки Python (додаємо конектор для старої бази)
RUN pip install --no-cache-dir python-dotenv requests pymysql mysql-connector-python

COPY . /app/
RUN chmod +x /app/backup_script.py
RUN touch /var/log/cron.log

RUN echo "PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin" > /etc/cron.d/backup-cron && \
    echo "0 23 * * * root /usr/local/bin/python /app/backup_script.py > /proc/1/fd/1 2>/proc/1/fd/2" >> /etc/cron.d/backup-cron && \
    echo "" >> /etc/cron.d/backup-cron && \
    chmod 0644 /etc/cron.d/backup-cron

CMD env > /etc/environment && cron -f
