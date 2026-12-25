FROM node:20-alpine

# Build and serve the React dashboard from a lightweight Node development image.
# All source mounts and package installs remain local to this container's work directory.

WORKDIR /app
COPY --chown=node:node package*.json ./
USER node
RUN npm ci --no-audit --no-fund
COPY --chown=node:node . .
EXPOSE 5173
HEALTHCHECK --interval=15s --timeout=5s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:5173').then(r => { if (!r.ok) process.exit(1) }).catch(() => process.exit(1))"
CMD ["npm", "run", "dev"]
