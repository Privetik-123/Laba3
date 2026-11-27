"""ЛР3, вариант 7.

Пользователь загружает картинку и задаёт порядок каналов (например, "grb").
Приложение переставляет цветовые каналы R, G, B и показывает графики:
  - распределение цветов (гистограммы);
  - средний цвет по вертикали и по горизонтали.
"""

import io
import os
import uuid

import numpy as np
import matplotlib

matplotlib.use("Agg")  # рисуем без окна, сразу в память
import matplotlib.pyplot as plt
from PIL import Image
import requests

from fastapi import FastAPI, Request, Form, File, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# ---------- Настройки ----------
UPLOAD_DIR = "static/uploaded"  # сюда складываем картинки и графики
CHANNEL_INDEX = {"r": 0, "g": 1, "b": 2}  # номер канала в массиве картинки
CHANNEL_COLORS = ["red", "green", "blue"]  # цвета линий на графиках

RECAPTCHA_SITE = os.getenv("RECAPTCHA_SITE", "6LfTdh8uAAAAAPzAiPTmjYt4WBt8UlHVl3q4ZVah")
RECAPTCHA_SECRET = os.getenv(
    "RECAPTCHA_SECRET", "6LfTdh8uAAAAADKa9dXlHIFsNAxue1BXsbwTtcmw"
)

app = FastAPI(title="ЛР3 — Вариант 7")
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# ---------- Обработка картинки ----------
def reorder_channels(img: Image.Image, order: str) -> np.ndarray:
    """Переставляет каналы по строке order: "grb" -> новый R = старый G и т.д."""
    if len(order) != 3 or sorted(order) != ["b", "g", "r"]:
        raise ValueError("Порядок должен быть перестановкой r,g,b (например, 'grb')")
    arr = np.array(img.convert("RGB"))  # массив высота x ширина x 3
    new_idx = [CHANNEL_INDEX[c] for c in order]
    return arr[..., new_idx]


# -----------разбиение фото-----------------------
def split_image(arr: np.ndarray, parts: int) -> list:
    """Делит изображение (numpy array) на указанное количество частей по горизонтали.
    Возвращает список массивов (частей)."""
    if parts < 1:
        raise ValueError("Количество частей должно быть больше нуля")
    # Делим высоту (строки) на равные куски
    h = arr.shape[0]
    chunk_size = max(1, h // parts)
    chunks = []

    for i in range(parts):
        start = i * chunk_size
        # Для последнего куска забираем всё до конца, чтобы не потерять остатки пикселей
        end = (i + 1) * chunk_size if i < parts - 1 else h
        chunks.append(arr[start:end, ...])

    return chunks


# ---------- Графики ----------
def figure_to_png(fig) -> io.BytesIO:
    """Превращает картинку matplotlib в PNG-байты (и освобождает память)."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def color_hist_figure(arr: np.ndarray, title: str) -> io.BytesIO:
    """Гистограмма: сколько пикселей имеют каждое значение R, G и B."""
    fig, ax = plt.subplots(figsize=(5, 3))
    for i, color in enumerate(CHANNEL_COLORS):
        ax.hist(arr[..., i].ravel(), bins=32, color=color, alpha=0.5, label=color)
    ax.set_title(title)
    ax.set_xlabel("Значение канала (0–255)")
    ax.set_ylabel("Число пикселей")
    ax.legend()
    return figure_to_png(fig)


def mean_profile_figure(arr: np.ndarray, axis: int, title: str) -> io.BytesIO:
    """Средний цвет вдоль картинки.

    axis=0 — усредняем по вертикали (по строкам): получаем одно число
             на каждый столбец, т.е. график зависит от x.
    axis=1 — усредняем по горизонтали (по столбцам): одно число на каждую
             строку, т.е. график зависит от y.
    """
    fig, ax = plt.subplots(figsize=(5, 3))
    for i, color in enumerate(CHANNEL_COLORS):
        ax.plot(arr[..., i].mean(axis=axis), color=color, label=color)
    ax.set_title(title)
    ax.set_xlabel("Номер столбца (x)" if axis == 0 else "Номер строки (y)")
    ax.set_ylabel("Среднее значение (0–255)")
    ax.legend()
    return figure_to_png(fig)


# ---------- Капча ----------
def verify_captcha(token: str) -> bool:
    """Спрашиваем у Google, прошёл ли пользователь капчу."""
    if not token:
        return False
    try:
        r = requests.post(
            "https://www.google.com/recaptcha/api/siteverify",
            data={"secret": RECAPTCHA_SECRET, "response": token},
            timeout=10,
        )
        return r.json().get("success", False)
    except (requests.RequestException, ValueError):
        return False  # Google недоступен или ответил не JSON — считаем, что не прошёл


# ---------- Маршруты ----------
def render_form(request: Request, error: str = None, status_code: int = 200):
    """Показывает форму; если есть error — с сообщением об ошибке."""
    return templates.TemplateResponse(
        request,
        "forms.html",
        {"site_key": RECAPTCHA_SITE, "error": error},
        status_code=status_code,
    )


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return render_form(request)


@app.get("/image_form", response_class=HTMLResponse)
async def form_get(request: Request):
    return render_form(request)


@app.post("/image_form", response_class=HTMLResponse)
async def form_post(
    request: Request,
    order: str = Form(...),
    parts: int = Form(1),  # <--- НОВОЕ: количество частей
    resp: str = Form(""),
    files: UploadFile = File(...),
):
    # 1. Проверяем капчу
    if not verify_captcha(resp):
        return render_form(request, "Подтвердите, что вы не робот (капча)", 400)

    # 2. Читаем картинку
    try:
        img = Image.open(io.BytesIO(await files.read())).convert("RGB")
    except Exception:
        return render_form(request, "Не удалось прочитать изображение", 400)

    # 3. Переставляем каналы
    order = order.strip().lower()
    try:
        new_arr = reorder_channels(img, order)
    except ValueError as e:
        return render_form(request, str(e), 400)

    # 4. Сохраняем обе картинки (PNG — без потери качества)
    name = uuid.uuid4().hex
    img.save(f"{UPLOAD_DIR}/orig_{name}.png")
    Image.fromarray(new_arr).save(f"{UPLOAD_DIR}/new_{name}.png")

    # 5. НОВОЕ: Разбиваем новое изображение на части и сохраняем
    try:
        chunks = split_image(new_arr, parts)
    except ValueError as e:
        return render_form(request, str(e), 400)

    chunk_names = []
    for i, chunk in enumerate(chunks):
        chunk_name = f"part_{i}_{name}.png"
        Image.fromarray(chunk).save(f"{UPLOAD_DIR}/{chunk_name}")
        chunk_names.append(chunk_name)

    # 6. Рисуем и сохраняем графики
    orig_arr = np.array(img)
    figures = {
        "hist_orig": color_hist_figure(orig_arr, "Исходное — распределение цветов"),
        "hist_new": color_hist_figure(new_arr, "Новое — распределение цветов"),
        "meanV_orig": mean_profile_figure(
            orig_arr, 0, "Среднее по вертикали — исходное"
        ),
        "meanV_new": mean_profile_figure(new_arr, 0, "Среднее по вертикали — новое"),
        "meanH_orig": mean_profile_figure(
            orig_arr, 1, "Среднее по горизонтали — исходное"
        ),
        "meanH_new": mean_profile_figure(new_arr, 1, "Среднее по горизонтали — новое"),
    }
    for key, buf in figures.items():
        with open(f"{UPLOAD_DIR}/{key}_{name}.png", "wb") as f:
            f.write(buf.getvalue())

    # 7. Показываем страницу с результатом
    return templates.TemplateResponse(
        request,
        "image.html",
        {"order": order, "name": name, "chunk_names": chunk_names, "parts": parts},
    )
