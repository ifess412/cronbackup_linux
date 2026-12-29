FROM python:3.12-slim

# Вимикаємо буферизацію виводу для миттєвого відображення логів у docker logs
ENV PYTHONUNBUFFERED=1

# Встановлюємо cron та mariadb-client для роботи mariadb-dump
RUN apt-get update && apt-get install -y --no-install-recommends \
    cron \
    mariadb-client-core \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Інсталюємо стабільні бібліотеки Python (додаємо конектор для старої бази)
RUN pip install --no-cache-dir python-dotenv requests pymysql mysql-connector-python

COPY . /app/
RUN chmod +x /app/backup_script.py
RUN touch /var/log/cron.log

RUN echo "PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin" > /etc/cron.d/backup-cron && \
    echo "0 23 * * * root /usr/local/bin/python /app/backup_script.py >> /var/log/cron.log 2>&1" >> /etc/cron.d/backup-cron && \
    echo "" >> /etc/cron.d/backup-cron && \
    chmod 0644 /etc/cron.d/backup-cron

CMD env > /etc/environment && cron -f
