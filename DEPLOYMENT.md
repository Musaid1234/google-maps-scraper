# Deployment Guide - Google Maps Scraper

This application consists of:
- **Frontend**: Next.js application
- **Backend**: Python scraper (called via Next.js API routes)
- **Requirements**: Python 3.8+, Node.js 18+, Playwright

## ⚠️ Important: Vercel Limitation

**Vercel CANNOT be used** for this application because:
1. **Execution Time Limits**: Vercel serverless functions have a 10-second timeout (free) / 60-second (Pro) limit, but scraping takes 2-5+ minutes
2. **No Python Support**: Vercel doesn't support Python in serverless functions by default
3. **No Playwright**: Playwright browsers can't be installed in Vercel's serverless environment
4. **Long-running Processes**: The scraper needs to run for several minutes, which serverless functions don't support

## ✅ Free Deployment Options

### Option 1: Render (Free Tier) ⭐ Recommended Free Option

**Best for**: Free hosting, easy setup, good for testing/small projects

**Limitations**:
- Free tier: 750 hours/month (enough for always-on)
- Sleeps after 15 minutes of inactivity (wakes on request)
- Limited RAM (512MB) - may need to upgrade for large scrapes

**Steps**:

1. **Create account** at [render.com](https://render.com)
2. **Connect your GitHub repository**
3. **Create New Web Service**
4. **Settings**:
   - **Name**: google-maps-scraper
   - **Environment**: Docker
   - **Region**: Choose closest to you
   - **Branch**: main/master
   - **Root Directory**: (leave empty)
   - **Build Command**: `docker build -t app .`
   - **Start Command**: `docker run -p 3000:3000 app`

5. **Use the Dockerfile provided** (see Dockerfile in repo)
6. **Add Environment Variables** (if needed):
   - `NODE_ENV=production`
   - `PORT=3000`

**Note**: The free tier may struggle with Playwright. Consider upgrading to Starter ($7/month) for better performance.

---

### Option 2: Railway (Free Trial + Credits)

**Best for**: Easy deployment, $5 free credit monthly

**Steps**:

1. **Create account** at [railway.app](https://railway.app)
2. **New Project** → **Deploy from GitHub**
3. **Select your repository**
4. **Railway will auto-detect** and deploy
5. **If needed, add `railway.json`**:
   ```json
   {
     "build": {
       "builder": "DOCKERFILE",
       "dockerfilePath": "Dockerfile"
     }
   }
   ```

**Note**: Railway gives $5 free credit monthly, which should cover light usage.

---

### Option 3: Fly.io (Free Tier)

**Best for**: Docker deployments, good free tier

**Steps**:

1. **Install Fly CLI**:
   ```bash
   # Windows (PowerShell)
   powershell -Command "iwr https://fly.io/install.ps1 -useb | iex"
   ```

2. **Login**:
   ```bash
   fly auth login
   ```

3. **Create app**:
   ```bash
   fly launch
   ```

4. **Deploy**:
   ```bash
   fly deploy
   ```

**Free tier**: 3 shared VMs, 3GB persistent volume, 160GB outbound data

---

### Option 4: Self-Hosted (100% Free)

**Run on your own computer/server**

**Steps**:

1. **Install dependencies** (see README.txt)
2. **Run locally**:
   ```bash
   cd frontend
   npm run dev
   ```
3. **Access at**: `http://localhost:3000`
4. **Keep running**: Use `screen` or `tmux` to keep it running in background

**For 24/7 access**:
- Use your home computer (keep it on)
- Set up port forwarding on your router
- Use a free dynamic DNS service (noip.com, duckdns.org)
- Access via: `http://your-dynamic-dns:3000`

---

### Option 5: Oracle Cloud Free Tier (Best Free VPS)

**Best for**: Free VPS with full control (ALWAYS FREE)

**What you get**:
- 2 VMs with 1/8 OCPU and 1GB RAM each (or 1 VM with 2GB RAM)
- 200GB storage
- Forever free (not a trial!)

**Steps**:

1. **Sign up** at [cloud.oracle.com](https://cloud.oracle.com)
2. **Create Always Free VM** (Ubuntu 22.04)
3. **Follow VPS deployment steps** (see Option 6 below)
4. **Set up dynamic DNS** for free domain

**This is the BEST free option** if you want a real VPS!

---

## Paid Options (Better Performance)

### Option 6: VPS/Cloud Server (Recommended for Production)

**Best for**: Production use, full control

**Providers**: 
- **DigitalOcean**: $12/month (2GB RAM) - Use [this link](https://m.do.co/c/yourcode) for $200 credit
- **Hetzner**: €4.51/month (4GB RAM) - Great value!
- **AWS EC2**: t3.micro free tier (1 year), then ~$10/month
- **Linode**: $12/month (2GB RAM)

#### Steps:

1. **Set up a VPS** (Ubuntu 22.04 recommended)
   - Minimum: 2GB RAM, 2 CPU cores
   - Recommended: 4GB RAM, 4 CPU cores

2. **SSH into your server**:
   ```bash
   ssh root@your-server-ip
   ```

3. **Install dependencies**:
   ```bash
   # Update system
   apt update && apt upgrade -y

   # Install Node.js 18+
   curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
   apt install -y nodejs

   # Install Python 3.10+
   apt install -y python3 python3-pip python3-venv

   # Install Playwright system dependencies
   apt install -y \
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
     libgdk-pixbuf2.0-0
   ```

4. **Clone and set up the project**:
   ```bash
   # Install git if needed
   apt install -y git

   # Clone your repository (replace with your repo URL)
   git clone <your-repo-url> google-maps-scraper
   cd google-maps-scraper

   # Install Python dependencies
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   python3 -m playwright install chromium
   python3 -m playwright install-deps chromium

   # Install Node.js dependencies
   cd frontend
   npm install
   cd ..
   ```

5. **Build the Next.js app**:
   ```bash
   cd frontend
   npm run build
   cd ..
   ```

6. **Set up PM2 (Process Manager)**:
   ```bash
   npm install -g pm2

   # Use the ecosystem.config.js provided
   mkdir -p logs

   # Start the application
   pm2 start ecosystem.config.js
   pm2 save
   pm2 startup
   ```

7. **Set up Nginx (Reverse Proxy)**:
   ```bash
   apt install -y nginx

   # Create Nginx config
   cat > /etc/nginx/sites-available/google-maps-scraper << 'EOF'
   server {
       listen 80;
       server_name your-domain.com;

       location / {
           proxy_pass http://localhost:3000;
           proxy_http_version 1.1;
           proxy_set_header Upgrade $http_upgrade;
           proxy_set_header Connection 'upgrade';
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
           proxy_cache_bypass $http_upgrade;
           proxy_read_timeout 600s;
           proxy_connect_timeout 600s;
       }
   }
   EOF

   # Enable the site
   ln -s /etc/nginx/sites-available/google-maps-scraper /etc/nginx/sites-enabled/
   nginx -t
   systemctl restart nginx
   ```

8. **Set up SSL with Let's Encrypt**:
   ```bash
   apt install -y certbot python3-certbot-nginx
   certbot --nginx -d your-domain.com
   ```

9. **Set up firewall**:
   ```bash
   ufw allow 22/tcp
   ufw allow 80/tcp
   ufw allow 443/tcp
   ufw enable
   ```

---

### Option 7: Docker Deployment

**Best for**: Consistent environments, easy scaling

1. **Use the provided Dockerfile and docker-compose.yml**

2. **Build and run**:
   ```bash
   docker-compose build
   docker-compose up -d
   ```

---

## Comparison Table

| Option | Cost | Ease | Performance | Best For |
|--------|------|------|-------------|----------|
| **Oracle Cloud Free** | FREE | Medium | Good | Long-term free hosting |
| **Render Free** | FREE | Easy | Limited | Testing/Small projects |
| **Railway** | $5 credit/month | Easy | Good | Easy deployment |
| **Fly.io Free** | FREE | Medium | Good | Docker deployments |
| **Self-Hosted** | FREE | Hard | Good | Learning/Personal use |
| **VPS (Hetzner)** | €4.51/month | Medium | Excellent | Best value paid option |
| **VPS (DigitalOcean)** | $12/month | Medium | Excellent | Production |

---

## Recommended Free Option: Oracle Cloud Free Tier

**Why Oracle Cloud?**
- ✅ Forever free (not a trial!)
- ✅ 2GB RAM (enough for Playwright)
- ✅ Full VPS control
- ✅ Can handle production workloads
- ✅ No credit card required (in most regions)

**Steps**:
1. Sign up at cloud.oracle.com
2. Create "Always Free" VM (Ampere or Intel)
3. Follow VPS deployment steps (Option 6)
4. You have a free production server!

---

## Environment Variables (Optional)

Create a `.env` file or set environment variables:

```bash
NODE_ENV=production
PORT=3000
```

## Monitoring

### PM2 Monitoring:
```bash
pm2 status
pm2 logs
pm2 monit
```

### View logs:
```bash
# Application logs
tail -f logs/combined.log

# Python scraper logs
tail -f scraper.log
```

## Updates

To update the application:

```bash
# SSH into server
cd google-maps-scraper

# Pull latest changes
git pull

# Update Python dependencies (if needed)
source venv/bin/activate
pip install -r requirements.txt

# Update Node.js dependencies (if needed)
cd frontend
npm install
npm run build
cd ..

# Restart application
pm2 restart google-maps-scraper
```

## Troubleshooting

### Playwright browser not found:
```bash
python3 -m playwright install chromium
python3 -m playwright install-deps chromium
```

### Permission errors:
```bash
chmod +x venv/bin/python3
```

### Port already in use:
```bash
# Find process using port 3000
lsof -i :3000
# Kill it
kill -9 <PID>
```

### Memory issues:
- Increase server RAM
- Limit concurrent scraping jobs
- Use swap space if needed

## Security Considerations

1. **Use HTTPS** (Let's Encrypt)
2. **Set up firewall** (UFW)
3. **Keep dependencies updated**
4. **Use environment variables** for secrets
5. **Set up rate limiting** (if needed)
6. **Regular backups**

---

## Quick Start: Oracle Cloud Free Tier

1. **Sign up**: https://cloud.oracle.com (free account)
2. **Create VM**: Always Free → Ubuntu 22.04 → 2GB RAM
3. **SSH**: `ssh ubuntu@your-ip`
4. **Follow VPS steps** (Option 6 above)
5. **Done!** You have a free production server 🎉

