# Cutless Mode Guide

## What is Cutless Mode?

Cutless Mode is a revolutionary feature in CommercialBreaker that identifies commercial break points without physically cutting your video files. Instead of creating multiple file segments, it generates metadata that tells your playback system exactly where commercial breaks should occur, preserving space while delivering the authentic Toonami experience.

## Why Cutless Mode is the Future

### Key Benefits

1. **Space Efficiency**: Zero additional disk space required
2. **Speed**: Much faster processing after initial detection phase
3. **Flexibility**: Easy to adjust break points without re-processing files
4. **Simplicity**: No file management headaches with multiple parts
5. **Preserves Metadata**: Since files remain intact, Plex retains all metadata
   - Beautiful episode thumbnails display correctly
   - Full episode descriptions remain available
   - Series information stays complete
   - No more generic "Part 1", "Part 2" entries losing context

### How It Works

Instead of cutting `Naruto - S01E01.mkv` into:
- `Naruto - S01E01 - Part 1.mkv`
- `Naruto - S01E01 - Part 2.mkv`
- `Naruto - S01E01 - Part 3.mkv`

Cutless Mode creates metadata like:
```
Naruto - S01E01.mkv
  Break 1: Start at 0:00, End at 7:23
  Break 2: Start at 7:53, End at 15:47
  Break 3: Start at 16:17, End at 22:30
```

## Important Caveats

### 1. Platform Requirement

Cutless Mode needs a player that understands start/end timestamps:

- **DizqueTV 1.7+**: we probe `/templates/program-config.html` for `movieAdvancedOpen`
- **ComBreakDirect**: native, forced on, no DizqueTV involved
- **Tunarr**: not yet. Traditional cuts only.

### 2. Beta Status

Cutless Mode is currently in beta. What this means:
- Most functionality works great
- Occasional hiccups may occur
- We're actively improving based on user feedback
- Given that it doesn't use disk space, there's minimal risk in trying it

### 3. Platform Limitations

- **DizqueTV 1.7+ or ComBreakDirect**: Supported platforms for Cutless Mode
- **Not Compatible with Tunarr**: The required timestamp features aren't available
- **Future Platform Support**: We're exploring adding support for other platforms

### 4. ComBreakDirect + Cutless Mode Pairing

Cutless Mode and ComBreakDirect are designed together. ComBreakDirect channels are *required* to run in Cutless Mode — the streaming server reads start/end timestamps directly from the cutless database tables to perform virtual cuts at playback time. As a side effect, all the infrastructure that makes infinite ComBreakDirect channels work (the `LineupExtender` watchdog, `InfiniteChannelExtender`'s per-extension table generation, `LoadingDock.format_extension`'s anchored timestamp insertion) operates on cutless data exclusively. If you're using ComBreakDirect, you're using Cutless Mode whether you set the checkbox or not — and you get the auto-extending channel as a bonus.

## Installation & Setup

### Step 1: Install DizqueTV 1.7+

```bash
# Clone the official DizqueTV repo
git clone https://github.com/vexorian/dizquetv.git
cd dizquetv
```
then either 
```bash
docker build -t dizquetv . 

docker run -d -p 8000:8000 --name dizquetv dizquetv
```
or if you prefer to run it directly:

```bash
# Install and run
npm install
npm start
```

### Step 2: Enable Cutless Mode

#### Understanding the Checkboxes

CommercialBreaker has several processing mode checkboxes that interact with each other:

- **Destructive Mode**: Deletes original files after processing (incompatible with Cutless)
- **Fast Mode**: Changes the processing priority see User Guides (incompatible with Low Power Mode)
- **Low Power Mode**: Does not use silent black frame detection (incompatible with Fast Mode)
- **Cutless Mode**: Creates virtual cuts instead of physical files (incompatible with Destructive Mode)

**Important Checkbox Rules:**
- When you check **Cutless Mode**, **Destructive Mode** automatically unchecks (and vice versa)
- The Cutless Mode checkbox appears when you launched with `--cutless` (or `CUTLESS=true`) *and* the platform can do it. Tunarr hides it / forces it off. ComBreakDirect forces it on. DizqueTV keeps it if the 1.7+ probe succeeds.

#### For TOM (GUI)
1. Launch with cutless flag:
   ```bash
   python3 main.py --tom --cutless
   ```
2. The Cutless Mode checkbox will appear in the interface
3. Check the box before processing

#### For Absolution (Web)
1. Launch with cutless flag:
   ```bash
   python3 main.py --webui --cutless
   ```
2. The Cutless Mode option will be available in settings

#### For Clydes (CLI)
1. Launch with cutless flag:
   ```bash
   python3 main.py --clydes --cutless
   ```
2. You'll be prompted about using Cutless Mode during setup

#### For Docker

`CUTLESS=true` is already in the image. If you are using DizqueTV, that box still needs to be 1.7+ and reachable from the container. If you are using ComBreakDirect, you do not need DizqueTV at all — publish 8083 and you are the tuner.

**Upgrading?** [Back up and verify your lineup and database](Docker-Setup.md#before-replacing-a-container) before replacing the container, even with `docker compose up`. Keep `/app/working` mounted: both Docker servers use `combreak_direct/channels.json` there by default.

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

`CUTLESS=true` is already in the image. Port 8083 is ComBreakDirect.

#### Unraid Installation

Same as Docker. Community App Store install enables Cutless by default. Pair it with DizqueTV 1.7+ *or* just use ComBreakDirect from the same container (port 8083) and skip DizqueTV entirely. Tunarr still means traditional cuts.

## Usage Workflow

### 1. Detection Phase (Same as Traditional)
- Commercial break points are detected using the same methods:
  - Chapter markers (fastest)
  - Plex timestamps
  - Silent/black frame detection
- This phase takes the same time regardless of mode

### 2. Processing Phase (Much Faster!)
- Instead of cutting files, metadata is generated instantly
- Database entries are created with:
  - Original file paths
  - Start/end timestamps for each segment
  - Show and episode information

### 3. Channel Creation
- When creating your DizqueTV channel, the system:
  - References original files in your Anime library
  - Adds timestamp metadata to each program entry
  - DizqueTV handles playback seamlessly

### 4. Playback Experience
- Videos start and stop at exact timestamps
- Commercial breaks occur naturally
- No visual difference from traditionally cut files
- Smoother transitions in many cases

## Bonus Tips

### DizqueTV EPG Configuration

When using DizqueTV 1.7+ with Cutless Mode, we recommend optimizing your EPG (Electronic Program Guide) settings for the best experience:

1. **Navigate to Channel Settings → EPG Tab**

2. **Enable "Merge adjacent programs with same content"**
   - This crucial setting makes split shows appear as a single program in your guide
   - Even though a show might be split into 5 parts for commercial breaks, viewers will see it as one continuous program
   - Creates a cleaner, more professional-looking guide

3. **Set "Minimum program duration to appear in the TV guide" to 60 seconds**
   - Default is 300 seconds (5 minutes), which is too long for split content
   - Many segments (like show intros) are shorter than 5 minutes
   - Setting to 60 seconds ensures all parts appear and merge properly
   - Results in smoother guide navigation and better viewing experience

These settings work perfectly with Cutless Mode's virtual cuts, giving you the authentic Toonami experience with a clean, easy-to-navigate program guide.

## Technical Details

### Database Structure

Cutless Mode creates special tables suffixed with `_cutless`:
- `lineup_vX_cutless`

These tables include:
- `filename`: Original file path
- `startTime`: Where to begin playback (milliseconds)
- `endTime`: Where to stop for commercial break (milliseconds)

### File Organization

With Cutless Mode:
- **Anime Library**: Keep your original files here
- **Toonami Library**: Only needs bumps and special content
- **Working Folder**: Stores metadata, not video files

Traditional mode would require duplicating your entire anime collection in cut form. Cutless Mode eliminates this redundancy.

## Troubleshooting

### "Cutless Mode disabled: Platform not supported"
- Ensure you selected DizqueTV, not Tunarr
- Verify your DizqueTV URL is accessible
- Check you're using DizqueTV 1.7+
- **Automatic Detection**: If the Cutless option is missing on the CommercialBreaker page, verify your DizqueTV version.

### Channel shows full episodes instead of segments
- Confirm you're using DizqueTV 1.7+
- Check that Cutless Mode was enabled during processing
- Verify the `_cutless` tables exist in your database

### Processing seems to skip the cutting phase
- This is normal! Cutless Mode doesn't physically cut files
- Check your database for virtual cut entries
- Look for "Cutless Mode: Finalizing lineup tables" in the status

## Best Practices

1. **Start Small**: Test with a few episodes first
2. **Verify DizqueTV Version**: Use DizqueTV 1.7+
3. **Check Status**: Look for "Cutless Mode enabled" in the logs
4. **Keep Originals**: Even though Cutless preserves files, maintain backups
5. **Report Issues**: Help us improve by reporting beta issues

## Future Development

We believe Cutless Mode represents the future of commercial injection because:

1. **Storage Efficiency**: As libraries grow, avoiding duplication becomes critical
2. **Speed**: Virtual cuts are instantaneous after detection
3. **Scalability**: Process thousands of episodes without storage concerns

We're actively working on:
- Tunarr compatibility
- Enhanced timestamp precision
- Additional platform support
- Performance optimizations

## Conclusion

While Cutless Mode is in beta, it's stable enough for daily use and offers compelling advantages over traditional cutting. The minimal risk (no disk space used, original files untouched) makes it worth trying, especially if you're:

- Limited on storage space
- Want faster processing

Give it a try - we think you'll agree it's the future of commercial injection!

---

*Note: Launch with `--cutless` (native) or `CUTLESS=true` (Docker, already set in the image). ComBreakDirect forces it on either way. Tunarr forces it off.*
