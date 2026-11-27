FROM python:3.12-slim

WORKDIR /app

# Сначала зависимости (этот слой кэшируется, пока Pipfile не менялся)
COPY Pipfile Pipfile.lock ./
RUN pip install --no-cache-dir pipenv && \
    pipenv sync --system

# Hugging Face Spaces запускает контейнер не от root, поэтому создаём
# обычного пользователя, чтобы приложение могло писать в static/uploaded
RUN useradd -m -u 1000 user
COPY --chown=user . .
USER user

EXPOSE 8000

# Зависимости уже стоят в системе (--system), поэтому pipenv run не нужен
CMD ["uvicorn", "fastlab:app", "--host", "0.0.0.0", "--port", "8000"]