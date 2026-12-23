# 客服 Agent 统一镜像（规格 021 阶段四）
# 一个镜像跑全部角色：gateway / chat / kb / product / admin，由 compose 的 command 指定角色。
# 密钥、连接参数、运行态数据一律不进镜像：环境变量注入密钥与连接，数据卷挂载 data/ 与视频。
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Shanghai

WORKDIR /app

# 依赖单独一层，代码变动不重装
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 业务代码与数据访问层
COPY db.py migrate.py rag.py embedding.py products.py ontology_tool.py tools.py server.py ./
COPY docparse.py admin_view.py baseline.py visitlog.py product_center.py product_import.py governance_center.py product_open_api.py ontology_import.py ./
COPY services/ services/

# 前端：html/css/js 与拆分后的 admin 视图进镜像；视频与图片由数据卷挂载（运行态资源）
COPY public/*.html public/*.css public/*.js public/
COPY public/admin/ public/admin/
RUN mkdir -p /app/public /app/data

# 网关唯一对外端口；业务服务只监听容器内网络
EXPOSE 8000

# 默认起网关；compose 中各服务用 command 覆盖为对应角色
CMD ["python", "services/gateway.py"]
