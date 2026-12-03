FROM node:26-bookworm-slim AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Build-only placeholders. Azure supplies the real dynamic variables at startup.
RUN PUBLIC_SUPABASE_URL=https://supabase-build.invalid \
    PUBLIC_SUPABASE_PUBLISHABLE_KEY=build-only-placeholder \
    BACKEND_API_URL=http://backend-build.invalid \
    npm run build

RUN npm prune --omit=dev --ignore-scripts

FROM node:26-bookworm-slim AS runtime

WORKDIR /app

ENV NODE_ENV=production \
    HOST=0.0.0.0 \
    PORT=3000 \
    BODY_SIZE_LIMIT=6M

COPY --from=build /app/package.json ./package.json
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/build ./build

USER node

EXPOSE 3000

CMD ["node", "build"]
