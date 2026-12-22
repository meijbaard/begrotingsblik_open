# Bouwt de schil en zet hem met de gegevens in een nginx.
# Vanuit de hoofdmap van de repo: docker compose up -d --build
FROM node:22.23.5-alpine AS bouw
WORKDIR /bouw
COPY app/package.json app/package-lock.json ./
RUN npm ci
COPY app/ ./
# Met een basisdomein krijgt elke gemeente haar eigen subdomein (deploy/vps/).
ARG VITE_BASISDOMEIN=""
RUN VITE_BASISDOMEIN="$VITE_BASISDOMEIN" npm run build

FROM nginx:1.31.8-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY deploy/site.conf /etc/nginx/begrotingsblik-site.conf
COPY deploy/headers.conf /etc/nginx/begrotingsblik-headers.conf
COPY --from=bouw /bouw/dist /usr/share/nginx/html
COPY vendor /usr/share/nginx/html/vendor
COPY assets /usr/share/nginx/html/assets
COPY data /usr/share/nginx/html/data
