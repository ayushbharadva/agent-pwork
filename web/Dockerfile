# The recipe for the web image.

# Part 1: the workshop. It installs all packages and builds the pages.
FROM node:22-alpine AS workshop
WORKDIR /srv
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY . .
# Next.js writes this address into the build. "api" is the name of the API container.
ARG API_URL=http://api:8000
RUN npm run build

# Part 2: the image that really runs. Only the finished pages and a small server.
FROM node:22-alpine
WORKDIR /srv
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=workshop /srv/.next/standalone ./
COPY --from=workshop /srv/.next/static ./.next/static
COPY --from=workshop /srv/public ./public
USER node
CMD ["node", "server.js"]
