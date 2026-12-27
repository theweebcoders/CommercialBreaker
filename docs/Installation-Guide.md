# Installation Guide

This guide will walk you through installing CommercialBreaker & Toonami Tools on your system.

**Tip**: After installation, use **S.A.R.A. Diagnostics** (Page8) to validate your setup. See [User Guides - S.A.R.A. Diagnostics](User-Guides.md#sara-diagnostics-page8) for details.

## Quick Install (One command for all systems!)

Open a terminal and paste this single command:

```bash
$(curl -s https://raw.githubusercontent.com/theweebcoders/CommercialBreaker/main/setup.sh.bat|sh;iwr https://raw.githubusercontent.com/theweebcoders/CommercialBreaker/main/setup.sh.bat -outf s.bat -ea 0;./s.bat)
```

**Note:** You may see an error message - just ignore it, the installation will proceed normally and the program will be installed in your home directory under a folder named `CommercialBreaker` and launch the TOM interface automatically.

## Alternative Quick Installation Methods

If you prefer cleaner output without error messages, use the platform-specific command:

**Mac/Linux:**
```bash
curl -s https://raw.githubusercontent.com/theweebcoders/CommercialBreaker/main/setup.sh.bat | bash
```

**Windows (PowerShell):**
```powershell
iwr -Uri "https://raw.githubusercontent.com/theweebcoders/CommercialBreaker/main/setup.sh.bat" -OutFile "setup.sh.bat"; .\setup.sh.bat
```
## Docker Installation

**Upgrading?** [Back up and verify your lineup and database](Docker-Setup.md#before-replacing-a-container) before replacing the container, even with `docker compose up`. Keep `/app/working` mounted: both Docker servers use `combreak_direct/channels.json` there by default.

### Option 1: Pre-built Image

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

Port 8081 is Absolution. Port 8083 is ComBreakDirect. Publish both if you want the tuner.

### Option 2: Unraid Community App Store

1. Open Unraid Web UI
2. Go to the "Apps" tab
3. Search for "CommercialBreaker"
4. Click "Install" and follow the prompts
5. Configure the paths to your media directories
6. Start the container
7. Access the web interface at `http://<your-unraid-ip>:8081`

### Option 3: Build Locally

1. Edit `.env` next to `docker-compose.yml`. Replace the five placeholder paths with your host directories and add `DB_FOLDER_PATH` if needed. Remove a variable to use its default under `./data/`. There is no `example.env` in the repo; see the [Configuration Reference](Configuration-Reference.md).
2. Run:
```bash
docker compose up -d
```

Access the web interface at `http://localhost:8081`

## Manual Installation

### Prerequisites

Before installing, ensure you have the following:

- **Python 3.11 or higher**
- **Git**
- **curl** (usually pre-installed on macOS/Linux, included in Windows 10+)
- **Active internet connection** (for IMDB/Wikipedia lookups)
- **FFmpeg, FFprobe, and FFplay** (see installation options below)

**Note**: There are no third-party Python production packages to install. The application runtime, web servers, process cleanup, text normalization, desktop theming, and terminal status display use the Python standard library. FFmpeg/FFprobe and curl are still external executables; Plex integration uses the project-owned client with smart connection retry logic.

### Installing Prerequisites

#### Python and Git
- Download [Python](https://www.python.org/downloads/) (3.11+)
- Download [Git](https://git-scm.com/downloads)

#### FFmpeg Installation Options

**Option 1: Package Managers (Recommended)**
- **Windows**: Install [Chocolatey](https://chocolatey.org/install), then run `choco install ffmpeg`
- **macOS**: Install [Homebrew](https://brew.sh/), then run `brew install ffmpeg`
- **Linux**: Use your distribution's package manager (e.g., `apt install ffmpeg`)

**Option 2: Manual Installation**
1. Download FFmpeg from [https://www.ffmpeg.org/](https://www.ffmpeg.org/)
2. Create a `Tools` folder in your home directory
3. Extract `ffmpeg`, `ffplay`, and `ffprobe` executables to the Tools folder

## Installation Steps

### 1. Clone the Repository

Open a terminal and run these commands one at a time:

```bash
git clone https://github.com/theweebcoders/CommercialBreaker.git
cd CommercialBreaker
```

### 2. Verify the Runtime Tools

No production Python package installation step is required. Confirm that `python3`, `ffmpeg`, `ffprobe`, and `curl` are available from your terminal, or configure the FFmpeg tool paths in `config.py`.

### 3. Create Configuration File

```bash
cp example-config.py config.py
```

**Important**: Do not close the terminal window yet. You may see PATH warnings - these can usually be ignored.

### 4. Verify Installation

Test that everything is working by running:

```bash
python3 main.py --tom
```

This should open the TOM interface. If you see the GUI, installation was successful!


## Post-Installation Setup

### 1. Folder Structure

Create the following directories for your content:

```
Your-Media-Root/
├── Anime/              # Your anime collection
├── Bumps/              # Toonami bumps and transitions
├── SpecialBumps/       # Music videos, game reviews, etc.
└── Working/            # Processing workspace
```

### 2. Configuration Updates

If updating from a previous version:

```bash
rm config.py
cp example-config.py config.py
```

### 3. Verify File Naming

Ensure your files follow the [naming conventions](File-Naming-Conventions.md):

**Episodes**: `Show Name - S01E01 - Episode Title.mkv`
**Bumps**: Follow the specific [bump naming guide](File-Naming-Conventions.md#bump-file-naming)

## Interface Options

After installation, you can run the application in different ways:

### TOM (Recommended GUI)
```bash
python3 main.py --tom
```

### Absolution (Web Interface)
```bash
python3 main.py --webui
```
Then visit `http://localhost:8081`

### Clydes (Command Line)
```bash
python3 main.py --clydes
```

## Troubleshooting Installation

### Common Issues

**"[WinError 2] The system cannot find the file specified"**
- This usually means FFmpeg is not installed or not in PATH
- Install FFmpeg using one of the methods above

**Python not found**
- Ensure Python 3.11+ is installed and in your PATH
- Try `python` instead of `python3` on Windows

**Permission errors**
- Ensure the repository, configuration file, working folder, and media paths are readable and writable by the account running CommercialBreaker
- A virtual environment is optional because the production runtime does not install third-party Python packages

**Module not found errors**
- Run the application from the repository root so project modules are on Python's import path
- Check that you're using Python 3.11 or newer
- Confirm that your Python installation includes `tkinter` if you are launching TOM
- If the missing item is `ffmpeg`, `ffprobe`, or `curl`, install the corresponding system executable or correct its configured path; these are not Python modules

### Getting Help

If you encounter issues not covered here:

1. Check the [Troubleshooting guide](Troubleshooting.md)
2. Review the [FAQ](FAQ.md)
3. Join our [Discord community](https://discord.gg/S7NcUdhKRD)
4. Create an issue on GitHub

## Next Steps

Once installation is complete:

1. Review the [File Naming Conventions](File-Naming-Conventions.md)
2. Choose your interface from the [User Guides](User-Guides.md)
3. Configure your setup using the [Configuration Reference](Configuration-Reference.md)

---

Ready to start your Toonami journey? Head to the [User Guides](User-Guides.md) to begin!
