# Build stage
FROM python:3.11-slim AS builder

# Install Node.js 18
RUN apt-get update && apt-get install -y curl && \
    curl -fsSL https://deb.nodesource.com/setup_18.x | bash - && \
    apt-get install -y nodejs && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy TypeScript CLI and install npm dependencies
COPY package.json package-lock.json* ./
RUN npm ci --only=production && npm cache clean --force

# Copy source code
COPY tsconfig.json ./
COPY src/ ./src/

# Build TypeScript
RUN npm run build

# Production stage
FROM python:3.11-slim

# Install Node.js 18 runtime (without build tools)
RUN apt-get update && apt-get install -y curl && \
    curl -fsSL https://deb.nodesource.com/setup_18.x | bash - && \
    apt-get install -y nodejs && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy built artifacts from builder
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/dist ./dist
COPY --from=builder /app/src ./src

# Copy application files
COPY requirements.txt ./
COPY config.yaml ./
COPY data/ ./data/
COPY templates/ ./templates/

# Install Python production dependencies only
RUN pip install --no-cache-dir -r requirements.txt

# Create output directory
RUN mkdir -p output logs

# Environment variables
ENV NODE_ENV=production
ENV PYTHONUNBUFFERED=1

# Expose port for dashboard server
EXPOSE 3000

# Default command - runs analysis then starts dashboard server
CMD ["sh", "-c", "python -m src.cli --config config.yaml && node dist/index.js serve"]