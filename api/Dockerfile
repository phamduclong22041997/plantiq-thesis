# PlantIQ API (Node.js BFF) — auth, session, gateway tới engine.
# Node 20 đã hết vòng đời (EOL) — không còn nhận bản vá bảo mật nào.
FROM node:22-alpine

WORKDIR /app
COPY package*.json ./
RUN npm install --omit=dev

COPY . .

ENV ENGINE_URL=http://engine:8000 \
    PORT=3000

EXPOSE 3000
CMD ["node", "src/server.js"]
