# Развёртывание на Alt Linux

## 1. Подготовка ОС

```bash
sudo apt-get update
sudo apt-get install -y docker-engine docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
newgrp docker
docker --version
docker compose version
```

## 2. Секреты

Файл `.env` создаётся один раз и в репозиторий не попадает (права 600):

```bash
cp .env.example .env
openssl rand -hex 32          # значение для JWT_SECRET_KEY
openssl rand -base64 24       # значение для POSTGRES_PASSWORD и DB_PASSWORD
chmod 600 .env
```

`POSTGRES_PASSWORD` и `DB_PASSWORD` должны совпадать: контейнер БД берёт пароль из первой переменной, приложение — из второй.

## 3. Сертификат

Для домена — Let's Encrypt:

```bash
sudo apt-get install -y certbot
sudo certbot certonly --standalone -d kino.example.ru
```

Для локальной проверки достаточно самоподписанного сертификата, положение файлов должно совпадать с путями из `deploy/nginx/nginx.conf`:

```bash
mkdir -p deploy/certs/live/kino.example.ru
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout deploy/certs/live/kino.example.ru/privkey.pem \
  -out deploy/certs/live/kino.example.ru/fullchain.pem \
  -subj "/CN=kino.example.ru"
```

## 4. Запуск

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f backend
```

Наряду с приложением поднимается PostgreSQL; файл `db/schema.sql` применяется автоматически при первом создании тома `pgdata`. На уже существующей базе таблица пользователей добавляется отдельной миграцией:

```bash
docker compose exec -T db psql -U cinema_app -d cinema_db < db/migrations/001_users.sql
```

## 5. Начальные пользователи

Каталог `testing` исключён из образа через `.dockerignore`, поэтому скрипт запускается из каталога `backend` на хосте — он подключается к контейнерной БД по адресу из `backend/.env`:

```bash
cd backend
DB_HOST=127.0.0.1 python testing/seed_users.py
```

Если база была создана до появления таблицы users (скрипты из `docker-entrypoint-initdb.d` выполняются только на пустом каталоге данных), сначала примените миграцию:

```bash
docker compose -p cinema exec -T db psql -U cinema_app -d cinema_db < db/migrations/001_users.sql
```

Скрипт создаёт три учётные записи (`admin`, `anna.smirnova`, `guest`) с хэшами bcrypt и выводит пароли в консоль.

## 6. Проверка

```bash
curl -kI https://kino.example.ru/            # 200 и заголовки безопасности
curl -kI http://kino.example.ru/             # 301 на https
curl -k https://kino.example.ru/health       # {"status":"ok"}
docker compose exec db psql -U cinema_app -d cinema_db -c "SELECT username, role FROM users;"
```

## 7. Обслуживание

```bash
docker compose pull                 # обновление базовых образов
docker compose up -d --build        # пересборка после изменений
docker image prune -f               # чистка неиспользуемых слоёв
docker compose down                 # остановка без потери данных
docker compose down -v              # остановка с удалением тома pgdata
```

Каталог `deploy/certs` и файл `.env` исключены из Git.

## 8. Если Docker Hub не отвечает

Ошибка `tls: failed to verify certificate: x509: certificate has expired or is not yet valid` означает рассинхронизацию часов, а не проблему с образами: сертификат реестра выпущен на конкретный интервал, и при сбитом времени проверка TLS не проходит ни для одного запроса.

```bash
date -u                      # сверить с реальным временем
timedatectl set-ntp true     # включить синхронизацию
```

Для Alt Linux со службой chronyd включите мгновенный скачок времени, дописав в `/etc/chrony.conf` строку `makestep 1.0 3`, затем:

```bash
systemctl enable --now chronyd
chronyc makestep
hwclock --systohc
```

Проверка:

```bash
curl -sI https://registry-1.docker.io/v2/ | head -1
```

Ответ `401 Unauthorized` означает, что TLS проходит (реестр всегда требует токен). После этого повторите `docker compose -p cinema up -d --build`.
