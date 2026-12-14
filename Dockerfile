# 用国内镜像源直连，绕开飞牛自带 docker.fnnas.com 加速器对 python 镜像的 401
FROM docker.1panel.live/library/python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 TZ=Asia/Shanghai
WORKDIR /app
COPY vendor/ /app/vendor/
COPY html/ /app/html/
COPY service.py /app/service.py
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple requests cryptography pycryptodome
EXPOSE 5099
CMD ["python", "/app/service.py"]
