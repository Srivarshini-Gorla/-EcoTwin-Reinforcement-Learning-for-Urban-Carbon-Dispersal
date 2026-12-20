FROM node:20-alpine

# Build and serve the React dashboard from a lightweight Node development image.

WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
