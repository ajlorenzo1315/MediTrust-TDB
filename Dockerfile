FROM node:22.16.0-bookworm-slim

WORKDIR /app

COPY package.json ./

RUN npm install --omit=dev --no-audit --no-fund

COPY ethereum-local/hardhat.config.cjs \
     ./ethereum-local/hardhat.config.cjs

COPY ethereum-local/contracts \
     ./ethereum-local/contracts

COPY src ./src

COPY tests ./tests

ENV NODE_ENV=production

CMD ["node", "src/server.mjs"]
