# Two stages: the first has a compiler for the C++ module, and the second keeps
# only the result, so the final image is smaller and has fewer tools to misuse.
FROM python:3.11-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends g++
RUN python -m venv /venv
ENV PATH="/venv/bin:$PATH"
WORKDIR /src
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY native ./native
RUN pip install --no-cache-dir ./native

FROM python:3.11-slim
RUN useradd --create-home app
COPY --from=build /venv /venv
ENV PATH="/venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /app
COPY --chown=app . .
# Train while building, so starting up is quick.
RUN python -m detector.train && chown app detector/model.joblib
USER app
EXPOSE 8000
CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8000"]
