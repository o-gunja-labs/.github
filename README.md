# `.github` — профиль и автоматизация o'gunja labs

Служебный репозиторий организации [o'gunja labs](https://github.com/o-gunja-labs).

## Что внутри

- [`profile/README.md`](./profile/README.md) — главная страница организации на GitHub.
- [`profile/assets/`](./profile/assets/) — пиксель-арт баннеры и анимированные SVG (тёмная и светлая темы).
- [`scripts/update_profile.py`](./scripts/update_profile.py) — скрипт на стандартной библиотеке Python, который синхронизирует витрину публичных репозиториев и пересобирает SVG-карточку телеметрии.
- [`.github/workflows/update-profile.yml`](./.github/workflows/update-profile.yml) — расписание GitHub Actions (ежедневный автосинк и ручной `workflow_dispatch`).

## Локальный запуск обновления

```bash
python scripts/update_profile.py
```

Для повышенного лимита GitHub API можно передать токен через переменную `GITHUB_TOKEN` (или `GH_TOKEN`).
