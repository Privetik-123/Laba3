import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import fastlab


def make_test_image():
    arr = np.zeros((4, 4, 3), dtype=np.uint8)
    arr[..., 0] = 255  # R
    arr[..., 1] = 10  # G
    arr[..., 2] = 20  # B
    return Image.fromarray(arr)


def test_reorder_grb():
    out = fastlab.reorder_channels(make_test_image(), "grb")
    assert tuple(out[0, 0]) == (10, 255, 20)


def test_reorder_bgr():
    out = fastlab.reorder_channels(make_test_image(), "bgr")
    assert tuple(out[0, 0]) == (20, 10, 255)


def test_reorder_rgb_identity():
    out = fastlab.reorder_channels(make_test_image(), "rgb")
    assert tuple(out[0, 0]) == (255, 10, 20)


def test_reorder_invalid():
    try:
        fastlab.reorder_channels(make_test_image(), "rrr")
        assert False, "должно быть ValueError"
    except ValueError:
        pass


def test_reorder_wrong_length():
    try:
        fastlab.reorder_channels(make_test_image(), "rg")
        assert False, "должно быть ValueError"
    except ValueError:
        pass


def test_hist_figure_returns_png():
    buf = fastlab.color_hist_figure(np.array(make_test_image()), "test")
    assert buf.getvalue()[:8] == b"\x89PNG\r\n\x1a\n"


def test_mean_profile_figure_returns_png():
    buf = fastlab.mean_profile_figure(np.array(make_test_image()), 0, "test")
    assert buf.getvalue()[:8] == b"\x89PNG\r\n\x1a\n"


# ---------- Тесты веб-страниц ----------
@pytest.fixture
def client(monkeypatch, tmp_path):
    """Клиент без настоящей капчи Google; файлы пишем во временную папку."""
    monkeypatch.setattr(fastlab, "verify_captcha", lambda token: token == "ok")
    monkeypatch.setattr(fastlab, "UPLOAD_DIR", str(tmp_path))
    return TestClient(fastlab.app)


def png_bytes():
    buf = io.BytesIO()
    make_test_image().save(buf, format="PNG")
    return buf.getvalue()


def send(client, order="grb", resp="ok", data=None, parts=1):
    return client.post(
        "/image_form",
        data={"order": order, "resp": resp, "parts": parts},
        files={"files": ("a.png", png_bytes() if data is None else data, "image/png")},
    )


def test_form_page_opens(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "r, g, b" in r.text


def test_full_flow_saves_files(client, tmp_path):
    r = send(client, order="GRB ", parts=3)  # явно просим 3 части
    assert r.status_code == 200
    assert len(list(tmp_path.glob("*.png"))) == 11  # 8 старых + 3 части

    new_file = next(tmp_path.glob("new_*.png"))
    assert tuple(Image.open(new_file).getpixel((0, 0))) == (10, 255, 20)

    # Проверяем, что части действительно созданы
    parts_files = list(tmp_path.glob("part_*.png"))
    assert len(parts_files) == 3


def test_wrong_captcha(client, tmp_path):
    r = send(client, resp="bad")
    assert r.status_code == 400
    assert "капча" in r.text
    assert list(tmp_path.iterdir()) == []


def test_wrong_order_shows_error(client):
    r = send(client, order="rrr")
    assert r.status_code == 400
    assert "перестановкой" in r.text


def test_not_an_image(client):
    r = send(client, data=b"not an image")
    assert r.status_code == 400
    assert "изображение" in r.text


def test_split_image():
    arr = np.zeros((10, 10, 3), dtype=np.uint8)
    chunks = fastlab.split_image(arr, 3)
    assert len(chunks) == 3
    assert chunks[0].shape[0] == 3
    assert chunks[1].shape[0] == 3
    assert chunks[2].shape[0] == 4  # остаток должен уйти в последний кусок


def test_split_image_invalid():
    arr = np.zeros((10, 10, 3), dtype=np.uint8)
    try:
        fastlab.split_image(arr, 0)
        assert False, "должно быть ValueError"
    except ValueError:
        pass
