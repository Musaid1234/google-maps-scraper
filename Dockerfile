FROM node:20-slim

# Install Python and system dependencies for Playwright
RUN apt-get update && apt-get install -y \
    python3 \
    python3-pip \
    python3-venv \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    libpango-1.0-0 \
    libatk-1.0-0 \
    libcairo2 \
    libgtk-3-0 \
    libgdk-pixbuf2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy Python files first
COPY requirements.txt ./
COPY *.py ./

# Install Python dependencies
RUN python3 -m venv venv && \
    venv/bin/pip install --no-cache-dir -r requirements.txt && \
    venv/bin/python3 -m playwright install chromium && \
    venv/bin/python3 -m playwright install-deps chromium

# Create symlink for python (so 'python' command works)
RUN ln -s /app/venv/bin/python3 /usr/local/bin/python

# Copy frontend
COPY frontend ./frontend
WORKDIR /app/frontend

# Install Node.js dependencies
RUN npm install

# Build Next.js app
RUN npm run build

WORKDIR /app

EXPOSE 3000

# Start the application
WORKDIR /app/frontend
CMD ["npm", "start"]

