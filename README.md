---
title: Lr3
emoji: 👁
colorFrom: purple
colorTo: pink
sdk: docker
app_port: 8000
pinned: false
---

ЛР3, вариант 7: перестановка цветовых каналов R, G, B у картинки (FastAPI).
Показывает гистограммы цветов и средний цвет по вертикали и горизонтали.

Запуск локально:

    pipenv sync
    pipenv run uvicorn fastlab:app --reload

Тесты:

    pipenv run python -m pytest my_tests.py -v