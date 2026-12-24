FROM node:22-slim
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package*.json .
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build
CMD ["npm","start"]
