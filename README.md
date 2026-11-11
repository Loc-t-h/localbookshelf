# LocalBookshelf

A bookshelf view for a folder of books. Point it at a directory, get covers and
metadata. No reader, no library manager, no accounts.

```
echo 'LIBRARY_PATH=~/Books' > .env
localbookshelf serve
  → http://localhost:8080
```

**The library folder is read-only.** LocalBookshelf never renames, moves,
rewrites, converts or deletes anything in it. All state lives in a separate data
directory; delete it and a rescan rebuilds everything — the library path is
configuration, not state, so it survives that.

See [localbookshelf_specs.md](localbookshelf_specs.md) for the full spec and the
reasoning behind the scope.

## Install

Requires Python 3.11+.

```bash
uv sync                      # or: pipx install -e .
cp .env.example .env         # set LIBRARY_PATH to your books folder
uv run localbookshelf serve
```

Optional, for CBR comics: `brew install unar` (macOS) / `apt install unar` (Ubuntu).

## Usage

```bash
localbookshelf serve                  # index and serve (default command)
localbookshelf serve --host 0.0.0.0   # allow other devices on the LAN
localbookshelf serve --offline        # no Open Library lookups
localbookshelf serve --rescan         # re-parse every file, ignoring the cache

localbookshelf scan                   # index and exit
localbookshelf status                 # library statistics
localbookshelf roots                  # show the configured folders

localbookshelf export-overrides -o edits.json   # back up manual metadata edits
localbookshelf import-overrides edits.json
```

### Where the library path comes from

In precedence order:

1. A path passed to `serve` or `scan` — `localbookshelf serve ~/Comics`. A
   one-off: it overrides the configured path and is *not* remembered.
2. `$LIBRARY_PATH` in the real environment.
3. `LIBRARY_PATH` in the first `.env` found — the working directory, then
   `~/.config/localbookshelf/.env`. A variable already exported wins over the
   file.

Several folders at once: separate them with `:`.

```bash
LIBRARY_PATH="~/Books:/mnt/nas/comics"
```

`localbookshelf roots` prints what is configured and where it was read from. A
configured folder that is missing (an unplugged drive, say) is skipped with a
warning; the shelf only refuses to start if *none* of them exist.

### Resource use

Serving the shelf idles around 50 MB of RAM. A scan is the expensive part, and
its peak is set mostly by your *largest* files rather than by how many are
parsed at once: a single 110 MB PDF peaks around 150 MB on its own, because
PyMuPDF renders a page to extract the cover.

Measured over a 144-book library (115 epub, 29 pdf, largest 110 MB):

| `EXTRACT_WORKERS` | peak RSS | scan wall time |
| --- | --- | --- |
| 1 | ~260 MB | slowest |
| 4 | ~320 MB | |
| 8 (default: `min(8, CPU count)`) | ~390 MB | fastest |

So the knob trims perhaps 20% off the peak, not half: most of the floor is one
big file plus the parser itself. Set `EXTRACT_WORKERS=4` on a small server if
you want that 20% back, but if peak memory is really a problem the bigger lever
is the size of the PDFs in the library. Scans run in the background and are
rare, so a slower one usually costs nothing.

## Running on your network

By default the server binds to `127.0.0.1`, reachable only from the machine it
runs on. To reach it from other devices, bind to every interface:

```bash
localbookshelf serve ~/Books --host 0.0.0.0
```

It prints the address to use from your phone or laptop:

```
  📚 LocalBookshelf
     local:   http://localhost:8080
     network: http://192.168.50.3:8080
```

There is **no authentication** — anyone on your network can browse and download
the whole library. That is the intended trade-off for a home LAN. Do not port
forward this to the internet; see "Remote access" below.

## Docker (Ubuntu server)

### If the machine has no Docker yet

Check first — both lines have to work, not just the first:

```bash
docker --version
docker compose version      # the v2 plugin, not the old `docker-compose`
```

If either is missing, install from Docker's own repository rather than
Ubuntu's. The distro's `docker.io` package is usually older and does not ship
the Compose plugin, which is what `docker compose` needs.

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
```

Then let your own account use Docker without `sudo`. The group change only
applies to new logins, so `newgrp` saves you logging out and back in:

```bash
sudo usermod -aG docker "$USER"
newgrp docker
docker run --rm hello-world      # proves the daemon works and you can reach it
```

### Deploy

```bash
git clone https://github.com/Loc-t-h/localbookshelf.git
cd localbookshelf
cp .env.example .env      # set LIBRARY_PATH to your books folder
docker compose up -d --build
```

The shelf is then at `http://<server-ip>:8080` — the compose file publishes the
port on every interface and the app listens on `0.0.0.0` inside the container,
so anything on your network can reach it. There is no authentication; see
"Running on your network" below before you expose it anywhere else.

The books themselves have to be on this machine already, at whatever
`LIBRARY_PATH` names and readable by UID/GID 1000 — that is the real
prerequisite, and the one step none of this does for you.

`.env` is gitignored, so it never arrives with the clone: the path in it has to
be where the books live *on this machine*. Copying it from a development
machine is the usual way to end up pointing at a directory that is not there.
A wrong path fails loudly rather than mounting an empty one.

The first boot indexes the whole library and looks every book up, which takes a
while; the shelf is browsable while it fills in. Watch it with
`docker compose logs -f`.

### If the IP does not answer

The container publishes on all interfaces, so a refused connection is almost
always the host firewall rather than the app:

```bash
sudo ufw status
sudo ufw allow 8080/tcp     # only if ufw is active
```

### Coming back after a reboot

`restart: unless-stopped` is already set, so the only requirement is that
Docker itself starts at boot — which it does by default when installed as
above:

```bash
systemctl is-enabled docker          # want: enabled
sudo systemctl enable --now docker   # only if it was not
```

That policy brings the shelf back after a reboot or a crash, but deliberately
*not* after you stop it yourself: `docker compose stop` stays stopped until you
bring it up again. Use `always` instead if you would rather it ignore that too.

### The compose file

Three things worth knowing about it:

- **The library is mounted read-only** (`read_only: true` on the bind mount).
  The app never writes to your books, and this makes that a guarantee the
  kernel enforces rather than a promise the code keeps.
- **The database and cover cache live in a named volume**, not a bind mount,
  because SQLite's write-ahead log misbehaves on NFS/SMB.
- **`LIBRARY_PATH` means two different things either side of the container
  boundary.** On the host it is where your books are, and compose reads it as
  the bind mount's source. Inside the container it is the mount point, which is
  always `/library`, so compose pins it there in its `environment:` block. Set
  the host path in `.env` and leave the pinned one alone.

The image runs as UID/GID 1000, which matches the first user account on a stock
Ubuntu install. If your books are owned by someone else, uncomment the `user:`
line in `docker-compose.yml` — and run `docker compose down -v` first, since the
data volume takes its ownership from the image when it is first created.

### Day to day

```bash
docker compose logs -f                        # follow
docker compose exec localbookshelf localbookshelf --data-dir /data status
docker compose restart                        # rescans on startup
git pull && docker compose up -d --build      # deploy an update
```

## Remote access

Do **not** forward a port to this. It has no authentication, it serves file
paths, and it will hand your entire library to anyone who finds it.

Put access control in front of it instead — the app stays small and auth lives
at the network layer:

- **Tailscale (recommended).** Install on the server and your devices; reach the
  shelf at its tailnet address. Nothing is publicly exposed at all.
- **Cloudflare Tunnel + Cloudflare Access.** No open inbound ports; you get a
  real hostname on your domain with an identity check at the edge. Best if you
  want browser access without installing a VPN client on every device.

## What it does

- Scans EPUB, PDF, CBZ/CBR, MOBI/AZW3 recursively.
- Reads embedded metadata first, then falls back to parsing the filename, then
  fills the remaining gaps from Open Library.
- Extracts a cover from the file (page 1 for PDFs, first page for comics), and
  downloads one only when the file has none.
- Serves a cover grid with search, sort and filters, a detail panel, and a
  download button.
- Remembers manual metadata edits by file *content*, so they survive renames,
  moves, and a deleted database.

## Keyboard

| Key | Action |
| --- | --- |
| `/` | Focus search |
| `Esc` | Close the detail panel |
| `Enter` | Open the focused book |

## Layout

```
src/localbookshelf/
├── cli.py          entry point
├── config.py       paths, supported extensions
├── db.py           SQLite schema
├── identity.py     content hashing (the primary key for a book)
├── filename.py     "Author - Series 03 - Title (2011).epub" heuristics
├── covers.py       cover cache, WebP renditions
├── enrich.py       Open Library client, matching, confidence
├── library.py      reads and writes, override application
├── scanner.py      the two-phase scan pipeline
├── formats/        epub, pdf, comic, mobi parsers
└── web/            FastAPI routes, templates, CSS/JS
```

## Data directory

- macOS: `~/Library/Application Support/localbookshelf`
- Linux: `~/.local/share/localbookshelf`

Override with `--data-dir`. It holds `library.db` and the cover cache; nothing is
written inside your library folder.
