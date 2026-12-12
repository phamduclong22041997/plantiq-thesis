# PlantIQ Web (Angular) — build tĩnh rồi phục vụ bằng nginx (kèm reverse-proxy API).
# Node 20 đã hết vòng đời (EOL) — không còn nhận bản vá bảo mật nào.
FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npx ng build --configuration production

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
# Angular application builder xuất ra dist/web/browser
COPY --from=build /app/dist/web/browser /usr/share/nginx/html
EXPOSE 80
