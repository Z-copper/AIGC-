# 控制面镜像。构建上下文是 backend/java。
FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /src
COPY pom.xml .
RUN mvn -B -q dependency:go-offline || true
COPY src ./src
RUN mvn -B -q package -DskipTests

FROM eclipse-temurin:17-jre
# 控制面要拉 python 子进程跑 agent-runtime，镜像里必须自带 Python
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pip \
    && pip3 install --no-cache-dir --break-system-packages pydantic langgraph httpx \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=build /src/target/control-plane-0.1.0.jar /app/control-plane.jar
EXPOSE 8080
ENTRYPOINT ["java", "-Dfile.encoding=UTF-8", "-jar", "/app/control-plane.jar"]
