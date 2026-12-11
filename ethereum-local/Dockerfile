FROM node:22.16.0-bookworm-slim

WORKDIR /app

COPY package.json ./

RUN npm install --no-audit --no-fund

COPY hardhat.config.cjs ./
COPY contracts ./contracts

EXPOSE 8545

CMD ["npm", "run", "chain"]
