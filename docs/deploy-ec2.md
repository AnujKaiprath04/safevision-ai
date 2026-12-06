# Deploying SafeVision AI on AWS EC2

This guide puts the whole stack on one EC2 instance with `docker compose`, the same way CI runs it.

**How it was tested.** The `deploy-smoke` job in `.github/workflows/ci.yml` runs the same commands on every pull request, on a fresh Ubuntu machine:

- builds every image
- starts every service
- signs in through Nginx and calls the API
- checks that the vision worker starts the demo camera

It has not been run on an EC2 instance from this repository, because that needs your AWS account. The GPU path (step 7) is written from the NVIDIA and Docker documentation and has not been tested.

## 1. Pick an instance

| Use | Instance | Notes |
| --- | --- | --- |
| Demo, 1 to 3 cameras, CPU only | `t3.large` (2 vCPU, 8 GB) or `c6i.xlarge` (4 vCPU, 8 GB) | The CPU benchmark is in `research/metrics/benchmark/RESULTS.md`. Each camera is sampled at 5 frames per second. |
| More cameras, or faster video analysis | `g4dn.xlarge` (NVIDIA T4) | Needs the GPU override in step 7. |

- Disk: 30 GB gp3 is enough for the images, models and a few weeks of snapshots.
- AMI: Ubuntu Server 24.04 LTS.

**Security group:**

- Allow SSH (22) from your IP only.
- Allow HTTP (80) and HTTPS (443) from anywhere.
- Do **not** open 8000 (the API) or 8080. The browser should only reach the app through the HTTPS proxy in step 5.

## 2. Install Docker

```bash
ssh ubuntu@<public-ip>
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu && newgrp docker
docker compose version          # Compose v2 comes with Docker Engine
```

## 3. Get the code and configure `.env`

```bash
git clone https://github.com/AnujKaiprath04/safevision-ai.git && cd safevision-ai
cp .env.example .env
nano .env
```

Set at least:

| Key | Value |
| --- | --- |
| `JWT_SECRET` | The output of `openssl rand -hex 32` |
| `SEED_ADMIN_PASSWORD` | A strong password for the three seed users |
| `ENVIRONMENT` | `production` |
| `CORS_ORIGINS`, `FRONTEND_URL` | `https://<your-domain>` |
| `COOKIE_SECURE` | `true` (once HTTPS is on) |
| `GROQ_API_KEY` | Optional. Without it the Copilot answers in sources-only mode. |

`.env` stays on the server. It is in `.gitignore`; never commit it.

## 4. Start it

```bash
docker compose up -d --build          # first build takes about 10 minutes (PyTorch)
docker compose exec api python -m app.scripts.seed            # users + demo camera
docker compose exec api python -m app.scripts.seed_demo_week  # optional: a week of DEMO incidents
docker compose exec worker python -m app.scripts.seed_demo_knowledge   # optional: the SAMPLE SOP
docker compose ps                     # every service "running" or "healthy"
```

The app now listens on port 8080 of the instance. Its Nginx serves the frontend and proxies `/api` and the alert WebSocket to the API.

## 5. HTTPS

Point a domain (for example `safevision.example.org`) at the instance's Elastic IP. Then put Caddy in front, which gets and renews a Let's Encrypt certificate by itself:

```bash
sudo apt-get install -y caddy
echo 'safevision.example.org {
  reverse_proxy localhost:8080
}' | sudo tee /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Set `COOKIE_SECURE=true` and the `https://` origins in `.env`, then run `docker compose up -d` again.

## 6. Cameras

- Each camera's RTSP URL must be reachable from the instance. Usually that means a site VPN, or a camera gateway that pushes to the cloud.
- For a demo, upload a video file on the Cameras page instead.

## 7. GPU (g4dn)

1. Install the NVIDIA driver and the NVIDIA Container Toolkit. Follow NVIDIA's install guide for Ubuntu, then check that `nvidia-smi` works inside a container:

   ```bash
   docker run --rm --gpus all ubuntu nvidia-smi
   ```

2. Start with the GPU override. It rebuilds the vision and video workers with CUDA-enabled PyTorch and gives them the GPU:

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
   ```

3. Check the vision worker's log for the device it picked:

   ```bash
   docker compose logs vision | head
   ```

## 8. Operate it

| Task | Command |
| --- | --- |
| Update | `git pull && docker compose up -d --build` |
| Back up | `docker compose exec mongo mongodump --archive > backup-$(date +%F).archive`, and copy the `storage` volume (snapshots, heatmaps, videos, PDFs) |
| Logs | `docker compose logs -f api vision` (JSON lines; every request has a `request_id`, shown to users in error messages) |
| Stop | `docker compose down`. Add `-v` only if you also want to **delete all data**. |
