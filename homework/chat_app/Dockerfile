FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py guardrails.py ./

# -u for unbuffered stdout so print() output is visible immediately
CMD ["python", "-u", "main.py"]
