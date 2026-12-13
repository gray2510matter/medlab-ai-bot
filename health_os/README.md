MedLab Health OS
Эволюция проекта: от Telegram-бота MedLab AI к системе поддержания здоровья MedLab Health OS (веб-приложение + Telegram Mini App на ҚАЗ / РУС / ENG).
Живой прототип (24/7): https://medlab-ai-bot-6el7.onrender.com
Тестовый вход: логин и пароль не требуются — Демо-режим в 1 клик (данные каждого устройства изолированы)
Telegram-бот (уведомления и Mini App): https://t.me/MedLab_Health_OS_Dev_bot
Актуальная ветка: `sprint-2-health-os`
Команда Gray Matter (АЖиОЗ 25-10 · ҚазБСҚА)
Участник	Роль
Карбоз Тарлан Талапұлы	Жоба жетекшісі (капитан)
Нұролла Ерасыл Ерланұлы	Дизайнер және баяндамашы
Жусупов Даулет Айдарбекович	Прототип әзірлеушісі
Хамыт Нұркен Нурсейтұлы	ЖИ инженері және деректер талдаушысы
Для кого и что делает
Целевая аудитория: занятые люди 18–35 лет (студенты и работающие специалисты), которым нужно понимать анализы крови и поддерживать базовый режим здоровья за ~10 секунд в день — без подсчёта калорий и без установки отдельного приложения.
4 главные вкладки:
Басты бет — быстрый дневник дня (сон, питание, движение, стресс), фокус дня и оценка вероятности дефицитов.
Талдаулар — загрузка PDF/фото бланков, проверка 37 биомаркеров (нормы 18–50 лет с учётом пола), «Светофор» и сроки пересдачи.
Қорытындылар — статистика сна, питания, воды и активности за 7–30 дней.
ЖИ-Ассистент + Профиль — безопасный ассистент с памятью диалога (8 сообщений), выбор языка (ҚАЗ / РУС / ENG) и Telegram-напоминания (проверка каждые 30 сек).
Гибридная архитектура ИИ (3 уровня)
Python-правила (без галлюцинаций): расчёт норм по 37 биомаркерам, конвертация единиц, сроки пересдачи и мгновенный экстренный триаж 103 / 112 до обращения к ИИ.
Локальная ML-модель CDC NHANES 2017–2018 (SHAP): вероятностная оценка рисков дефицита ферритина, гемоглобина и витамина D с прозрачным объяснением вклада факторов образа жизни.
Google Gemini: чтение PDF/фото бланков (исходные файлы не сохраняются на сервере), разбор записей питания (включая фрукты и несколько категорий сразу) и диалог в ИИ-Ассистенте со строгим запретом на диагнозы и назначение дозировок.
> MedLab Health OS не является медицинским изделием, не ставит диагнозы и не назначает лекарства или дозировки БАД.
Карта папок (`sprint-2-health-os`)
Папка / файл	Назначение
`health_os/backend/`	FastAPI-сервер (`app/main.py`, `requirements.txt`, API, правила 37 маркеров, ML-инференс, Gemini, Telegram-бот)
`health_os/frontend/`	React + Vite + Tailwind Mini App и веб-интерфейс (`package.json`, `src/`)
`health_os/ml/`	Обучение ML-модели (`train_nhanes.py`, `MODEL_CARD.md`, артефакты `artifacts/`)
`health_os/build.sh`	Скрипт сборки фронтенда и установки зависимостей бэкенда для Render
`health_os/.env.example`	Шаблон переменных окружения
`nhanes_data/`	Открытые таблицы CDC NHANES 2017–2018 для обучения ML
`_exam_submission/`	Чистый финальный пакет для сдачи экзамена
`_remotion_video/`	Исходники и рендер демонстрационного видео
`_archive_sprints/`	Архив старых черновиков спринтов и ранних версий
Локальный запуск
Скопируйте `health_os/.env.example` в `health_os/.env` и при необходимости заполните переменные:
`GEMINI_API_KEY` (и `GEMINI_MODEL=gemini-flash-latest`) — для Google Gemini
`DATABASE_URL` — Neon PostgreSQL (если оставить пустым, автоматически включится локальный SQLite `health_os_dev.db`)
`APP_SECRET_KEY` — секрет подписи сессий
`DEV_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `MINI_APP_URL`, `CRON_SECRET` — для Telegram-бота и напоминаний
1. Backend (`health_os/backend`):
```bash
cd health_os/backend
python -m venv ../.venv
# Windows: ..\.venv\Scripts\activate  |  macOS/Linux: source ../.venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
2. Frontend (`health_os/frontend`):
```bash
cd health_os/frontend
npm install
npm run dev
```
Деплой на Render (Free):
Branch: `sprint-2-health-os` · Root Directory: `health_os`
Build Command: `bash build.sh`
Start Command: `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
