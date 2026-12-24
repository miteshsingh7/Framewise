FROM node:22-slim
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package*.json .
RUN npm ci --no-audit --no-fund
COPY . .
ARG NEXT_PUBLIC_API_PORT=8123
RUN npm run build
CMD ["npm","start"]
