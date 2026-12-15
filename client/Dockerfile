# Development image for the React client (Vite dev server with hot reload).
FROM node:22-alpine

WORKDIR /app
RUN chown node:node /app
USER node

# Install dependencies first so they are cached between source changes.
COPY --chown=node:node package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY --chown=node:node . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]
