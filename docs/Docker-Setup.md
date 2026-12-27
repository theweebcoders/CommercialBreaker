# Docker Setup Guide

Complete guide for running CommercialBreaker & Toonami Tools in Docker containers.

**Already have a container?** [Save and verify its state first](#before-replacing-a-container). The quick start is for new installs.

## Before replacing a container

Do this **before** `docker compose up` (even without `--build` or `--force-recreate`), `down`, `docker rm`, changing mounts or letting an updater replace the container. An old server can keep its entire lineup in the writable layer, even with `/data` mounted. A new container cannot recover that layer. Adding an empty bind over it is not a backup.

**Find the original.** Use a fresh Bash shell on the Docker host. From the original Compose project run `old=$(docker compose ps -a -q commercialbreaker)`. For standalone use `docker ps -a` and set `old=commercialbreaker` (or the actual name/ID). Confirm exactly one matching container, its mounts and the path the server opened:

```bash
docker inspect -f '{{.Name}} auto-remove={{.HostConfig.AutoRemove}} mounts={{json .Mounts}}' "$old"
docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$old" | grep -E '^(CBDIRECT_(DATA_ROOT|STORAGE_PATH)|DB_(DIR|PATH))='
docker logs "$old" 2>&1 | grep 'Ready with storage:'
```

Check any custom `config.py` too. For a running container, inventory the database and possible lineups:

```bash
docker exec -w /app "$old" python3 -c 'import config, pathlib
for path in (config.DATABASE_PATH, config.CBDIRECT_STORAGE_PATH,
             "/app/combreak_direct_data/channels.json", "/app/working/combreak_direct/channels.json"):
    print(path, "present" if pathlib.Path(path).is_file() else "not found")'
```

**Freeze writes without removing the container.** If `auto-remove=true` (`--rm`), **do not stop it**: use `docker pause "$old"` so the container and its anonymous volumes are not removed. Otherwise use `docker stop "$old"` unless already stopped. Confirm `docker inspect -f '{{.State.Status}}' "$old"` says `exited` or `paused`. If you cannot freeze or copy it, stop the upgrade.

**Copy to a new backup outside the project and mounts.** Run each applicable copy, including both lineups if present. For a stopped container without an inventory, try both. Only a confirmed missing file is optional. Copy any custom storage file separately as `custom.json`. Use the actual database path (Compose normally uses `/data/Toonami.db`; standalone can use `/app/Toonami.db`).

```bash
backup=$(mktemp -d "$HOME/commercialbreaker-backup.XXXXXXXX") || exit 1
echo "$backup"
docker cp "$old:/app/combreak_direct_data/channels.json" "$backup/legacy.json"
docker cp "$old:/app/working/combreak_direct/channels.json" "$backup/working.json"
# For a custom path, substitute its absolute container path:
# docker cp "$old:/actual/path/to/lineup.json" "$backup/custom.json"
db=/data/Toonami.db  # change to the actual path first
mkdir "$backup/db" && docker cp "$old:$db" "$backup/db/" || exit 1
# Keep any SQLite sidecars alongside it. Only skip files confirmed absent.
for suffix in -wal -shm -journal; do docker cp "$old:$db$suffix" "$backup/db/"; done
```

**Verify the backup.** Check that every file from the inventory is present and that the channel numbers and program counts match. Only if you have never created any channels, omit the missing-lineup check below. If a lineup is missing, a copy failed, the database is wrong, or two lineups differ, keep the original intact. Investigate the paths and compare the backups before choosing one. Do not guess from timestamps or merge the files blindly.

```bash
python3 - "$backup" "${db##*/}" <<'PY'
import json, pathlib, shutil, sqlite3, sys, tempfile
backup = pathlib.Path(sys.argv[1])
lineups = list(backup.glob("*.json"))
if not lineups:
    raise SystemExit("Missing lineup backup")
for path in lineups:
    channels = json.loads(path.read_text())["channels"]
    print(path.name, {n: len(ch["programs"]) for n, ch in channels.items()})
# Check a disposable copy so recovery cannot change the backup.
with tempfile.TemporaryDirectory() as tmp:
    folder = shutil.copytree(backup / "db", pathlib.Path(tmp) / "db")
    db = folder / sys.argv[2]
    if not db.is_file() or not db.stat().st_size:
        raise SystemExit("Missing or empty database")
    conn = sqlite3.connect(db)
    result = conn.execute("PRAGMA integrity_check").fetchall()
    conn.close()
    if result != [("ok",)]:
        raise SystemExit(f"Database check failed: {result}")
    print("Database check: ok")
PY
```

**Only proceed after `Database check: ok` and the expected lineup inventory.**

**Put the chosen lineup on persistent storage.** If it already lives on a directory bind or named volume, reuse that exact mount. For a bind, run `cmp "$backup/legacy.json" /actual/host/path/channels.json` (substitute the matching backup and host path); a nonzero exit means stop. For a named volume, confirm the same volume name and container path in the replacement configuration. Keep an existing `/app/combreak_direct_data` bind if it holds the chosen file.

For a lineup in the writable layer or an anonymous volume, copy to the **host** directory you will mount at `/app/working` (`WORKING_FOLDER_PATH`, default `./data/working` relative to the Compose file). Set these paths first. This example refuses to overwrite an existing file and compares the result byte for byte:

```bash
working="/absolute/path/to/your/Working"
chosen="$backup/legacy.json"  # or working.json or custom.json
target="$working/combreak_direct/channels.json"
mkdir -p "$working/combreak_direct" && cp -n "$chosen" "$target" && cmp "$chosen" "$target" && echo 'Lineup verified'
```

If the copy did not print `Lineup verified`, **do not replace the container**. Use an unused filename in the mounted directory if another file must stay there.

Update any old `CBDIRECT_STORAGE_PATH` or `CBDIRECT_DATA_ROOT` override to point to the restored location. If using a custom filename or both default locations hold lineups, explicitly select the file: for example, `-e CBDIRECT_STORAGE_PATH=/app/working/combreak_direct/channels.json` with `docker run`, or the equivalent under the Compose service's `environment`. Mount the directory, not just the JSON file: saves replace the file atomically. If you have never created a channel there is no lineup to copy.

Keep the same database and media mounts. If SQLite is in the writable layer or an anonymous volume, copy the verified DB folder to a **new** host directory (`dest="/absolute/new/database"; mkdir "$dest" && cp -R "$backup/db/." "$dest/" && diff -r "$backup/db" "$dest"`), bind it at `/data` and set `DB_DIR=/data` and `DB_PATH=/data/Toonami.db` (match the filename).

Compare the host sources, container paths and overrides in `docker compose config` or your new `docker run` arguments against your inventory and verified destinations. Confirm the storage directory is mounted read/write and the container user can create and rename files in it. Do not rely on anonymous volumes being reattached. Only after verification proceed to [Updating](#updating).

## Quick Start

### Option 1: Pre-built Image (Recommended)

```bash
docker run -p 8081:8081 -p 8083:8083 \
  -v "/path/to/your/Database:/data" \
  -e DB_DIR=/data -e DB_PATH=/data/Toonami.db \
  -v "/path/to/your/Anime:/app/anime" \
  -v "/path/to/your/Bumps:/app/bump" \
  -v "/path/to/your/SpecialBumps:/app/special_bump" \
  -v "/path/to/your/Working:/app/working" \
  -v "/path/to/your/Commercials:/app/commercials" \
  --name commercialbreaker \
  tim000x3/commercial-breaker:latest
```

### Option 2: Local Build

```bash
git clone https://github.com/theweebcoders/CommercialBreaker.git
cd CommercialBreaker
# Replace the .env placeholders with your host paths. Set DB_FOLDER_PATH too if needed.
docker compose up -d
```

---

## Environment Configuration

Two columns. Do not mix them up. We have watched people set `BUMPS_FOLDER` and then wonder why the lineup is empty.

**Host-side compose variables** (what you put in `.env` next to `docker-compose.yml` so compose can bind-mount):

```bash
ANIME_FOLDER_PATH=/path/to/your/anime
BUMP_FOLDER_PATH=/path/to/your/bumps
SPECIAL_BUMP_FOLDER_PATH=/path/to/your/special_bumps
WORKING_FOLDER_PATH=/path/to/your/working
COMMERCIAL_FOLDER_PATH=/path/to/your/commercials
DB_FOLDER_PATH=/path/to/your/database
```

The GitHub `.env` contains five placeholder paths. Replace those with your host paths or remove entries to use the defaults. Add `DB_FOLDER_PATH` to choose a different database directory. For unset variables, Compose defaults to `./data/anime`, `./data/bump`, `./data/special_bump`, `./data/working`, `./data/commercials`, and `./data/database`. There is no `example.env` in the repo. The checked-in `docker-compose.yml` *is* the example.

**In-container env vars** (what Python actually `os.getenv`s — already set by the Dockerfile / compose `environment:` block):

```bash
ANIME_FOLDER=/app/anime
BUMP_FOLDER=/app/bump
SPECIAL_BUMP_FOLDER=/app/special_bump
WORKING_FOLDER=/app/working
COMMERCIAL_FOLDER=/app/commercials
DB_DIR=/data
DB_PATH=/data/Toonami.db
CUTLESS=true
CBDIRECT_HOST=0.0.0.0          # optional override
CBDIRECT_PORT=8083             # optional override
INFINITE_EXTEND_LEAD_MS=10800000
```

`AutoDockerFolders.py` copies the in-container folder vars into SQLite `app_data` at boot so Absolution does not ask you to browse. Plural names (`BUMPS_FOLDER`, `SPECIAL_BUMPS_FOLDER`) are not read.

**Database Configuration**:
- `DB_FOLDER_PATH`: compose bind of the host folder onto `/data`. Persistence. Use it.
- `DB_DIR` / `DB_PATH`: what `config.py` reads inside the container
- `_pre_rendered_breaks` is created under `COMMERCIAL_FOLDER` at boot so ComBreakDirect does not race itself
- `channels.json` lives on the working mount by default. See [ComBreakDirect Channel Persistence](#combreakdirect-channel-persistence).

Full knob-by-knob: [Configuration Reference](Configuration-Reference.md).

### Path Requirements

**Folder paths must**:
- Use absolute paths from host system
- Point to existing directories
- Be accessible by Docker daemon
- Have appropriate read/write permissions

**Example structure**:
```
/media/anime/
├── Shows/              # → ANIME_FOLDER_PATH  →  /app/anime
├── Bumps/              # → BUMP_FOLDER_PATH   →  /app/bump
├── SpecialBumps/       # → SPECIAL_BUMP_FOLDER_PATH → /app/special_bump
└── Working/            # → WORKING_FOLDER_PATH → /app/working
```

---

## Docker Compose Setup

### Full docker-compose.yml

The file in the repo is smaller than this. This block is a worked example if you want DizqueTV/Plex in the same compose and a healthcheck; it is not a promise that we ship all of it. The bind-mount *names* below match the checked-in compose (`ANIME_FOLDER_PATH` → `/app/anime`, and so on).

```yaml
services:
  commercialbreaker:
    build:
      context: .
      dockerfile: Dockerfile
    # Or use pre-built image:
    # image: tim000x3/commercial-breaker:latest
    container_name: commercialbreaker
    ports:
      - "8081:8081"                 # Absolution
      - "8083:8083"                 # ComBreakDirect
    volumes:
      - type: bind
        source: ${DB_FOLDER_PATH:-./data/database}
        target: /data
      - type: bind
        source: ${ANIME_FOLDER_PATH:-./data/anime}
        target: /app/anime
      - type: bind
        source: ${BUMP_FOLDER_PATH:-./data/bump}
        target: /app/bump
      - type: bind
        source: ${SPECIAL_BUMP_FOLDER_PATH:-./data/special_bump}
        target: /app/special_bump
      - type: bind
        source: ${WORKING_FOLDER_PATH:-./data/working}
        target: /app/working
      - type: bind
        source: ${COMMERCIAL_FOLDER_PATH:-./data/commercials}
        target: /app/commercials
    environment:
      - ANIME_FOLDER=/app/anime
      - BUMP_FOLDER=/app/bump
      - SPECIAL_BUMP_FOLDER=/app/special_bump
      - WORKING_FOLDER=/app/working
      - COMMERCIAL_FOLDER=/app/commercials
      - DB_DIR=/data
      - DB_PATH=/data/Toonami.db
      - CUTLESS=true
      - CBDIRECT_HOST=0.0.0.0
      - CBDIRECT_PORT=8083
      - CBDIRECT_DATA_ROOT=${CBDIRECT_DATA_ROOT:-}
      - CBDIRECT_STORAGE_PATH=${CBDIRECT_STORAGE_PATH:-}
    restart: unless-stopped

  # Optional: Include DizqueTV
  dizquetv:
    image: vexorian/dizquetv:latest  # Use DizqueTV 1.7+
    container_name: dizquetv
    ports:
      - "8000:8000"
    volumes:
      - "./dizquetv-config:/home/node/app/.dizquetv"
      - "${ANIME_FOLDER_PATH:-./data/anime}:/media/anime:ro"
      - "${BUMP_FOLDER_PATH:-./data/bump}:/media/bumps:ro"
    restart: unless-stopped

  # Optional: Include Plex
  plex:
    image: plexinc/pms-docker:latest
    container_name: plex
    ports:
      - "32400:32400"
    volumes:
      - "./plex-config:/config"
      - "${ANIME_FOLDER_PATH:-./data/anime}:/media/anime:ro"
    environment:
      - PLEX_CLAIM=your-claim-token
    restart: unless-stopped
```

Keep the working bind across updates. If your own Compose file uses `CBDIRECT_DATA_PATH` for a legacy bind, [verify its contents before changing it](#before-replacing-a-container).

### Minimal Setup

For just CommercialBreaker, the checked-in compose is already the minimal setup. Publish 8083 if you want ComBreakDirect:

```yaml
services:
  commercialbreaker:
    image: tim000x3/commercial-breaker:latest
    ports:
      - "8081:8081"
      - "8083:8083"
    environment:
      - ANIME_FOLDER=/app/anime
      - BUMP_FOLDER=/app/bump
      - SPECIAL_BUMP_FOLDER=/app/special_bump
      - WORKING_FOLDER=/app/working
      - COMMERCIAL_FOLDER=/app/commercials
      - DB_DIR=/data
      - DB_PATH=/data/Toonami.db
      - CUTLESS=true
      - CBDIRECT_DATA_ROOT=${CBDIRECT_DATA_ROOT:-}
      - CBDIRECT_STORAGE_PATH=${CBDIRECT_STORAGE_PATH:-}
    volumes:
      - ${ANIME_FOLDER_PATH:-./data/anime}:/app/anime
      - ${BUMP_FOLDER_PATH:-./data/bump}:/app/bump
      - ${SPECIAL_BUMP_FOLDER_PATH:-./data/special_bump}:/app/special_bump
      - ${WORKING_FOLDER_PATH:-./data/working}:/app/working
      - ${COMMERCIAL_FOLDER_PATH:-./data/commercials}:/app/commercials
      - ${DB_FOLDER_PATH:-./data/database}:/data
```

---

## Container Management

### Starting Services

For an existing installation, [back up and verify first](#before-replacing-a-container). To resume a stopped container without recreating it, use `docker compose start`.

```bash
# Start all services
docker compose up -d

# Start specific service
docker compose up -d commercialbreaker

# View logs
docker compose logs -f commercialbreaker

# Check status
docker compose ps
```

### Updating

[Back up and verify first](#before-replacing-a-container), including before an ordinary `up`. Then use the command for **your** install:

```bash
# Packaged Compose (local build): update the source checkout first, keeping your .env
docker compose up -d --build commercialbreaker

# OR: Compose with an image instead of build
docker compose pull commercialbreaker && docker compose up -d commercialbreaker
```

For standalone, pull the desired image and repeat your `docker run` with the verified mounts, settings and a different name such as `--name commercialbreaker-next`. Keep the original stopped. If it is paused with `--rm`, unpausing and stopping it **removes it**; do that only after all backups and restored files are verified and before reusing ports or mounts.

Check `docker compose logs commercialbreaker` or `docker logs commercialbreaker-next` for `Ready with storage:` and the expected path. Confirm your channels at `http://localhost:8083/lineup.json` and check playback. A visible lineup alone does not prove the directory is writable. Check the logs for `Error saving channels` and verify the file on the mount after your next channel edit. If anything is missing, stop the replacement and check its mounts and overrides before creating channels. Retain the backups for recovery.

### Stopping Services

Use `docker compose stop` to stop without removing containers and `docker compose start` to resume. For standalone without `--rm`, use `docker stop` and `docker start` with the container name. `down` removes containers; `down -v` can also delete volumes.

---

## Volume Mounts Explained

### Content Volumes

```yaml
volumes:
  - "${ANIME_FOLDER_PATH}:/app/anime"        # Anime collection
  - "${BUMP_FOLDER_PATH}:/app/bump"          # Toonami bumps and transitions
  - "${SPECIAL_BUMP_FOLDER_PATH}:/app/special_bump"  # Music videos, extras
  - "${WORKING_FOLDER_PATH}:/app/working"    # Processing workspace (read/write)
  - "${COMMERCIAL_FOLDER_PATH}:/app/commercials"  # Pre-rendered commercial breaks
  - "${DB_FOLDER_PATH}:/data"                # {network}.db
```

### Data Persistence

Packaged Compose binds `DB_FOLDER_PATH` to `/data` and sets `DB_PATH=/data/Toonami.db`. The standalone example sets the same path explicitly. The image alone defaults to `{network}.db` beside `config.py`. Application logs go to stdout.

### ComBreakDirect Channel Persistence

`run_server.py` and the Absolution fallback share `/app/working/combreak_direct/channels.json`. Keep `/app/working` writable and persistent; `combreak_direct` is **not scratch space**. With no overrides, a lineup present only at `/app/combreak_direct_data/channels.json` stays in use there. Two distinct stores stop startup until you select one. Nothing is moved or merged.

`CBDIRECT_STORAGE_PATH` selects a file; `CBDIRECT_DATA_ROOT` selects a directory with `channels.json` underneath. The file override wins. These are **container** paths, and packaged Compose passes them through if set. Bind their parent storage too. [Verify existing state before any replacement](#before-replacing-a-container).

### Infinite Channel Background Activity

Each ComBreakDirect channel spawns a `LineupExtender` watchdog that arms a `threading.Timer` to fire `INFINITE_EXTEND_LEAD_MS` (default 3 hours) before the channel's last program ends. The timer runs inside the same CBD process — no extra containers, no extra ports, no extra mounts required. When it fires it runs `ShowScheduler` + `CutlessFinalizer` against the existing source database (`Toonami.db`) and appends the new chunk to `channels.json`.

This means:
- The watchdog needs Toonami.db to be the SAME database it was built against — don't blow away `Toonami.db` between sessions unless you also want to lose the cursor state.
- The watchdog needs the source media (mounted under `/app/anime`, `/app/bump`, etc.) to still be available — if you unmount or remove episodes from your media library, future extensions will be smaller or fail.
- The watchdog fires whether or not a client is currently streaming. Even with no Plex client connected, the channel grows on wall-clock time.

Override the lead time via env if you want a different runway buffer:

```yaml
environment:
  - INFINITE_EXTEND_LEAD_MS=21600000  # 6 hours, in ms
```

---

## Network Configuration

### Internal Communication

When running multiple containers, use internal networking:


```yaml
networks:
  default:
    name: toonami-network

services:
  commercialbreaker:
    networks:
      - default
    environment:
      - DIZQUETV_URL=http://dizquetv:8000
      - PLEX_URL=http://plex:32400

  dizquetv:
    networks:
      - default

  plex:
    networks:
      - default
```

### External Access

```yaml
services:
  commercialbreaker:
    ports:
      - "8081:8081"                     # Web interface (Absolution)
      - "8083:8083"                     # ComBreakDirect streaming server
    # Or bind to specific interface:
    # ports:
    #   - "192.168.1.100:8081:8081"
    #   - "192.168.1.100:8083:8083"
```

### Accessing Services

Once the container is running, access the following URLs:

**Absolution WebUI** (Main Interface):
- URL: `http://localhost:8081`
- Purpose: Main application interface for managing Toonami channel creation

**ComBreakDirect WebUI** (Quick Links):
- Landing Page: `http://localhost:8083/`
  - Setup instructions with copy buttons for tuner, playlist, and guide URLs
  - Plex, Jellyfin, and direct streaming configuration notes

**ComBreakDirect Streaming Endpoints**:
- M3U8 Playlist: `http://localhost:8083/playlist.m3u8`
- XMLTV Guide: `http://localhost:8083/api/xmltv.xml`
- Continuous MPEG-TS Stream: `http://localhost:8083/video/channel/1` (replace `1` with channel number)
- HDHomeRun Discovery: `http://localhost:8083/discover.json`

**Network Access**:
If accessing from other machines on the network, replace `localhost` with the Docker host's IP address (e.g., `http://192.168.1.100:8083/`).

---

## Security Considerations

### File Permissions

```bash
# Ensure Docker daemon can access folders
sudo chown -R 1000:1000 /path/to/anime
sudo chmod -R 755 /path/to/anime

# For working directory (needs write access)
sudo chmod -R 775 /path/to/working
```

### User Mapping

```yaml
services:
  commercialbreaker:
    user: "1000:1000"                   # Match host user
    # Or use environment variables:
    # user: "${UID}:${GID}"
```

### Read-Only Mounts

```yaml
volumes:
  - "${ANIME_FOLDER_PATH}:/app/anime:ro"     # Read-only anime
  - "${BUMP_FOLDER_PATH}:/app/bump:ro"       # Read-only bumps
  - "${WORKING_FOLDER_PATH}:/app/working:rw" # Read-write working
```

---

## Performance Optimization

### Resource Limits

```yaml
services:
  commercialbreaker:
    mem_limit: 8g                       # Memory limit
    cpus: 4                            # CPU limit
    ulimits:
      memlock:
        soft: -1
        hard: -1
    shm_size: 2g                       # Shared memory
```

### Storage Optimization

```yaml
services:
  commercialbreaker:
    volumes:
      - type: bind
        source: "${WORKING_FOLDER}"
        target: /app/working
        bind:
          propagation: cached           # Better performance
```

### Tmpfs for Temporary Files

```yaml
services:
  commercialbreaker:
    tmpfs:
      - /tmp:size=2G,uid=1000,gid=1000
      - /app/temp:size=5G
```

---

## Health Checks and Monitoring

### Health Check Configuration

```yaml
services:
  commercialbreaker:
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8081/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 60s
```

### Logging Configuration

```yaml
services:
  commercialbreaker:
    logging:
      driver: "json-file"
      options:
        max-size: "100m"
        max-file: "3"
    # Or use external logging:
    # logging:
    #   driver: syslog
    #   options:
    #     syslog-address: "tcp://logserver:514"
```

### Monitoring Commands

```bash
# View resource usage
docker stats commercialbreaker

# Monitor logs in real-time
docker logs -f commercialbreaker

# Check health status
docker inspect --format='{{.State.Health.Status}}' commercialbreaker

# Container details
docker inspect commercialbreaker
```

---

## Troubleshooting

### Common Issues

**Container won't start**:
```bash
# Check logs
docker logs commercialbreaker

# Verify environment
docker compose config

# Test volume mounts
docker run --rm -v "${ANIME_FOLDER}:/test" alpine ls -la /test
```

**Permission denied errors**:
```bash
# Fix ownership
sudo chown -R $(id -u):$(id -g) /path/to/working

# Check SELinux/AppArmor
ls -laZ /path/to/working
```

**Memory issues**:
```bash
# Increase memory limit
echo "vm.max_map_count=262144" | sudo tee -a /etc/sysctl.conf
sudo sysctl -p

# Monitor memory usage
docker stats --format "table {{.Container}}\t{{.CPUPerc}}\t{{.MemUsage}}"
```

### Container Shell Access

```bash
# Access running container
docker exec -it commercialbreaker /bin/bash

# Run temporary debug container
docker run --rm -it \
  -v "${ANIME_FOLDER_PATH}:/app/anime" \
  tim000x3/commercial-breaker:latest \
  /bin/bash
```

---

## Backup and Recovery

Follow [the backup and verification steps](#before-replacing-a-container) for both the database and channel state. Save your Compose file, `.env` and custom settings privately too. To recover, keep the current container stopped, restore verified copies into separate, unused host directories and point the mounts there. Preserve media paths. Follow [Updating](#updating) to check the restored lineup before retiring any backup.

---

## Integration with External Services

### Reverse Proxy (Nginx)

```nginx
server {
    listen 80;
    server_name commercialbreaker.local;

    location / {
        proxy_pass http://localhost:8081;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### SSL with Let's Encrypt

```yaml
services:
  commercialbreaker:
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.commercialbreaker.rule=Host(`commercialbreaker.yourdomain.com`)"
      - "traefik.http.routers.commercialbreaker.tls.certresolver=letsencrypt"
```

---

## Development Setup

### Local Development

```yaml
services:
  commercialbreaker-dev:
    build:
      context: .
      dockerfile: Dockerfile.dev
    volumes:
      - .:/app                          # Mount source code
      - "${ANIME_FOLDER}:/app/anime"
    ports:
      - "8081:8081"
      - "5678:5678"                     # Debug port
    environment:
      - DEBUG=true
```

### Multi-Architecture Builds

```bash
# Build for multiple architectures
docker buildx build --platform linux/amd64,linux/arm64 -t commercialbreaker:latest .

# Push multi-arch image
docker buildx build --platform linux/amd64,linux/arm64 -t user/commercialbreaker:latest --push .
```

---

## Production Deployment

### Docker Swarm

```yaml
version: '3.8'

services:
  commercialbreaker:
    image: tim000x3/commercial-breaker:latest
    deploy:
      replicas: 2
      update_config:
        parallelism: 1
        delay: 10s
      restart_policy:
        condition: on-failure
        delay: 5s
        max_attempts: 3
    networks:
      - toonami-network
```

### Kubernetes

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: commercialbreaker
spec:
  replicas: 1
  selector:
    matchLabels:
      app: commercialbreaker
  template:
    metadata:
      labels:
        app: commercialbreaker
    spec:
      containers:
      - name: commercialbreaker
        image: tim000x3/commercial-breaker:latest
        ports:
        - containerPort: 8081
        volumeMounts:
        - name: anime-storage
          mountPath: /app/anime
        - name: working-storage
          mountPath: /app/working
      volumes:
      - name: anime-storage
        persistentVolumeClaim:
          claimName: anime-pvc
      - name: working-storage
        persistentVolumeClaim:
          claimName: working-pvc
```

---

For more information:
- [Configuration Reference](Configuration-Reference.md) - Environment variables
- [Troubleshooting](Troubleshooting.md) - Common issues
- [Architecture Overview](Architecture-Overview.md) - System design
