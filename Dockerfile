FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PUBLIC_DEMO=1
RUN useradd -m -u 1000 researcher
WORKDIR /home/researcher/app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY app.py agents.py sources.py research_mcp.py mcp_tools.py assets.py ./
COPY static/ ./static/
COPY samples/portfolio.csv ./samples/
USER researcher
EXPOSE 7860
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]
