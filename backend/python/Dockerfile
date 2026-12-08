# Python 侧镜像（agent-runtime 与 media-gateway 共用）。构建上下文是 backend/python。
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . /app
ENV PYTHONUNBUFFERED=1
EXPOSE 8001
CMD ["python", "-c", "print('agent-runtime 由控制面拉子进程，不入镜像常驻进程')"]
