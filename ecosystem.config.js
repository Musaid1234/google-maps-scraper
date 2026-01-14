module.exports = {
  apps: [{
    name: 'google-maps-scraper',
    script: 'node_modules/next/dist/bin/next',
    args: 'start',
    cwd: './frontend',
    env: {
      NODE_ENV: 'production',
      PORT: 3000
    },
    error_file: './logs/err.log',
    out_file: './logs/out.log',
    log_file: './logs/combined.log',
    time: true,
    max_memory_restart: '1G',
    instances: 1,
    exec_mode: 'fork'
  }]
};

