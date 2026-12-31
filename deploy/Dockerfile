# Bouwt de schil en zet hem met de gegevens in een nginx.
# Vanuit de hoofdmap van de repo: docker compose up -d --build
FROM node:22.23.5-alpine AS bouw
WORKDIR /bouw
COPY app/package.json app/package-lock.json ./
RUN npm ci
COPY app/ ./
# Met een basisdomein krijgt elke gemeente haar eigen subdomein (deploy/vps/).
ARG VITE_BASISDOMEIN=""
# De bezoekteller; leeg is niet tellen.
ARG VITE_STATISTIEK_SCRIPT=""
ARG VITE_STATISTIEK_ID=""
RUN VITE_BASISDOMEIN="$VITE_BASISDOMEIN" VITE_STATISTIEK_SCRIPT="$VITE_STATISTIEK_SCRIPT" \
    VITE_STATISTIEK_ID="$VITE_STATISTIEK_ID" npm run build
COPY deploy/deelnamen.mjs data/landelijk/gemeenten.json ./
RUN node deelnamen.mjs gemeenten.json > deelnamen.conf

FROM nginx:1.31.8-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY deploy/site.conf /etc/nginx/begrotingsblik-site.conf
COPY deploy/headers.conf /etc/nginx/begrotingsblik-headers.conf
COPY deploy/teller-in-csp.sh /tmp/teller-in-csp.sh
ARG VITE_STATISTIEK_SCRIPT=""
RUN sh /tmp/teller-in-csp.sh /etc/nginx/begrotingsblik-headers.conf "$VITE_STATISTIEK_SCRIPT" && rm /tmp/teller-in-csp.sh
COPY --from=bouw /bouw/deelnamen.conf /etc/nginx/conf.d/deelnamen.conf
COPY --from=bouw /bouw/dist /usr/share/nginx/html
COPY deploy/onderhoud.html /usr/share/nginx/onderhoud/onderhoud.html
COPY vendor /usr/share/nginx/html/vendor
COPY assets /usr/share/nginx/html/assets
COPY data /usr/share/nginx/html/data
