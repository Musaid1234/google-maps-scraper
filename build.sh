#!/bin/bash
# Build script for Render deployment

set -e

echo "Installing Python dependencies..."
apt-get update
apt-get install -y python3 python3-pip

echo "Installing Python packages..."
pip3 install -r requirements.txt

echo "Installing Playwright browser..."
python3 -m playwright install chromium
python3 -m playwright install-deps chromium

echo "Installing Node.js dependencies..."
cd frontend
npm install

echo "Building Next.js app..."
npm run build

echo "Build complete!"

