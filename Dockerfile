FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt requirements-ibkr.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "src.bot.service"]
